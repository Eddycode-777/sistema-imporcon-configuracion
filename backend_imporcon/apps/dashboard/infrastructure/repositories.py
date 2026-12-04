from collections import defaultdict
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.db.models import (
    BigIntegerField, Case, Count, DecimalField, Exists, ExpressionWrapper, F,
    OuterRef, Q, Subquery, Sum, Value, When,
)
from django.db.models.functions import Coalesce, Greatest
from django.utils import timezone

from apps.catalog.infrastructure.models import (
    ModeloCatalogacionLinea, ModeloPresentacion, ModeloProducto,
)
from apps.inventory.infrastructure.models import (
    ModeloCasoInventario, ModeloMovimientoInventario,
)
from apps.sales.infrastructure.models import (
    ModeloAplicacionCuota, ModeloCuotaPlanPago, ModeloDetallePedidoVenta,
    ModeloDetalleVenta, ModeloEventoPreparacion, ModeloPagoAplicacion,
    ModeloPedidoVenta, ModeloVenta,
)
from apps.supply.infrastructure.models import (
    ModeloContenedor, ModeloIncidenciaRecepcion, ModeloPedido,
    ModeloRecepcionContenedor, ModeloSolicitudCotizacion,
)


DINERO = DecimalField(max_digits=18, decimal_places=2)
CERO_DINERO = Value(Decimal("0.00"), output_field=DINERO)


class RelojDashboard:
    def hoy(self):
        return timezone.localdate()

    def ahora(self):
        return timezone.now()


class RepositorioDashboard:
    ESTADOS_PREPARACION = ["pendiente_preparacion", "en_preparacion"]
    MESES = (
        "ene", "feb", "mar", "abr", "may", "jun",
        "jul", "ago", "sep", "oct", "nov", "dic",
    )

    def resumen_administrador(self, contexto):
        ventas_periodo = self._ventas_entre(
            contexto["desde"], contexto["hasta"]
        )
        ventas_anteriores = self._ventas_entre(
            contexto["anterior_desde"], contexto["anterior_hasta"]
        )
        resumen_ventas = ventas_periodo.aggregate(
            monto=Coalesce(Sum("total_neto"), CERO_DINERO),
            cantidad=Count("pk"),
        )
        monto_anterior = ventas_anteriores.aggregate(
            monto=Coalesce(Sum("total_neto"), CERO_DINERO)
        )["monto"]
        monto = resumen_ventas["monto"]
        variacion = (
            None
            if not monto_anterior
            else round(float((monto - monto_anterior) * 100 / monto_anterior), 1)
        )
        preparacion = ModeloPedidoVenta.objects.filter(
            estado__in=self.ESTADOS_PREPARACION
        ).aggregate(
            total=Count("pk"),
            atrasados=Count(
                "pk", filter=Q(fecha_hora_entrega__lt=contexto["ahora"])
            ),
        )
        inventario = self._inventario()
        importaciones = self._importaciones(contexto["hoy"])
        deuda = self._deuda(contexto["hoy"])

        return {
            "periodo": contexto["periodo"],
            "actualizado_en": contexto["ahora"].isoformat(),
            "kpis": {
                "ventas": {
                    "monto": str(monto),
                    "cantidad": resumen_ventas["cantidad"],
                    "variacion": variacion,
                },
                "preparacion": preparacion,
                "inventario": {
                    "stock_bajo": inventario["stock_bajo"],
                    "agotados": inventario["agotados"],
                },
                "cobros": deuda,
                "importaciones": {
                    "en_transito": importaciones["en_transito"],
                    "recepciones_pendientes": importaciones[
                        "recepciones_pendientes"
                    ],
                },
            },
            "serie_ventas": self._serie(contexto),
            "ventas_por_condicion": self._ventas_por_condicion(ventas_periodo),
            "productos_mas_vendidos": self._productos_mas_vendidos(
                ventas_periodo
            ),
            "importaciones": importaciones,
            "alertas": self._alertas(
                inventario, importaciones, deuda, preparacion
            ),
            "pedidos_prioritarios": self._pedidos_prioritarios(
                contexto["ahora"]
            ),
            "inventario": inventario,
            "ventas_recientes": list(
                ModeloVenta.objects.filter(estado="confirmada")
                .order_by("-fecha_confirmacion")
                .values(
                    "id_venta", "codigo", "cliente__nombre_completo",
                    "condicion_pago", "total_neto", "fecha_confirmacion",
                )[:5]
            ),
        }

    def _serie(self, contexto):
        ventas = self._ventas_entre(
            contexto["serie_desde"], contexto["hasta"]
        ).values("fecha_confirmacion", "total_neto")
        grupos = defaultdict(lambda: {"monto": Decimal("0"), "ventas": 0})
        for venta in ventas:
            fecha = timezone.localtime(venta["fecha_confirmacion"]).date()
            clave = self._clave_serie(fecha, contexto["granularidad"])
            grupos[clave]["monto"] += venta["total_neto"]
            grupos[clave]["ventas"] += 1

        puntos = []
        cursor = contexto["serie_desde"]
        while cursor <= contexto["hasta"]:
            clave = self._clave_serie(cursor, contexto["granularidad"])
            puntos.append({
                "clave": clave,
                "etiqueta": self._etiqueta_serie(
                    cursor, contexto["granularidad"]
                ),
                "monto": str(grupos[clave]["monto"]),
                "ventas": grupos[clave]["ventas"],
            })
            if contexto["granularidad"] == "mes":
                cursor = (cursor.replace(day=28) + timedelta(days=4)).replace(day=1)
            elif contexto["granularidad"] == "semana":
                cursor += timedelta(days=7)
            else:
                cursor += timedelta(days=1)
        return puntos

    @staticmethod
    def _ventas_por_condicion(ventas):
        filas = ventas.values("condicion_pago").annotate(
            monto=Sum("total_neto"), cantidad=Count("id_venta")
        )
        agrupadas = {
            fila["condicion_pago"]: {
                "monto": fila["monto"] or Decimal("0"),
                "cantidad": fila["cantidad"],
            }
            for fila in filas
        }
        total = sum(
            (datos["monto"] for datos in agrupadas.values()), Decimal("0")
        )
        resultado = []
        for condicion, etiqueta in (("contado", "Contado"), ("credito", "Crédito")):
            datos = agrupadas.get(
                condicion, {"monto": Decimal("0"), "cantidad": 0}
            )
            resultado.append({
                "condicion": condicion,
                "etiqueta": etiqueta,
                "monto": str(datos["monto"]),
                "cantidad": datos["cantidad"],
                "porcentaje": (
                    round(float(datos["monto"] * 100 / total), 1)
                    if total else 0
                ),
            })
        return resultado

    @staticmethod
    def _productos_mas_vendidos(ventas):
        filas = (
            ModeloDetalleVenta.objects.filter(venta__in=ventas)
            .values("presentacion__producto_id", "presentacion__producto__nombre")
            .annotate(cantidad=Sum("cantidad_base"), monto=Sum("subtotal_neto"))
            .order_by("-cantidad", "presentacion__producto__nombre")[:5]
        )
        return [{
            "producto_id": fila["presentacion__producto_id"],
            "nombre": fila["presentacion__producto__nombre"],
            "cantidad": fila["cantidad"],
            "monto": str(fila["monto"] or Decimal("0")),
        } for fila in filas]

    @staticmethod
    def _inventario():
        saldo = (
            ModeloMovimientoInventario.objects.filter(producto_id=OuterRef("pk"))
            .values("producto_id")
            .annotate(total=Sum(Case(
                When(direccion="entrada", then=F("cantidad_base")),
                default=-F("cantidad_base"),
                output_field=BigIntegerField(),
            )))
            .values("total")[:1]
        )
        productos = ModeloProducto.objects.filter(activo=True).annotate(
            saldo_base=Coalesce(
                Subquery(saldo, output_field=BigIntegerField()),
                Value(0, output_field=BigIntegerField()),
            ),
            minimo=F("configuracion_inventario__stock_minimo_base"),
        )
        con_apertura = productos.filter(
            configuracion_inventario__operacion_apertura__isnull=False
        )
        resumen = con_apertura.aggregate(
            agotados=Count("pk", filter=Q(saldo_base__lte=0)),
            stock_bajo=Count(
                "pk",
                filter=Q(
                    saldo_base__gt=0, minimo__isnull=False,
                    saldo_base__lte=F("minimo"),
                ),
            ),
        )
        criticos = con_apertura.filter(
            Q(saldo_base__lte=0)
            | Q(
                saldo_base__gt=0, minimo__isnull=False,
                saldo_base__lte=F("minimo"),
            )
        ).order_by("saldo_base", "nombre")[:5]
        presentacion_con_precio = ModeloPresentacion.objects.filter(
            producto_id=OuterRef("pk"), activa=True, precio_lista_bs__isnull=False
        )
        return {
            "stock_bajo": resumen["stock_bajo"],
            "agotados": resumen["agotados"],
            "productos_criticos": [{
                "producto_id": producto.pk,
                "nombre": producto.nombre,
                "saldo": producto.saldo_base,
                "minimo": producto.minimo,
            } for producto in criticos],
            "casos_pendientes": ModeloCasoInventario.objects.filter(
                estado="pendiente"
            ).count(),
            "sin_ubicacion": ModeloProducto.objects.filter(
                activo=True, ubicaciones_inventario__isnull=True
            ).count(),
            "sin_precio": ModeloProducto.objects.filter(activo=True)
            .annotate(tiene_precio=Exists(presentacion_con_precio))
            .filter(tiene_precio=False)
            .count(),
            "pendientes_catalogacion": ModeloCatalogacionLinea.objects.filter(
                estado="en_revision"
            ).count(),
        }

    @staticmethod
    def _importaciones(hoy):
        estados = ModeloPedido.objects.aggregate(
            en_preparacion=Count("pk", filter=Q(estado="en_preparacion")),
            en_gestion_con_agente=Count(
                "pk", filter=Q(estado="en_gestion_con_agente")
            ),
            confirmado=Count("pk", filter=Q(estado="confirmado")),
        )
        en_transito = ModeloContenedor.objects.filter(
            id_pedido__estado="confirmado"
        ).exclude(recepcion__estado="finalizada")
        proximo = (
            en_transito.filter(fecha_estimada_llegada__gte=hoy)
            .select_related("id_pedido")
            .order_by("fecha_estimada_llegada", "pk")
            .first()
        )
        return {
            "estados": estados,
            "en_transito": en_transito.count(),
            "recepciones_pendientes": ModeloRecepcionContenedor.objects.exclude(
                estado="finalizada"
            ).count(),
            "cotizaciones_pendientes": ModeloSolicitudCotizacion.objects.filter(
                estado="enviada"
            ).count(),
            "incidencias_pendientes": ModeloIncidenciaRecepcion.objects.filter(
                estado_registro="vigente", estado_resolucion="pendiente"
            ).count(),
            "proxima_llegada": None if not proximo else {
                "pedido_id": proximo.id_pedido_id,
                "pedido": proximo.id_pedido.numero_pedido,
                "contenedor": proximo.codigo_contenedor,
                "buque": proximo.buque,
                "fecha_estimada": proximo.fecha_estimada_llegada.isoformat(),
                "dias_restantes": (proximo.fecha_estimada_llegada - hoy).days,
            },
        }

    @staticmethod
    def _deuda(hoy):
        pagado_venta = (
            ModeloPagoAplicacion.objects.filter(
                venta_id=OuterRef("pk"), pago__estado="confirmado"
            )
            .values("venta_id")
            .annotate(total=Sum("monto_aplicado"))
            .values("total")[:1]
        )
        ventas_credito = ModeloVenta.objects.filter(
            estado="confirmada", condicion_pago="credito"
        ).annotate(
            total_pagado=Coalesce(
                Subquery(pagado_venta, output_field=DINERO), CERO_DINERO
            ),
            obligacion=Case(
                When(
                    plan_pago__isnull=False,
                    then=ExpressionWrapper(
                        F("plan_pago__pagado_previo") + F("plan_pago__total_plan"),
                        output_field=DINERO,
                    ),
                ),
                default=F("total_neto"),
                output_field=DINERO,
            ),
        ).annotate(
            saldo=Greatest(
                ExpressionWrapper(
                    F("obligacion") - F("total_pagado"), output_field=DINERO
                ),
                CERO_DINERO,
            )
        )
        deuda = ventas_credito.aggregate(
            total=Coalesce(Sum("saldo"), CERO_DINERO)
        )["total"]

        pagado_cuota = (
            ModeloAplicacionCuota.objects.filter(
                cuota_id=OuterRef("pk"), aplicacion__pago__estado="confirmado"
            )
            .values("cuota_id")
            .annotate(total=Sum("monto_aplicado"))
            .values("total")[:1]
        )
        cuotas_vencidas = ModeloCuotaPlanPago.objects.filter(
            fecha_vencimiento__lt=hoy
        ).annotate(
            pagado=Coalesce(
                Subquery(pagado_cuota, output_field=DINERO), CERO_DINERO
            )
        ).annotate(
            saldo=Greatest(
                ExpressionWrapper(
                    F("monto_total") - F("pagado"), output_field=DINERO
                ),
                CERO_DINERO,
            )
        ).filter(saldo__gt=0)
        vencimiento = cuotas_vencidas.aggregate(
            vencida=Coalesce(Sum("saldo"), CERO_DINERO),
            cuotas=Count("pk"),
        )
        return {
            "total": str(deuda),
            "vencida": str(vencimiento["vencida"]),
            "cuotas_vencidas": vencimiento["cuotas"],
        }

    def _pedidos_prioritarios(self, ahora):
        total_reservado = (
            ModeloDetallePedidoVenta.objects.filter(producto_pedido__pedido_id=OuterRef("pk"))
            .values("producto_pedido__pedido_id")
            .annotate(total=Sum("cantidad_base_reservada"))
            .values("total")[:1]
        )
        total_preparado = (
            ModeloEventoPreparacion.objects.filter(producto_pedido__pedido_id=OuterRef("pk"))
            .values("producto_pedido__pedido_id")
            .annotate(total=Sum("delta_cantidad_base"))
            .values("total")[:1]
        )
        pedidos = (
            ModeloPedidoVenta.objects.filter(estado__in=self.ESTADOS_PREPARACION)
            .select_related("cliente")
            .annotate(
                total_reservado=Coalesce(
                    Subquery(total_reservado, output_field=BigIntegerField()),
                    Value(0, output_field=BigIntegerField()),
                ),
                total_preparado=Coalesce(
                    Subquery(total_preparado, output_field=BigIntegerField()),
                    Value(0, output_field=BigIntegerField()),
                ),
            )
            .order_by("fecha_hora_entrega", "pk")[:5]
        )
        return [{
            "id_pedido": pedido.pk,
            "codigo": pedido.codigo,
            "cliente": (
                pedido.cliente.nombre_completo if pedido.cliente else "Sin cliente"
            ),
            "estado": pedido.estado,
            "fecha_entrega": (
                pedido.fecha_hora_entrega.isoformat()
                if pedido.fecha_hora_entrega else None
            ),
            "atrasado": bool(
                pedido.fecha_hora_entrega and pedido.fecha_hora_entrega < ahora
            ),
            "progreso": (
                round(
                    min(100, pedido.total_preparado * 100 / pedido.total_reservado),
                    1,
                )
                if pedido.total_reservado else 0
            ),
        } for pedido in pedidos]

    @staticmethod
    def _alertas(inventario, importaciones, deuda, preparacion):
        datos = [
            ("critica", "Productos agotados", inventario["agotados"], "/dashboard/inventario"),
            ("advertencia", "Productos con stock bajo", inventario["stock_bajo"], "/dashboard/inventario"),
            ("critica", "Pedidos de venta atrasados", preparacion["atrasados"], "/dashboard/ventas/preparacion"),
            ("advertencia", "Cotizaciones sin respuesta", importaciones["cotizaciones_pendientes"], "/dashboard/importaciones"),
            ("advertencia", "Incidencias de recepción pendientes", importaciones["incidencias_pendientes"], "/dashboard/importaciones"),
            ("critica", "Cuotas vencidas", deuda["cuotas_vencidas"], "/dashboard/ventas/cobros"),
        ]
        return [
            {"nivel": nivel, "titulo": titulo, "cantidad": cantidad, "ruta": ruta}
            for nivel, titulo, cantidad, ruta in datos if cantidad
        ]

    @staticmethod
    def _ventas_entre(desde, hasta):
        zona = timezone.get_current_timezone()
        inicio = timezone.make_aware(datetime.combine(desde, time.min), zona)
        fin = timezone.make_aware(
            datetime.combine(hasta + timedelta(days=1), time.min), zona
        )
        return ModeloVenta.objects.filter(
            estado="confirmada",
            fecha_confirmacion__gte=inicio,
            fecha_confirmacion__lt=fin,
        )

    @staticmethod
    def _clave_serie(fecha, granularidad):
        if granularidad == "mes":
            return fecha.strftime("%Y-%m")
        if granularidad == "semana":
            return f"sem-{(fecha.day - 1) // 7 + 1}"
        return fecha.isoformat()

    def _etiqueta_serie(self, fecha, granularidad):
        if granularidad == "mes":
            return self.MESES[fecha.month - 1]
        if granularidad == "semana":
            return f"Sem {(fecha.day - 1) // 7 + 1}"
        return fecha.strftime("%d/%m")
