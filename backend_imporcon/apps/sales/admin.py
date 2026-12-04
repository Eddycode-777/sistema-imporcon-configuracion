from django.contrib import admin

from apps.sales.infrastructure.models import (
    ModeloDetallePedidoVenta,
    ModeloProductoPedidoVenta,
    ModeloEventoPreparacion,
    ModeloIncidenciaPreparacion,
    ModeloPedidoPreparador,
    ModeloPedidoVenta,
    ModeloVenta,
    ModeloDetalleVenta,
    ModeloPago,
    ModeloPagoMedio,
    ModeloPagoAplicacion,
    ModeloPlanPago,
    ModeloCuotaPlanPago,
    ModeloAplicacionCuota,
    ModeloEnvioDocumento,
)

admin.site.register(ModeloPedidoVenta)
admin.site.register(ModeloDetallePedidoVenta)
admin.site.register(ModeloProductoPedidoVenta)
admin.site.register(ModeloPedidoPreparador)
admin.site.register(ModeloEventoPreparacion)
admin.site.register(ModeloIncidenciaPreparacion)
admin.site.register(ModeloVenta)
admin.site.register(ModeloDetalleVenta)
admin.site.register(ModeloPago)
admin.site.register(ModeloPagoMedio)
admin.site.register(ModeloPagoAplicacion)
admin.site.register(ModeloEnvioDocumento)
admin.site.register(ModeloPlanPago)
admin.site.register(ModeloCuotaPlanPago)
admin.site.register(ModeloAplicacionCuota)
