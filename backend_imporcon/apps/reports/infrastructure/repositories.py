from datetime import datetime, time, timedelta
from decimal import Decimal

from django.db.models import (
    BigIntegerField,
    BooleanField,
    Case,
    Count,
    DecimalField,
    Exists,
    ExpressionWrapper,
    F,
    OuterRef,
    Prefetch,
    Q,
    Subquery,
    Sum,
    Value,
    When,
)
from django.db.models.functions import Coalesce, Greatest
from django.utils import timezone

from apps.catalog.infrastructure.models import ModeloPresentacion, ModeloProducto
from apps.clients.domain.validators import normalizar_ci
from apps.inventory.infrastructure.models import (
    ModeloMovimientoInventario,
    ModeloProductoUbicacion,
)
from apps.sales.infrastructure.models import (
    ModeloAplicacionCuota,
    ModeloCuotaPlanPago,
    ModeloDetalleVenta,
    ModeloPlanPago,
    ModeloVenta,
)
from apps.supply.infrastructure.models import (
    ModeloIncidenciaRecepcion,
    ModeloLineaPedido,
    ModeloPedido,
)


DINERO = DecimalField(max_digits=18, decimal_places=2)
IMPORTE_COMPRA = DecimalField(max_digits=24, decimal_places=4)


class RelojReportes:
    def hoy(self):
        return timezone.localdate()


class RepositorioReportes:
    """Consultas de solo lectura; cada listado mantiene un número constante de queries."""

    def ventas(self, filtros):
        desde, hasta = self._limites(filtros.fecha_desde, filtros.fecha_hasta)
        qs = ModeloVenta.objects.filter(
            estado="confirmada", fecha_confirmacion__gte=desde,
            fecha_confirmacion__lt=hasta,
        )
        if filtros.condicion_pago:
            qs = qs.filter(condicion_pago=filtros.condicion_pago)
        if filtros.cliente_id:
            qs = qs.filter(cliente_id=filtros.cliente_id)
        detalles = ModeloDetalleVenta.objects.filter(venta_id=OuterRef("pk"))
        if filtros.categoria_id:
            qs = qs.annotate(
                coincide_categoria=Exists(detalles.filter(presentacion__producto__categoria_id=filtros.categoria_id))
            ).filter(coincide_categoria=True)
        if filtros.q:
            texto = filtros.q.strip()
            qs = qs.annotate(
                coincide_producto=Exists(detalles.filter(presentacion__producto__nombre__icontains=texto))
            ).filter(
                Q(codigo__icontains=texto)
                | Q(cliente__nombre_completo__icontains=texto)
                | Q(coincide_producto=True)
            )

        resumen = qs.aggregate(
            cantidad_ventas=Count("pk"),
            monto_subtotal_bruto=Coalesce(Sum("subtotal_bruto"), Value(Decimal("0.00"))),
            descuentos=Coalesce(Sum("monto_descuento"), Value(Decimal("0.00"))),
            monto_total_neto=Coalesce(Sum("total_neto"), Value(Decimal("0.00"))),
            total_contado=Coalesce(
                Sum("total_neto", filter=Q(condicion_pago="contado")),
                Value(Decimal("0.00")),
            ),
            total_credito=Coalesce(
                Sum("total_neto", filter=Q(condicion_pago="credito")),
                Value(Decimal("0.00")),
            ),
        )
        productos = ModeloDetalleVenta.objects.filter(
            venta_id__in=qs.values("pk")
        ).values("presentacion__producto_id", "presentacion__producto__nombre").annotate(
            cantidad=Sum("cantidad_base"), monto=Sum("subtotal_neto")
        ).order_by("-cantidad", "presentacion__producto__nombre")[:10]

        total = resumen["cantidad_ventas"]
        inicio, fin = self._corte(filtros.pagina, filtros.tamano)
        filas = qs.select_related("cliente").annotate(
            cantidad_lineas=Count("detalles"),
            unidades_base=Coalesce(Sum("detalles__cantidad_base"), Value(0)),
        ).order_by("-fecha_confirmacion", "-id_venta")[inicio:fin]
        resultados = [{
            "id_venta": venta.pk,
            "codigo": venta.codigo,
            "cliente_id": venta.cliente_id,
            "cliente": venta.cliente.nombre_completo,
            "fecha_confirmacion": venta.fecha_confirmacion,
            "condicion_pago": venta.condicion_pago,
            "subtotal_bruto": str(venta.subtotal_bruto),
            "descuento": str(venta.monto_descuento),
            "total_neto": str(venta.total_neto),
            "cantidad_lineas": venta.cantidad_lineas,
            "unidades_base": venta.unidades_base,
        } for venta in filas]
        return {
            "filtros": self._filtros_fecha(filtros),
            "resumen": {
                "cantidad_ventas": resumen["cantidad_ventas"],
                "subtotal_bruto": str(resumen["monto_subtotal_bruto"]),
                "descuentos": str(resumen["descuentos"]),
                "total_neto": str(resumen["monto_total_neto"]),
                "total_contado": str(resumen["total_contado"]),
                "total_credito": str(resumen["total_credito"]),
            },
            "productos_mas_vendidos": [{
                "producto_id": fila["presentacion__producto_id"],
                "producto": fila["presentacion__producto__nombre"],
                "cantidad_base": fila["cantidad"],
                "monto": str(fila["monto"] or Decimal("0.00")),
            } for fila in productos],
            "resultados": resultados,
            "paginacion": self._paginacion(total, filtros.pagina, filtros.tamano),
        }

    def inventario_existencias(self, filtros):
        saldo_subquery = ModeloMovimientoInventario.objects.filter(
            producto_id=OuterRef("pk")
        ).values("producto_id").annotate(
            total=Sum(Case(
                When(direccion="entrada", then=F("cantidad_base")),
                default=-F("cantidad_base"), output_field=BigIntegerField(),
            ))
        ).values("total")[:1]
        unidad_subquery = ModeloPresentacion.objects.filter(
            producto_id=OuterRef("pk"), presentacion_contenida__isnull=True
        ).values("nombre")[:1]
        qs = ModeloProducto.objects.filter(activo=True).annotate(
            saldo_base=Coalesce(Subquery(saldo_subquery, output_field=BigIntegerField()), Value(0)),
            stock_minimo=F("configuracion_inventario__stock_minimo_base"),
            apertura_confirmada=Case(
                When(configuracion_inventario__operacion_apertura__isnull=False, then=Value(True)),
                default=Value(False), output_field=BooleanField(),
            ),
            unidad_base=Coalesce(Subquery(unidad_subquery), Value("Unidad base")),
        )
        if filtros.q:
            qs = qs.filter(
                Q(codigo_interno=filtros.q.strip().upper())
                | Q(nombre__icontains=filtros.q.strip())
                | Q(categoria__nombre__icontains=filtros.q.strip())
            )
        if filtros.categoria_id:
            qs = qs.filter(categoria_id=filtros.categoria_id)
        if filtros.estado_stock == "sin_apertura":
            qs = qs.filter(apertura_confirmada=False)
        elif filtros.estado_stock == "agotado":
            qs = qs.filter(apertura_confirmada=True, saldo_base__lte=0)
        elif filtros.estado_stock == "bajo_minimo":
            qs = qs.filter(
                apertura_confirmada=True, stock_minimo__isnull=False,
                saldo_base__gt=0, saldo_base__lte=F("stock_minimo"),
            )
        elif filtros.estado_stock == "normal":
            qs = qs.filter(apertura_confirmada=True).filter(
                Q(stock_minimo__isnull=True) | Q(saldo_base__gt=F("stock_minimo"))
            )

        resumen = qs.aggregate(
            total_productos=Count("pk"),
            sin_apertura=Count("pk", filter=Q(apertura_confirmada=False)),
            agotados=Count("pk", filter=Q(apertura_confirmada=True, saldo_base__lte=0)),
            bajo_minimo=Count("pk", filter=Q(
                apertura_confirmada=True, stock_minimo__isnull=False,
                saldo_base__gt=0, saldo_base__lte=F("stock_minimo"),
            )),
        )
        total = resumen["total_productos"]
        inicio, fin = self._corte(filtros.pagina, filtros.tamano)
        ubicaciones = ModeloProductoUbicacion.objects.select_related(
            "ubicacion", "ubicacion__padre", "ubicacion__padre__padre"
        ).order_by("ubicacion__codigo")
        filas = list(qs.select_related("categoria").prefetch_related(
            Prefetch("ubicaciones_inventario", queryset=ubicaciones)
        ).order_by("nombre", "id_producto")[inicio:fin])
        resultados = []
        for producto in filas:
            if not producto.apertura_confirmada:
                estado = "sin_apertura"
            elif producto.saldo_base <= 0:
                estado = "agotado"
            elif producto.stock_minimo is not None and producto.saldo_base <= producto.stock_minimo:
                estado = "bajo_minimo"
            else:
                estado = "normal"
            resultados.append({
                "producto_id": producto.pk,
                "codigo_interno": producto.codigo_interno,
                "producto": producto.nombre,
                "categoria": producto.categoria.nombre,
                "unidad_base": producto.unidad_base,
                "saldo_base": producto.saldo_base if producto.apertura_confirmada else None,
                "stock_minimo_base": producto.stock_minimo,
                "estado_stock": estado,
                "ubicaciones": [self._referencia_ubicacion(x.ubicacion) for x in producto.ubicaciones_inventario.all()],
            })
        return {
            "vista": "existencias",
            "resumen": resumen,
            "resultados": resultados,
            "paginacion": self._paginacion(total, filtros.pagina, filtros.tamano),
        }

    def inventario_movimientos(self, filtros):
        desde, hasta = self._limites(filtros.fecha_desde, filtros.fecha_hasta)
        qs = ModeloMovimientoInventario.objects.filter(
            operacion__fecha_confirmacion__gte=desde,
            operacion__fecha_confirmacion__lt=hasta,
        )
        if filtros.q:
            texto = filtros.q.strip()
            qs = qs.filter(
                Q(producto__nombre__icontains=texto)
                | Q(producto__codigo_interno=texto.upper())
                | Q(operacion__referencia_origen__icontains=texto)
                | Q(operacion__motivo__icontains=texto)
            )
        if filtros.categoria_id:
            qs = qs.filter(producto__categoria_id=filtros.categoria_id)
        if filtros.tipo_movimiento:
            qs = qs.filter(operacion__tipo=filtros.tipo_movimiento)
        if filtros.direccion:
            qs = qs.filter(direccion=filtros.direccion)
        resumen = qs.aggregate(
            cantidad_movimientos=Count("pk"),
            entradas_base=Coalesce(Sum("cantidad_base", filter=Q(direccion="entrada")), Value(0)),
            salidas_base=Coalesce(Sum("cantidad_base", filter=Q(direccion="salida")), Value(0)),
        )
        total = resumen["cantidad_movimientos"]
        inicio, fin = self._corte(filtros.pagina, filtros.tamano)
        filas = qs.select_related(
            "operacion", "operacion__responsable", "producto", "presentacion"
        ).order_by("-operacion__fecha_confirmacion", "-id_movimiento")[inicio:fin]
        resultados = [{
            "movimiento_id": fila.pk,
            "fecha": fila.operacion.fecha_confirmacion,
            "tipo": fila.operacion.tipo,
            "direccion": fila.direccion,
            "producto_id": fila.producto_id,
            "codigo_interno": fila.producto.codigo_interno,
            "producto": fila.producto.nombre,
            "presentacion": fila.presentacion.nombre,
            "cantidad_presentacion": fila.cantidad_presentacion,
            "cantidad_base": fila.cantidad_base,
            "referencia": fila.operacion.referencia_origen,
            "motivo": fila.operacion.motivo,
            "responsable": fila.operacion.responsable.nombre_completo,
        } for fila in filas]
        return {
            "vista": "movimientos",
            "filtros": self._filtros_fecha(filtros),
            "resumen": resumen,
            "resultados": resultados,
            "paginacion": self._paginacion(total, filtros.pagina, filtros.tamano),
        }

    def cuentas_por_cobrar(self, filtros, hoy):
        pagado = ModeloAplicacionCuota.objects.filter(
            cuota__plan_id=OuterRef("pk"), aplicacion__pago__estado="confirmado"
        ).values("cuota__plan_id").annotate(total=Sum("monto_aplicado")).values("total")[:1]
        vencido = ModeloCuotaPlanPago.objects.filter(
            plan_id=OuterRef("pk"), fecha_vencimiento__lt=hoy
        ).values("plan_id").annotate(total=Sum("monto_total")).values("total")[:1]
        pagado_vencido = ModeloAplicacionCuota.objects.filter(
            cuota__plan_id=OuterRef("pk"), cuota__fecha_vencimiento__lt=hoy,
            aplicacion__pago__estado="confirmado",
        ).values("cuota__plan_id").annotate(total=Sum("monto_aplicado")).values("total")[:1]
        cero = Value(Decimal("0.00"), output_field=DINERO)
        qs = ModeloPlanPago.objects.annotate(
            pagado_cuotas=Coalesce(Subquery(pagado, output_field=DINERO), cero),
            total_vencido=Coalesce(Subquery(vencido, output_field=DINERO), cero),
            pagado_vencido=Coalesce(Subquery(pagado_vencido, output_field=DINERO), cero),
        ).annotate(
            saldo=Greatest(
                ExpressionWrapper(F("total_plan") - F("pagado_cuotas"), output_field=DINERO), cero
            ),
            saldo_vencido=Greatest(
                ExpressionWrapper(F("total_vencido") - F("pagado_vencido"), output_field=DINERO), cero
            ),
        ).filter(saldo__gt=0)
        if filtros.q:
            texto = filtros.q.strip()
            criterio = (
                Q(venta__codigo__icontains=texto)
                | Q(venta__cliente__nombre_completo__icontains=texto)
            )
            ci_normalizada = normalizar_ci(texto)
            if ci_normalizada:
                criterio |= Q(venta__cliente__ci_normalizada__icontains=ci_normalizada)
            qs = qs.filter(criterio)
        if filtros.estado == "vencida":
            qs = qs.filter(saldo_vencido__gt=0)
        elif filtros.estado == "vigente":
            qs = qs.filter(saldo_vencido=0)
        resumen = qs.aggregate(
            creditos_activos=Count("pk"),
            deuda_total=Coalesce(Sum("saldo"), cero),
            deuda_vencida=Coalesce(Sum("saldo_vencido"), cero),
        )
        total = resumen["creditos_activos"]
        inicio, fin = self._corte(filtros.pagina, filtros.tamano)
        planes = list(qs.select_related("venta", "venta__cliente").order_by(
            "-saldo_vencido", "venta__cliente__nombre_completo", "id_plan"
        )[inicio:fin])
        cuotas_por_plan = {plan.pk: [] for plan in planes}
        if planes:
            cuotas = ModeloCuotaPlanPago.objects.filter(plan_id__in=cuotas_por_plan).annotate(
                monto_pagado=Coalesce(
                    Sum(
                        "aplicaciones_pago__monto_aplicado",
                        filter=Q(aplicaciones_pago__aplicacion__pago__estado="confirmado"),
                    ),
                    Value(Decimal("0.00")),
                )
            ).order_by("plan_id", "numero")
            for cuota in cuotas:
                cuotas_por_plan[cuota.plan_id].append(cuota)
        resultados = []
        for plan in planes:
            cuotas_pendientes = []
            vencidas = 0
            for cuota in cuotas_por_plan[plan.pk]:
                saldo_cuota = max(Decimal("0.00"), cuota.monto_total - cuota.monto_pagado)
                if saldo_cuota:
                    cuotas_pendientes.append((cuota, saldo_cuota))
                    if cuota.fecha_vencimiento < hoy:
                        vencidas += 1
            proxima = cuotas_pendientes[0][0] if cuotas_pendientes else None
            resultados.append({
                "plan_id": plan.pk,
                "venta_id": plan.venta_id,
                "venta": plan.venta.codigo,
                "cliente_id": plan.venta.cliente_id,
                "cliente": plan.venta.cliente.nombre_completo,
                "total_financiado": str(plan.pagado_previo + plan.total_plan),
                "total_pagado": str(plan.pagado_previo + plan.pagado_cuotas),
                "saldo": str(plan.saldo),
                "saldo_vencido": str(plan.saldo_vencido),
                "cuotas_vencidas": vencidas,
                "proximo_vencimiento": proxima.fecha_vencimiento if proxima else None,
                "estado": "vencida" if plan.saldo_vencido > 0 else "vigente",
            })
        return {
            "fecha_corte": hoy,
            "resumen": {clave: str(valor) if isinstance(valor, Decimal) else valor for clave, valor in resumen.items()},
            "resultados": resultados,
            "paginacion": self._paginacion(total, filtros.pagina, filtros.tamano),
        }

    def abastecimiento(self, filtros):
        desde, hasta = self._limites(filtros.fecha_desde, filtros.fecha_hasta)
        qs = ModeloPedido.objects.filter(fecha_creacion__gte=desde, fecha_creacion__lt=hasta)
        if filtros.estado:
            qs = qs.filter(estado=filtros.estado)
        if filtros.q:
            texto = filtros.q.strip()
            qs = qs.filter(
                Q(numero_pedido__icontains=texto)
                | Q(nota_destino__icontains=texto)
                | Q(id_agente__nombre__icontains=texto)
                | Q(contenedor__codigo_contenedor__icontains=texto)
            )

        resumen = qs.aggregate(
            total_pedidos=Count("pk"),
            en_planificacion=Count("pk", filter=Q(estado="en_preparacion")),
            en_gestion=Count("pk", filter=Q(estado="en_gestion_con_agente")),
            confirmados=Count("pk", filter=Q(estado="confirmado")),
            cancelados=Count("pk", filter=Q(estado="cancelado")),
            en_transito=Count("pk", filter=Q(
                estado="confirmado", contenedor__isnull=False,
            ) & ~Q(contenedor__recepcion__estado="finalizada")),
        )
        qs = qs.annotate(
            lineas_planificadas=self._conteo_lineas(
                Q(es_detalle_excel=False)
            ),
            lineas_embarcadas=self._conteo_lineas(Q(es_detalle_excel=True, estado_cumplimiento="embarcada")),
            lineas_en_bodega=self._conteo_lineas(Q(es_detalle_excel=True, estado_cumplimiento="en_bodega")),
            lineas_no_entregadas=self._conteo_lineas(Q(es_detalle_excel=True, estado_cumplimiento="no_entregada")),
            total_rmb=self._suma_lineas("precio_unitario_rmb"),
            total_fob_usd=self._suma_lineas("precio_fob_usd"),
            incidencias_vigentes=self._conteo_incidencias(Q(estado_registro="vigente")),
            incidencias_pendientes=self._conteo_incidencias(Q(estado_registro="vigente", estado_resolucion="pendiente")),
        )
        total = resumen["total_pedidos"]
        inicio, fin = self._corte(filtros.pagina, filtros.tamano)
        filas = qs.select_related(
            "id_agente", "contenedor", "contenedor__recepcion"
        ).order_by("-fecha_creacion", "-id_pedido")[inicio:fin]
        resultados = []
        for pedido in filas:
            contenedor = getattr(pedido, "contenedor", None)
            recepcion = getattr(contenedor, "recepcion", None) if contenedor else None
            resultados.append({
                "pedido_id": pedido.pk,
                "pedido": pedido.numero_pedido,
                "estado": pedido.estado,
                "fecha_creacion": pedido.fecha_creacion,
                "destino": pedido.nota_destino or "",
                "agente": pedido.id_agente.nombre,
                "lineas_planificadas": pedido.lineas_planificadas,
                "lineas_embarcadas": pedido.lineas_embarcadas,
                "lineas_en_bodega": pedido.lineas_en_bodega,
                "lineas_no_entregadas": pedido.lineas_no_entregadas,
                "total_rmb": str(pedido.total_rmb),
                "total_fob_usd": str(pedido.total_fob_usd),
                "contenedor": contenedor.codigo_contenedor if contenedor else None,
                "fecha_estimada_llegada": contenedor.fecha_estimada_llegada if contenedor else None,
                "estado_recepcion": recepcion.estado if recepcion else None,
                "incidencias_vigentes": pedido.incidencias_vigentes,
                "incidencias_pendientes": pedido.incidencias_pendientes,
            })
        return {
            "filtros": self._filtros_fecha(filtros),
            "resumen": resumen,
            "resultados": resultados,
            "paginacion": self._paginacion(total, filtros.pagina, filtros.tamano),
        }

    @staticmethod
    def _conteo_lineas(condicion):
        subquery = ModeloLineaPedido.objects.filter(
            id_pedido_id=OuterRef("pk"), estado_linea="activa"
        ).filter(condicion).values("id_pedido_id").annotate(total=Count("pk")).values("total")[:1]
        return Coalesce(Subquery(subquery, output_field=BigIntegerField()), Value(0))

    @staticmethod
    def _suma_lineas(campo_precio):
        expresion = ExpressionWrapper(F("cantidad") * F(campo_precio), output_field=IMPORTE_COMPRA)
        subquery = ModeloLineaPedido.objects.filter(
            id_pedido_id=OuterRef("pk"), estado_linea="activa", es_detalle_excel=True,
            **{f"{campo_precio}__isnull": False},
        ).values("id_pedido_id").annotate(total=Sum(expresion)).values("total")[:1]
        return Coalesce(Subquery(subquery, output_field=IMPORTE_COMPRA), Value(Decimal("0.0000")))

    @staticmethod
    def _conteo_incidencias(condicion):
        subquery = ModeloIncidenciaRecepcion.objects.filter(
            id_recepcion__id_contenedor__id_pedido_id=OuterRef("pk")
        ).filter(condicion).values(
            "id_recepcion__id_contenedor__id_pedido_id"
        ).annotate(total=Count("pk")).values("total")[:1]
        return Coalesce(Subquery(subquery, output_field=BigIntegerField()), Value(0))

    @staticmethod
    def _limites(fecha_desde, fecha_hasta):
        zona = timezone.get_current_timezone()
        desde = timezone.make_aware(datetime.combine(fecha_desde, time.min), zona)
        hasta = timezone.make_aware(datetime.combine(fecha_hasta + timedelta(days=1), time.min), zona)
        return desde, hasta

    @staticmethod
    def _corte(pagina, tamano):
        inicio = (pagina - 1) * tamano
        return inicio, inicio + tamano

    @staticmethod
    def _paginacion(total, pagina, tamano):
        return {
            "pagina": pagina,
            "tamano_pagina": tamano,
            "total": total,
            "total_paginas": max(1, (total + tamano - 1) // tamano),
        }

    @staticmethod
    def _filtros_fecha(filtros):
        return {
            "fecha_desde": filtros.fecha_desde,
            "fecha_hasta": filtros.fecha_hasta,
        }

    @staticmethod
    def _referencia_ubicacion(ubicacion):
        partes = []
        actual = ubicacion
        while actual:
            partes.append(actual.codigo)
            actual = actual.padre
        return {
            "id_ubicacion": ubicacion.pk,
            "nombre": ubicacion.nombre,
            "referencia": "-".join(reversed(partes)),
        }
