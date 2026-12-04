from django.urls import path

from apps.inventory.presentation.views import AnularCasoView, AperturaProductoView, AumentoInventarioView, CasoInventarioDetalleView, CasosInventarioView, CerrarCasoView, ComprasProductoView, ConciliacionInventarioDetalleView, ConciliacionesInventarioView, ConfiguracionProductoView, ConfirmarPerdidaView, CorreccionesInventarioView, CorregirCasoView, InventarioListaView, InventarioProductoView, ReabrirCasoView, RecuperarCasoView, UbicacionDetalleView, UbicacionesView

app_name="inventory"
urlpatterns=[
    path("productos/",InventarioListaView.as_view(),name="productos"),
    path("productos/<int:producto_id>/",InventarioProductoView.as_view(),name="producto"),
    path("productos/<int:producto_id>/compras/",ComprasProductoView.as_view(),name="compras-producto"),
    path("productos/<int:producto_id>/apertura/",AperturaProductoView.as_view(),name="apertura"),
    path("productos/<int:producto_id>/configuracion/",ConfiguracionProductoView.as_view(),name="configuracion"),
    path("productos/<int:producto_id>/aumentos/",AumentoInventarioView.as_view(),name="aumento-inventario"),
    path("ubicaciones/",UbicacionesView.as_view(),name="ubicaciones"),
    path("ubicaciones/<int:ubicacion_id>/",UbicacionDetalleView.as_view(),name="ubicacion"),
    path("casos/",CasosInventarioView.as_view(),name="casos"),
    path("casos/<int:caso_id>/",CasoInventarioDetalleView.as_view(),name="caso"),
    path("casos/<int:caso_id>/confirmar/",ConfirmarPerdidaView.as_view(),name="confirmar-perdida"),
    path("casos/<int:caso_id>/cerrar/",CerrarCasoView.as_view(),name="cerrar-caso"),
    path("casos/<int:caso_id>/reabrir/",ReabrirCasoView.as_view(),name="reabrir-caso"),
    path("casos/<int:caso_id>/recuperar/",RecuperarCasoView.as_view(),name="recuperar-caso"),
    path("casos/<int:caso_id>/corregir/",CorregirCasoView.as_view(),name="corregir-caso"),
    path("casos/<int:caso_id>/anular/",AnularCasoView.as_view(),name="anular-caso"),
    path("correcciones/",CorreccionesInventarioView.as_view(),name="correcciones"),
    path("conciliaciones/",ConciliacionesInventarioView.as_view(),name="conciliaciones"),
    path("conciliaciones/<int:ingreso_id>/",ConciliacionInventarioDetalleView.as_view(),name="conciliacion"),
]
