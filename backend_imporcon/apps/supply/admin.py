"""
Panel de administración del módulo de Abastecimiento e Importaciones.

Se registra lo mismo que la API, y no más. Cualquier registro adicional sería una
puerta trasera que no respeta las reglas de estado del dominio.
"""

from django.contrib import admin

from apps.supply.infrastructure.models import (
    ModeloAgenteCompra,
    ModeloConsultaPrecioReferencia,
    ModeloDocumentoPdfPedido,
    ModeloEnvioSolicitudCotizacion,
    ModeloHistorialCambioPedido,
    ModeloItemCotizacion,
    ModeloLineaPedido,
    ModeloPedido,
    ModeloProveedor,
    ModeloRondaCotizacion,
    ModeloSolicitudCotizacion,
)


@admin.register(ModeloAgenteCompra)
class AgenteCompraAdmin(admin.ModelAdmin):
    list_display = ("nombre", "empresa", "telefono_wechat", "email")
    search_fields = ("nombre", "empresa", "telefono_wechat")


@admin.register(ModeloProveedor)
class ProveedorAdmin(admin.ModelAdmin):
    list_display = ("codigo_tienda", "nombre", "telefono", "id_agente")
    search_fields = ("codigo_tienda", "nombre", "telefono")
    list_filter = ("id_agente",)


@admin.register(ModeloPedido)
class PedidoAdmin(admin.ModelAdmin):
    list_display = ("numero_pedido", "estado", "id_agente", "etiqueta_avance", "fecha_creacion")
    search_fields = ("numero_pedido", "nota_destino")
    list_filter = ("estado", "etiqueta_avance", "id_agente")
    readonly_fields = (
        "numero_pedido",
        "fecha_creacion",
        "fecha_paso_gestion",
        "fecha_excel_confirmado",
    )


@admin.register(ModeloLineaPedido)
class LineaPedidoAdmin(admin.ModelAdmin):
    list_display = (
        "id_linea",
        "id_pedido",
        "descripcion_corta",
        "cantidad",
        "precio_unitario_rmb",
        "estado_linea",
        "estado_planificacion",
        "agregada_post_gestion",
    )
    search_fields = ("descripcion_nueva", "proveedor_texto", "codigo_item_excel")
    list_filter = (
        "estado_linea",
        "estado_planificacion",
        "agregada_post_gestion",
        "requiere_revision",
        "id_pedido",
    )

    @admin.display(description="Descripción")
    def descripcion_corta(self, obj):
        if obj.producto_id:
            return "Producto %s" % obj.producto_id
        return (obj.descripcion_nueva or "—")[:60]


@admin.register(ModeloConsultaPrecioReferencia)
class ConsultaPrecioReferenciaAdmin(admin.ModelAdmin):
    list_display = ("id_linea", "precio_referencia_rmb", "disponible", "fecha_consulta")
    list_filter = ("disponible",)


@admin.register(ModeloSolicitudCotizacion)
class SolicitudCotizacionAdmin(admin.ModelAdmin):
    list_display = ("id_solicitud", "id_pedido", "estado", "fecha_creacion")
    list_filter = ("estado",)


@admin.register(ModeloItemCotizacion)
class ItemCotizacionAdmin(admin.ModelAdmin):
    list_display = ("id_item", "tipo", "id_linea", "cantidad_adicional", "estado_item", "id_solicitud")
    list_filter = ("tipo", "estado_item")


@admin.register(ModeloRondaCotizacion)
class RondaCotizacionAdmin(admin.ModelAdmin):
    list_display = ("id_item", "numero_ronda", "precio_unitario_rmb", "decision", "fecha_respuesta")
    list_filter = ("decision", "via_respuesta")


@admin.register(ModeloEnvioSolicitudCotizacion)
class EnvioSolicitudCotizacionAdmin(admin.ModelAdmin):
    list_display = ("id_solicitud", "metodo", "estado_token", "fecha_envio", "fecha_expiracion")
    list_filter = ("metodo", "estado_token")
    readonly_fields = ("token_formulario",)


@admin.register(ModeloDocumentoPdfPedido)
class DocumentoPdfPedidoAdmin(admin.ModelAdmin):
    list_display = ("id_pedido", "fecha_generacion")
    readonly_fields = ("fecha_generacion",)


@admin.register(ModeloHistorialCambioPedido)
class HistorialCambioPedidoAdmin(admin.ModelAdmin):
    list_display = ("id_pedido", "descripcion_cambio", "origen_cambio", "id_usuario", "fecha_cambio")
    list_filter = ("origen_cambio",)
    readonly_fields = ("fecha_cambio",)
