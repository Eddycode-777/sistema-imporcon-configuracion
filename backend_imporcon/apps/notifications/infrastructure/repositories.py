from decimal import Decimal

from django.db import transaction
from django.db.models import DecimalField, F, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.catalog.infrastructure.models import ModeloProducto
from apps.inventory.infrastructure.models import ModeloConfiguracionInventario, ModeloMovimientoInventario
from apps.notifications.infrastructure.models import ModeloNotificacion
from apps.sales.infrastructure.models import ModeloCuotaPlanPago, ModeloPedidoVenta
from apps.security.infrastructure.models import ModeloUsuario
from apps.supply.infrastructure.models import ModeloContenedor


class RelojNotificaciones:
    def ahora(self):
        return timezone.now()

    def hoy(self):
        return timezone.localdate()


class RepositorioNotificaciones:
    def _administradores(self):
        return ModeloUsuario.objects.filter(
            estado_usuario="ACTIVO", id_rol__nombre_rol="ADMINISTRADOR"
        ).values_list("pk", flat=True)

    @transaction.atomic
    def crear_o_actualizar(self, evento):
        creadas = 0
        for usuario_id in self._administradores():
            _, creada = ModeloNotificacion.objects.update_or_create(
                destinatario_id=usuario_id,
                clave_evento=evento.clave_evento,
                vigente=True,
                defaults={
                    "tipo": evento.tipo,
                    "nivel": evento.nivel,
                    "titulo": evento.titulo,
                    "mensaje": evento.mensaje,
                    "ruta": evento.ruta,
                    "datos": evento.datos,
                },
            )
            creadas += int(creada)
        return creadas

    def resolver_clave(self, clave_evento, ahora):
        return ModeloNotificacion.objects.filter(clave_evento=clave_evento, vigente=True).update(
            vigente=False, fecha_resolucion=ahora
        )

    def resolver_ausentes(self, tipo, claves_vigentes, ahora):
        qs = ModeloNotificacion.objects.filter(tipo=tipo, vigente=True)
        if claves_vigentes:
            qs = qs.exclude(clave_evento__in=claves_vigentes)
        return qs.update(vigente=False, fecha_resolucion=ahora)

    def condicion_stock(self, producto_id):
        config = ModeloConfiguracionInventario.objects.filter(
            producto_id=producto_id, operacion_apertura__isnull=False
        ).select_related("producto").first()
        if not config or not config.producto.activo:
            return None
        cantidades = ModeloMovimientoInventario.objects.filter(producto_id=producto_id).values("direccion").annotate(
            total=Sum("cantidad_base")
        )
        saldo = sum((x["total"] if x["direccion"] == "entrada" else -x["total"] for x in cantidades), 0)
        return {
            "producto": config.producto.nombre,
            "saldo_base": saldo,
            "stock_minimo_base": config.stock_minimo_base,
        }

    def pedido_preparado(self, pedido_id):
        return ModeloPedidoVenta.objects.filter(pk=pedido_id, estado="preparado").values("codigo").first()

    def productos_con_inventario(self):
        return list(ModeloConfiguracionInventario.objects.filter(
            producto__activo=True, operacion_apertura__isnull=False
        ).values_list("producto_id", flat=True))

    def pedidos_preparados_ids(self):
        return list(ModeloPedidoVenta.objects.filter(estado="preparado").values_list("pk", flat=True))

    def cuotas_vencidas(self, hoy):
        dinero = DecimalField(max_digits=14, decimal_places=2)
        filas = ModeloCuotaPlanPago.objects.filter(fecha_vencimiento__lt=hoy).annotate(
            pagado=Coalesce(
                Sum(
                    "aplicaciones_pago__monto_aplicado",
                    filter=Q(aplicaciones_pago__aplicacion__pago__estado="confirmado"),
                ),
                Value(Decimal("0.00"), output_field=dinero),
            )
        ).filter(pagado__lt=F("monto_total")).select_related("plan__venta__cliente").order_by("fecha_vencimiento", "pk")
        return [{
            "cuota_id": cuota.pk,
            "venta_id": cuota.plan.venta_id,
            "venta": cuota.plan.venta.codigo,
            "cliente_id": cuota.plan.venta.cliente_id,
            "cliente": cuota.plan.venta.cliente.nombre_completo,
            "fecha_vencimiento": cuota.fecha_vencimiento.isoformat(),
            "saldo": str(cuota.monto_total - cuota.pagado),
        } for cuota in filas]

    def llegadas_proximas(self, desde, hasta):
        filas = ModeloContenedor.objects.filter(
            id_pedido__estado="confirmado",
            fecha_estimada_llegada__gte=desde,
            fecha_estimada_llegada__lte=hasta,
        ).filter(Q(recepcion__isnull=True) | ~Q(recepcion__estado="finalizada")).select_related("id_pedido").order_by(
            "fecha_estimada_llegada", "pk"
        )
        return [{
            "contenedor_id": fila.pk,
            "contenedor": fila.codigo_contenedor,
            "pedido_id": fila.id_pedido_id,
            "pedido": fila.id_pedido.numero_pedido,
            "fecha_estimada_llegada": fila.fecha_estimada_llegada,
        } for fila in filas]

    def listar(self, destinatario_id, pagina, tamano, solo_no_leidas, estado, tipo, nivel, vigencia, q):
        qs = ModeloNotificacion.objects.filter(destinatario_id=destinatario_id)
        if solo_no_leidas or estado == "no_leidas":
            qs = qs.filter(leida=False)
        elif estado == "leidas":
            qs = qs.filter(leida=True)
        if tipo:
            qs = qs.filter(tipo=tipo)
        if nivel:
            qs = qs.filter(nivel=nivel)
        if vigencia == "vigentes":
            qs = qs.filter(vigente=True)
        elif vigencia == "resueltas":
            qs = qs.filter(vigente=False)
        if q:
            texto = q.strip()
            qs = qs.filter(Q(titulo__icontains=texto) | Q(mensaje__icontains=texto))
        total = qs.count()
        inicio = (pagina - 1) * tamano
        filas = qs[inicio:inicio + tamano]
        return {
            "resultados": [self._serializar(x) for x in filas],
            "paginacion": {
                "pagina": pagina,
                "tamano_pagina": tamano,
                "total": total,
                "total_paginas": max(1, (total + tamano - 1) // tamano),
            },
        }

    def contar_no_leidas(self, destinatario_id):
        return ModeloNotificacion.objects.filter(destinatario_id=destinatario_id, leida=False).count()

    def marcar_leida(self, notificacion_id, destinatario_id, ahora):
        notificacion = ModeloNotificacion.objects.filter(
            pk=notificacion_id, destinatario_id=destinatario_id
        ).first()
        if not notificacion:
            return None
        if not notificacion.leida:
            notificacion.leida = True
            notificacion.fecha_leida = ahora
            notificacion.save(update_fields=["leida", "fecha_leida", "fecha_actualizacion"])
        return self._serializar(notificacion)

    def marcar_todas_leidas(self, destinatario_id, ahora):
        return ModeloNotificacion.objects.filter(destinatario_id=destinatario_id, leida=False).update(
            leida=True, fecha_leida=ahora
        )

    def limpiar_historicas(self, limite):
        borradas, _ = ModeloNotificacion.objects.filter(
            vigente=False, leida=True, fecha_resolucion__lt=limite
        ).delete()
        return borradas

    @staticmethod
    def _serializar(n):
        return {
            "id_notificacion": n.pk,
            "tipo": n.tipo,
            "nivel": n.nivel,
            "titulo": n.titulo,
            "mensaje": n.mensaje,
            "ruta": n.ruta,
            "datos": n.datos,
            "leida": n.leida,
            "vigente": n.vigente,
            "fecha_creacion": n.fecha_creacion,
            "fecha_leida": n.fecha_leida,
        }
