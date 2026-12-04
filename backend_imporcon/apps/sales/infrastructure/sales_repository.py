import uuid
from contextlib import contextmanager
from decimal import Decimal

from django.db import transaction
from django.db.models import (
    Case, Count, DecimalField, ExpressionWrapper, F, OuterRef, Q, Subquery, Sum, Value, When,
)
from django.db.models.functions import Coalesce, Greatest
from django.utils import timezone

from apps.clients.infrastructure.models import ModeloClasificacionCliente, ModeloCliente
from apps.sales.application.sales_interfaces import IRepositorioVentas, IUnitOfWorkVentas
from apps.sales.infrastructure.models import (
    ModeloDetalleVenta,
    ModeloEnvioDocumento,
    ModeloHistorialPedidoVenta,
    ModeloHistorialVenta,
    ModeloPago,
    ModeloPagoAplicacion,
    ModeloPagoMedio,
    ModeloPlanPago,
    ModeloCuotaPlanPago,
    ModeloAplicacionCuota,
    ModeloPedidoVenta,
    ModeloVenta,
)


class UnitOfWorkVentasDjango(IUnitOfWorkVentas):
    @contextmanager
    def atomic(self):
        with transaction.atomic():
            yield


class RepositorioVentas(IRepositorioVentas):
    def cliente(self, cliente_id, bloquear=False):
        qs = ModeloCliente.objects.all()
        if bloquear:
            qs = qs.select_for_update()
        m = qs.filter(pk=cliente_id).first()
        if not m:
            return None
        return {
            "id_cliente": m.pk, "nombre_completo": m.nombre_completo, "ci": m.ci,
            "correo": m.correo, "clasificacion": m.clasificacion_id,
            "estado_credito": m.estado_credito, "activo": m.activo,
            "limite_creditos_activos": m.limite_creditos_activos,
            "limite_credito_bs": m.limite_credito_bs,
        }

    def descuento_habitual(self, clasificacion):
        m = ModeloClasificacionCliente.objects.filter(pk=clasificacion, activo=True).first()
        return Decimal(str(m.porcentaje_descuento if m else 0)).quantize(Decimal("0.01"))

    def descuentos_habituales(self):
        return {
            fila["codigo"]: Decimal(str(fila["porcentaje_descuento"]))
            for fila in ModeloClasificacionCliente.objects.filter(activo=True).values(
                "codigo", "porcentaje_descuento",
            )
        }

    def reservado_producto(self, producto_id, excluir_pedido_id=None):
        qs = ModeloPedidoVenta.objects.filter(
            estado__in=["pendiente_preparacion", "en_preparacion", "preparado"],
            productos_pedido__producto_id=producto_id,
        )
        if excluir_pedido_id:
            qs = qs.exclude(pk=excluir_pedido_id)
        return qs.aggregate(
            total=Sum("productos_pedido__detalles__cantidad_base_reservada"),
        )["total"] or 0

    def venta_por_clave(self, clave):
        return self._venta(ModeloVenta.objects.filter(clave_idempotencia=clave).first())

    def pedido(self, pedido_id, bloquear=False):
        qs = ModeloPedidoVenta.objects.select_related("cliente").prefetch_related(
            "productos_pedido__producto",
            "productos_pedido__detalles__presentacion_solicitada__codigos_presentacion",
            "productos_pedido__eventos_preparacion",
            "productos_pedido__incidencias_preparacion",
        )
        if bloquear:
            qs = qs.select_for_update(of=("self",))
        m = qs.filter(pk=pedido_id).first()
        if not m:
            return None
        progreso = {}
        productos_pedido = list(m.productos_pedido.all())
        for producto_pedido in productos_pedido:
            for evento in producto_pedido.eventos_preparacion.all():
                progreso[producto_pedido.producto_id] = (
                    progreso.get(producto_pedido.producto_id, 0) + evento.delta_cantidad_base
                )
        detalles = []
        for producto_pedido in productos_pedido:
            for d in producto_pedido.detalles.all():
                codigo = d.presentacion_solicitada.codigos_presentacion.filter(estado="vigente").first()
                detalles.append({
                "id_detalle": d.pk, "producto_id": producto_pedido.producto_id,
                "producto_nombre": producto_pedido.producto.nombre, "presentacion_id": d.presentacion_solicitada_id,
                "presentacion_nombre": d.presentacion_solicitada.nombre,
                "cantidad_presentacion": d.cantidad_vigente, "cantidad_vigente": d.cantidad_vigente,
                "factor_snapshot": d.factor_base_snapshot, "factor_base": d.factor_base_snapshot,
                "cantidad_base": d.cantidad_base_reservada or 0,
                "precio_base_snapshot": d.precio_unitario_base_snapshot,
                "precio_base": d.precio_unitario_base_snapshot, "codigo_snapshot": codigo.valor if codigo else "",
                "preparado": progreso.get(producto_pedido.producto_id, 0),
            })
        return {
            "id_pedido": m.pk, "codigo": m.codigo, "cliente_id": m.cliente_id,
            "cliente_nombre": m.cliente.nombre_completo if m.cliente else "", "estado": m.estado,
            "incidencias_abiertas": any(
                producto_pedido.incidencias_preparacion.filter(estado="abierta").exists()
                for producto_pedido in productos_pedido
            ),
            "detalles": detalles,
        }

    def crear_venta(self, datos, lineas):
        venta = ModeloVenta.objects.create(codigo=f"TMP-{uuid.uuid4().hex[:18]}", **datos)
        venta.codigo = f"NV-{venta.fecha_confirmacion.year}-{venta.pk:06d}"
        venta.save(update_fields=["codigo"])
        ModeloDetalleVenta.objects.bulk_create([
            ModeloDetalleVenta(
                venta=venta,
                **{clave: valor for clave, valor in linea.items() if clave != "producto_id"},
            )
            for linea in lineas
        ])
        ModeloHistorialVenta.objects.create(
            venta=venta, evento="confirmacion", detalle="Venta confirmada y precio congelado.",
            usuario_id=venta.confirmada_por_id, fecha_hora=venta.fecha_confirmacion,
        )
        if venta.descuento_aplicado != venta.descuento_habitual_snapshot:
            ModeloHistorialVenta.objects.create(
                venta=venta, evento="descuento_excepcional", detalle=venta.motivo_descuento,
                usuario_id=venta.confirmada_por_id, fecha_hora=venta.fecha_confirmacion,
            )
        return self._venta(venta)

    def asociar_inventario(self, venta_id, operacion_id):
        ModeloVenta.objects.filter(pk=venta_id).update(operacion_inventario_id=operacion_id)

    def convertir_pedido(self, pedido_id, usuario_id, ahora):
        pedido = ModeloPedidoVenta.objects.get(pk=pedido_id)
        anterior = pedido.estado
        pedido.estado = "convertido_venta"
        pedido.actualizado_por_id = usuario_id
        pedido.save(update_fields=["estado", "actualizado_por", "fecha_actualizacion"])
        ModeloHistorialPedidoVenta.objects.create(
            pedido_id=pedido_id, evento="conversion_venta", estado_anterior=anterior,
            estado_nuevo="convertido_venta", detalle="Pedido convertido en venta; reserva liberada y salida registrada.",
            usuario_id=usuario_id, fecha_hora=ahora,
        )

    def obtener_venta(self, venta_id, bloquear=False):
        qs = self._ventas_query()
        if bloquear:
            qs = qs.select_for_update(of=("self",))
        return self._venta(qs.filter(pk=venta_id).first())

    def listar_ventas(self, filtros):
        qs = self._ventas_resumen_query()
        if filtros.get("q"):
            q = filtros["q"]
            qs = qs.filter(Q(codigo__icontains=q) | Q(cliente__nombre_completo__icontains=q) | Q(numero_nota_fisica__icontains=q))
        if filtros.get("condicion_pago"):
            qs = qs.filter(condicion_pago=filtros["condicion_pago"])
        if filtros.get("fecha_desde"):
            qs = qs.filter(fecha_confirmacion__date__gte=filtros["fecha_desde"])
        if filtros.get("fecha_hasta"):
            qs = qs.filter(fecha_confirmacion__date__lte=filtros["fecha_hasta"])
        if filtros.get("estado_pago"):
            estado = filtros["estado_pago"]
            if estado == "pagada":
                qs = qs.filter(saldo_calculado=0)
            elif estado == "sin_pago":
                qs = qs.filter(pagado_calculado=0, saldo_calculado__gt=0)
            else:
                qs = qs.filter(pagado_calculado__gt=0, saldo_calculado__gt=0)
        total = qs.count()
        pagina, tamano = filtros.get("pagina", 1), filtros.get("tamano", 12)
        inicio = (pagina - 1) * tamano
        resultados = [self._venta(v, completo=False, incluir_plan=False) for v in qs[inicio:inicio + tamano]]
        globales = self._ventas_resumen_query().aggregate(
            ventas_confirmadas=Count("pk"),
            por_cobrar=Count("pk", filter=Q(saldo_calculado__gt=0)),
            deuda_total=Coalesce(
                Sum("saldo_calculado"), Value(Decimal("0.00")),
                output_field=DecimalField(max_digits=14, decimal_places=2),
            ),
        )
        metricas = {
            "ventas_confirmadas": globales["ventas_confirmadas"],
            "por_cobrar": globales["por_cobrar"],
            "deuda_total": str(globales["deuda_total"]),
            "ventas_filtradas": total,
            "monto_filtrado": str(qs.aggregate(total=Sum("total_neto"))["total"] or Decimal("0.00")),
        }
        return {"resultados": resultados, "total": total, "pagina": pagina, "tamano_pagina": tamano, "total_paginas": max(1, (total + tamano - 1) // tamano), "metricas": metricas}

    def pago_por_clave(self, clave):
        return self._pago(ModeloPago.objects.filter(clave_idempotencia=clave).first())

    def listar_pagos(self, cliente_id=None):
        qs = self._pagos_query().order_by("-fecha_pago", "-id_pago")
        if cliente_id:
            qs = qs.filter(cliente_id=cliente_id)
        return [self._pago(p) for p in qs]

    def crear_pago(self, datos, medios, aplicaciones):
        pago = ModeloPago.objects.create(codigo=f"TMP-{uuid.uuid4().hex[:18]}", **datos)
        pago.codigo = f"REC-{pago.fecha_pago.year}-{pago.pk:06d}"
        pago.save(update_fields=["codigo"])
        ModeloPagoMedio.objects.bulk_create([ModeloPagoMedio(pago=pago, **m) for m in medios])
        ModeloPagoAplicacion.objects.bulk_create([ModeloPagoAplicacion(pago=pago, **a) for a in aplicaciones])
        ModeloHistorialVenta.objects.create(
            pago=pago, evento="cobro", detalle=f"Cobro {pago.codigo} por Bs {pago.monto_total_aplicado}.",
            usuario_id=pago.registrado_por_id, fecha_hora=pago.fecha_pago,
        )
        return self._pago(pago)

    def crear_plan_pago(self, datos, cuotas):
        plan = ModeloPlanPago.objects.create(**datos)
        ModeloCuotaPlanPago.objects.bulk_create([
            ModeloCuotaPlanPago(plan=plan, **cuota) for cuota in cuotas
        ])
        ModeloHistorialVenta.objects.create(
            venta_id=plan.venta_id, evento="plan_pago_creado",
            detalle=f"Plan {plan.frecuencia} de {plan.numero_cuotas} cuotas; interés mensual {plan.tasa_interes_mensual}%.",
            usuario_id=plan.creado_por_id, fecha_hora=plan.fecha_creacion,
        )
        return self.obtener_plan(plan_id=plan.pk)

    def obtener_plan(self, plan_id=None, venta_id=None, bloquear=False):
        qs = ModeloPlanPago.objects.select_related("venta", "venta__cliente", "creado_por").prefetch_related(
            "cuotas__aplicaciones_pago__aplicacion__pago",
        )
        if bloquear:
            qs = qs.select_for_update(of=("self",))
        if plan_id is not None:
            qs = qs.filter(pk=plan_id)
        if venta_id is not None:
            qs = qs.filter(venta_id=venta_id)
        return self._plan(qs.first())

    def aplicar_pago_cuotas(self, pago_id, aplicaciones):
        for aplicacion in aplicaciones:
            plan = ModeloPlanPago.objects.filter(venta_id=aplicacion["venta_id"]).first()
            if not plan:
                continue
            aplicacion_venta = ModeloPagoAplicacion.objects.get(
                pago_id=pago_id,
                venta_id=aplicacion["venta_id"],
            )
            restante = Decimal(str(aplicacion["monto_aplicado"]))
            cuotas = ModeloCuotaPlanPago.objects.select_for_update().filter(plan=plan).order_by("numero")
            if aplicacion.get("cuota_id"):
                cuotas = cuotas.filter(pk=aplicacion["cuota_id"])
            for cuota in cuotas:
                pagado = ModeloAplicacionCuota.objects.filter(
                    cuota=cuota, aplicacion__pago__estado="confirmado",
                ).aggregate(total=Sum("monto_aplicado"))["total"] or Decimal("0.00")
                pendiente = max(Decimal("0.00"), cuota.monto_total - pagado)
                monto = min(restante, pendiente)
                if monto > 0:
                    ModeloAplicacionCuota.objects.create(
                        aplicacion=aplicacion_venta,
                        cuota=cuota,
                        monto_aplicado=monto,
                    )
                    restante -= monto
                if restante <= 0:
                    break

    def obtener_pago(self, pago_id, bloquear=False):
        qs = self._pagos_query()
        if bloquear:
            qs = qs.select_for_update(of=("self",))
        return self._pago(qs.filter(pk=pago_id).first())

    def saldos_cliente(self, cliente_id, bloquear=False):
        qs = self._ventas_query().filter(cliente_id=cliente_id, estado="confirmada").order_by("fecha_confirmacion", "id_venta")
        if bloquear:
            qs = qs.select_for_update(of=("self",))
        return [self._venta(v, completo=False) for v in qs if self._estado_pago(v)[2] > 0]

    def exposicion_crediticia(self, cliente_id):
        resumen = self._ventas_resumen_query().filter(
            cliente_id=cliente_id, estado="confirmada", condicion_pago="credito"
        ).aggregate(
            creditos_activos=Count("pk", filter=Q(saldo_calculado__gt=0)),
            deuda_total=Coalesce(
                Sum("saldo_calculado"), Value(Decimal("0.00")),
                output_field=DecimalField(max_digits=14, decimal_places=2),
            ),
        )
        return {
            "creditos_activos": resumen["creditos_activos"],
            "deuda_total": resumen["deuda_total"],
        }

    def exposiciones_crediticias(self, cliente_ids):
        resultado = {
            cliente_id: {"creditos_activos": 0, "deuda_total": Decimal("0.00")}
            for cliente_id in cliente_ids
        }
        filas = self._ventas_resumen_query().filter(
            cliente_id__in=cliente_ids, condicion_pago="credito", saldo_calculado__gt=0,
        ).values("cliente_id", "saldo_calculado")
        for fila in filas:
            item = resultado[fila["cliente_id"]]
            item["creditos_activos"] += 1
            item["deuda_total"] += fila["saldo_calculado"]
        return resultado

    def anular_pago(self, pago_id, motivo, usuario_id, ahora):
        pago = ModeloPago.objects.get(pk=pago_id)
        pago.estado = "anulado"
        pago.anulado_por_id = usuario_id
        pago.fecha_anulacion = ahora
        pago.motivo_anulacion = motivo
        pago.save(update_fields=["estado", "anulado_por", "fecha_anulacion", "motivo_anulacion"])
        ModeloHistorialVenta.objects.create(
            pago=pago, evento="anulacion_pago", detalle=motivo, usuario_id=usuario_id, fecha_hora=ahora,
        )

    def crear_envio(self, **datos):
        return ModeloEnvioDocumento.objects.create(**datos)

    @staticmethod
    def finalizar_envio(envio_id, estado, referencia="", error=""):
        ModeloEnvioDocumento.objects.filter(pk=envio_id).update(
            estado=estado, referencia=referencia, error_resumido=error[:300], fecha_resultado=timezone.now(),
        )

    @staticmethod
    def _ventas_query():
        return ModeloVenta.objects.select_related("cliente", "pedido", "confirmada_por", "verificada_por", "operacion_inventario").prefetch_related(
            "detalles", "detalles__presentacion__producto", "aplicaciones_pago__pago", "historial__usuario",
            "plan_pago__cuotas__aplicaciones_pago__aplicacion__pago",
        ).filter(estado="confirmada").order_by("-fecha_confirmacion", "-id_venta")

    @staticmethod
    def _ventas_resumen_query():
        pagos = ModeloPagoAplicacion.objects.filter(
            venta_id=OuterRef("pk"), pago__estado="confirmado",
        ).values("venta_id").annotate(total=Sum("monto_aplicado")).values("total")
        campo_dinero = DecimalField(max_digits=14, decimal_places=2)
        return ModeloVenta.objects.filter(estado="confirmada").select_related(
            "cliente", "pedido", "confirmada_por", "plan_pago",
        ).annotate(
            pagado_calculado=Coalesce(
                Subquery(pagos, output_field=campo_dinero),
                Value(Decimal("0.00")), output_field=campo_dinero,
            ),
            total_efectivo_calculado=Case(
                When(
                    plan_pago__isnull=False,
                    then=ExpressionWrapper(
                        F("plan_pago__pagado_previo") + F("plan_pago__total_plan"),
                        output_field=campo_dinero,
                    ),
                ),
                default=F("total_neto"), output_field=campo_dinero,
            ),
        ).annotate(
            saldo_calculado=Greatest(
                ExpressionWrapper(
                    F("total_efectivo_calculado") - F("pagado_calculado"),
                    output_field=campo_dinero,
                ),
                Value(Decimal("0.00")), output_field=campo_dinero,
            ),
        ).order_by("-fecha_confirmacion", "-id_venta")

    @staticmethod
    def _pagos_query():
        return ModeloPago.objects.select_related("cliente", "registrado_por", "anulado_por").prefetch_related(
            "medios", "aplicaciones__venta", "aplicaciones__aplicaciones_cuotas__cuota__plan__venta",
        )

    @staticmethod
    def _estado_pago(m):
        if hasattr(m, "pagado_calculado"):
            pagado = m.pagado_calculado
            total_efectivo = m.total_efectivo_calculado
            saldo = m.saldo_calculado
            estado = "pagada" if saldo == 0 else "sin_pago" if pagado == 0 else "parcial"
            return estado, pagado, saldo, total_efectivo
        pagado = sum((a.monto_aplicado for a in m.aplicaciones_pago.all() if a.pago.estado == "confirmado"), Decimal("0.00"))
        try:
            plan = m.plan_pago
        except ModeloPlanPago.DoesNotExist:
            plan = None
        total_efectivo = plan.pagado_previo + plan.total_plan if plan else m.total_neto
        saldo = max(Decimal("0.00"), total_efectivo - pagado)
        estado = "pagada" if saldo == 0 else "sin_pago" if pagado == 0 else "parcial"
        return estado, pagado, saldo, total_efectivo

    def _venta(self, m, completo=True, incluir_plan=True):
        if not m:
            return None
        estado_pago, pagado, saldo, total_efectivo = self._estado_pago(m)
        resultado = {
            "id_venta": m.pk, "codigo": m.codigo, "pedido_id": m.pedido_id,
            "pedido_codigo": m.pedido.codigo if m.pedido_id else None,
            "cliente_id": m.cliente_id, "cliente_nombre": m.cliente.nombre_completo,
            "cliente_documento": m.cliente.ci, "cliente_correo": m.cliente.correo,
            "estado": m.estado, "condicion_pago": m.condicion_pago,
            "descuento_habitual_snapshot": str(m.descuento_habitual_snapshot),
            "descuento_aplicado": str(m.descuento_aplicado), "motivo_descuento": m.motivo_descuento,
            "subtotal_bruto": str(m.subtotal_bruto), "monto_descuento": str(m.monto_descuento),
            "total_neto": str(m.total_neto), "pagado": str(pagado), "saldo": str(saldo),
            "total_financiado": str(total_efectivo), "total_efectivo": str(total_efectivo), "estado_pago": estado_pago,
            "identidad_verificada": m.identidad_verificada, "numero_nota_fisica": m.numero_nota_fisica,
            "fecha_confirmacion": m.fecha_confirmacion, "confirmada_por": m.confirmada_por.nombre_completo,
            "operacion_inventario_id": m.operacion_inventario_id,
            "clave_idempotencia": m.clave_idempotencia, "huella_solicitud": m.huella_solicitud,
        }
        if incluir_plan:
            try:
                plan = m.plan_pago
            except ModeloPlanPago.DoesNotExist:
                plan = None
            resultado["plan_pago"] = self._plan(plan)
        else:
            resultado["plan_pago"] = None
        if completo:
            resultado["detalles"] = [{
                "id_detalle": d.pk, "producto_id": d.presentacion.producto_id, "presentacion_id": d.presentacion_id,
                "codigo": d.codigo_snapshot, "descripcion": d.descripcion_snapshot,
                "presentacion": d.presentacion_snapshot, "factor": d.factor_snapshot,
                "precio_base": str(d.precio_base_snapshot), "cantidad_presentacion": d.cantidad_presentacion,
                "cantidad_base": d.cantidad_base, "precio_presentacion": str(d.precio_presentacion),
                "subtotal_bruto": str(d.subtotal_bruto), "monto_descuento": str(d.monto_descuento),
                "subtotal_neto": str(d.subtotal_neto),
            } for d in m.detalles.all()]
            resultado["pagos"] = [{
                "id_pago": a.pago_id, "codigo": a.pago.codigo, "tipo": a.pago.tipo,
                "estado": a.pago.estado, "monto_aplicado": str(a.monto_aplicado), "fecha_pago": a.pago.fecha_pago,
            } for a in m.aplicaciones_pago.all()]
        return resultado

    @staticmethod
    def _pago(m):
        if not m:
            return None
        aplicaciones_cuotas = [
            aplicacion_cuota
            for aplicacion_venta in m.aplicaciones.all()
            for aplicacion_cuota in aplicacion_venta.aplicaciones_cuotas.all()
        ]
        return {
            "id_pago": m.pk, "codigo": m.codigo, "cliente_id": m.cliente_id,
            "cliente_nombre": m.cliente.nombre_completo, "cliente_documento": m.cliente.ci,
            "tipo": m.tipo, "estado": m.estado, "monto_total_aplicado": str(m.monto_total_aplicado),
            "deuda_anterior": str(m.deuda_anterior), "deuda_nueva": str(m.deuda_nueva),
            "fecha_pago": m.fecha_pago, "fecha_registro": m.fecha_registro,
            "registrado_por": m.registrado_por.nombre_completo, "observacion": m.observacion,
            "motivo_anulacion": m.motivo_anulacion, "clave_idempotencia": m.clave_idempotencia,
            "huella_solicitud": m.huella_solicitud,
            "medios": [{"medio": x.medio, "monto_aplicado": str(x.monto_aplicado), "monto_recibido": str(x.monto_recibido), "cambio": str(x.cambio), "referencia": x.referencia} for x in m.medios.all()],
            "aplicaciones": [{"venta_id": x.venta_id, "venta_codigo": x.venta.codigo, "monto_aplicado": str(x.monto_aplicado)} for x in m.aplicaciones.all()],
            "cuotas": [{"cuota_id": x.cuota_id, "numero": x.cuota.numero, "venta_id": x.aplicacion.venta_id, "venta_codigo": x.aplicacion.venta.codigo, "monto_aplicado": str(x.monto_aplicado)} for x in aplicaciones_cuotas],
        }

    @staticmethod
    def _plan(plan):
        if not plan:
            return None
        hoy = timezone.localdate()
        cuotas = []
        total_pagado = Decimal("0.00")
        for cuota in plan.cuotas.all():
            pagado = sum((
                a.monto_aplicado
                for a in cuota.aplicaciones_pago.all()
                if a.aplicacion.pago.estado == "confirmado"
            ), Decimal("0.00"))
            total_pagado += pagado
            pendiente = max(Decimal("0.00"), cuota.monto_total - pagado)
            if pendiente == 0:
                estado = "pagada"
            elif cuota.fecha_vencimiento < hoy:
                estado = "vencida"
            elif pagado > 0:
                estado = "parcial"
            else:
                estado = "pendiente"
            cuotas.append({
                "id_cuota": cuota.pk, "numero": cuota.numero,
                "fecha_vencimiento": cuota.fecha_vencimiento,
                "monto_capital": str(cuota.monto_capital),
                "monto_interes": str(cuota.monto_interes),
                "monto_total": str(cuota.monto_total),
                "monto_pagado": str(pagado), "saldo": str(pendiente), "estado": estado,
            })
        return {
            "id_plan": plan.pk, "venta_id": plan.venta_id, "venta_codigo": plan.venta.codigo,
            "cliente_id": plan.venta.cliente_id, "cliente_nombre": plan.venta.cliente.nombre_completo,
            "frecuencia": plan.frecuencia, "numero_cuotas": plan.numero_cuotas,
            "fecha_primera_cuota": plan.fecha_primera_cuota,
            "tasa_interes_mensual": str(plan.tasa_interes_mensual),
            "capital_financiado": str(plan.capital_financiado), "pagado_previo": str(plan.pagado_previo),
            "interes_total": str(plan.interes_total), "total_plan": str(plan.total_plan),
            "total_pagado": str(total_pagado),
            "saldo_plan": str(max(Decimal("0.00"), plan.total_plan - total_pagado)),
            "estado": "completado" if total_pagado >= plan.total_plan else "activo",
            "creado_por": plan.creado_por.nombre_completo, "fecha_creacion": plan.fecha_creacion,
            "cuotas": cuotas,
        }
