from datetime import timedelta

from apps.notifications.domain.constants import (
    DIAS_ANTICIPACION_LLEGADA,
    NivelNotificacion,
    TipoNotificacion,
)
from apps.notifications.domain.entities import EventoNotificacion


class NotificacionesService:
    def __init__(self, repositorio, reloj):
        self.repo = repositorio
        self.reloj = reloj

    def sincronizar_stock(self, producto_id):
        condicion = self.repo.condicion_stock(producto_id)
        ahora = self.reloj.ahora()
        clave_bajo = f"stock_bajo:{producto_id}"
        clave_agotado = f"producto_agotado:{producto_id}"
        if not condicion:
            self.repo.resolver_clave(clave_bajo, ahora)
            self.repo.resolver_clave(clave_agotado, ahora)
            return None

        saldo = condicion["saldo_base"]
        minimo = condicion["stock_minimo_base"]
        nombre = condicion["producto"]
        if saldo <= 0:
            self.repo.resolver_clave(clave_bajo, ahora)
            return self.repo.crear_o_actualizar(EventoNotificacion(
                tipo=TipoNotificacion.PRODUCTO_AGOTADO.value,
                nivel=NivelNotificacion.CRITICA.value,
                clave_evento=clave_agotado,
                titulo="Producto agotado",
                mensaje=f"{nombre} no tiene existencias disponibles.",
                ruta="/dashboard/inventario",
                datos={"producto_id": producto_id, "saldo_base": saldo, "stock_minimo_base": minimo},
            ))
        self.repo.resolver_clave(clave_agotado, ahora)
        if minimo is not None and saldo <= minimo:
            return self.repo.crear_o_actualizar(EventoNotificacion(
                tipo=TipoNotificacion.STOCK_BAJO.value,
                nivel=NivelNotificacion.ADVERTENCIA.value,
                clave_evento=clave_bajo,
                titulo="Stock bajo",
                mensaje=f"{nombre} tiene {saldo} unidades base; su mínimo es {minimo}.",
                ruta="/dashboard/inventario",
                datos={"producto_id": producto_id, "saldo_base": saldo, "stock_minimo_base": minimo},
            ))
        self.repo.resolver_clave(clave_bajo, ahora)
        return None

    def sincronizar_pedido_preparado(self, pedido_id):
        pedido = self.repo.pedido_preparado(pedido_id)
        clave = f"pedido_preparado:{pedido_id}"
        if not pedido:
            self.repo.resolver_clave(clave, self.reloj.ahora())
            return None
        return self.repo.crear_o_actualizar(EventoNotificacion(
            tipo=TipoNotificacion.PEDIDO_PREPARADO.value,
            nivel=NivelNotificacion.INFO.value,
            clave_evento=clave,
            titulo="Pedido preparado",
            mensaje=f"El pedido {pedido['codigo']} está listo para convertirse en venta.",
            ruta=f"/dashboard/ventas/pedidos/{pedido_id}",
            datos={"pedido_id": pedido_id, "codigo": pedido["codigo"]},
        ))

    def inicializar_alertas_operativas(self):
        productos = self.repo.productos_con_inventario()
        pedidos = self.repo.pedidos_preparados_ids()
        for producto_id in productos:
            self.sincronizar_stock(producto_id)
        for pedido_id in pedidos:
            self.sincronizar_pedido_preparado(pedido_id)
        return {"productos_revisados": len(productos), "pedidos_preparados": len(pedidos)}

    def ejecutar_revision_diaria(self, dias_llegada=DIAS_ANTICIPACION_LLEGADA):
        hoy = self.reloj.hoy()
        ahora = self.reloj.ahora()
        cuotas = self.repo.cuotas_vencidas(hoy)
        claves_cuotas = []
        for cuota in cuotas:
            clave = f"cuota_vencida:{cuota['cuota_id']}"
            claves_cuotas.append(clave)
            self.repo.crear_o_actualizar(EventoNotificacion(
                tipo=TipoNotificacion.CUOTA_VENCIDA.value,
                nivel=NivelNotificacion.CRITICA.value,
                clave_evento=clave,
                titulo="Cuota vencida",
                mensaje=f"{cuota['cliente']} tiene Bs {cuota['saldo']} vencidos en la venta {cuota['venta']}.",
                ruta="/dashboard/ventas/cobros",
                datos=cuota,
            ))
        self.repo.resolver_ausentes(
            TipoNotificacion.CUOTA_VENCIDA.value, claves_cuotas, ahora
        )

        llegadas = self.repo.llegadas_proximas(hoy, hoy + timedelta(days=dias_llegada))
        claves_llegadas = []
        for llegada in llegadas:
            clave = f"llegada_proxima:{llegada['contenedor_id']}"
            claves_llegadas.append(clave)
            dias = (llegada["fecha_estimada_llegada"] - hoy).days
            texto_dias = "hoy" if dias == 0 else f"en {dias} día(s)"
            self.repo.crear_o_actualizar(EventoNotificacion(
                tipo=TipoNotificacion.LLEGADA_PROXIMA.value,
                nivel=NivelNotificacion.ADVERTENCIA.value,
                clave_evento=clave,
                titulo="Llegada próxima",
                mensaje=f"El contenedor {llegada['contenedor']} del pedido {llegada['pedido']} llegará {texto_dias}.",
                ruta=f"/dashboard/importaciones/pedidos/{llegada['pedido_id']}",
                datos={**llegada, "fecha_estimada_llegada": llegada["fecha_estimada_llegada"].isoformat()},
            ))
        self.repo.resolver_ausentes(
            TipoNotificacion.LLEGADA_PROXIMA.value, claves_llegadas, ahora
        )
        return {"cuotas_vencidas": len(cuotas), "llegadas_proximas": len(llegadas)}

    def listar(self, destinatario_id, pagina=1, tamano=15, solo_no_leidas=False,
               estado="todos", tipo="", nivel="", vigencia="todas", q=""):
        return self.repo.listar(
            destinatario_id, pagina, tamano, solo_no_leidas,
            estado, tipo, nivel, vigencia, q,
        )

    def contador(self, destinatario_id):
        return {"no_leidas": self.repo.contar_no_leidas(destinatario_id)}

    def marcar_leida(self, notificacion_id, destinatario_id):
        return self.repo.marcar_leida(notificacion_id, destinatario_id, self.reloj.ahora())

    def marcar_todas_leidas(self, destinatario_id):
        return {"actualizadas": self.repo.marcar_todas_leidas(destinatario_id, self.reloj.ahora())}

    def limpiar_historicas(self, dias_retencion):
        limite = self.reloj.ahora() - timedelta(days=dias_retencion)
        return self.repo.limpiar_historicas(limite)
