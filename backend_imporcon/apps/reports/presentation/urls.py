from django.urls import path

from .views import ExportarAbastecimientoView, ExportarCuentasPorCobrarView, ExportarInventarioView, ExportarVentasView, ReporteAbastecimientoView, ReporteCuentasPorCobrarView, ReporteInventarioView, ReporteVentasView


app_name = "reports"
urlpatterns = [
    path("ventas/", ReporteVentasView.as_view(), name="ventas"),
    path("ventas/exportar/", ExportarVentasView.as_view(), name="ventas-exportar"),
    path("inventario/", ReporteInventarioView.as_view(), name="inventario"),
    path("inventario/exportar/", ExportarInventarioView.as_view(), name="inventario-exportar"),
    path("cuentas-por-cobrar/", ReporteCuentasPorCobrarView.as_view(), name="cuentas-por-cobrar"),
    path("cuentas-por-cobrar/exportar/", ExportarCuentasPorCobrarView.as_view(), name="cuentas-por-cobrar-exportar"),
    path("abastecimiento/", ReporteAbastecimientoView.as_view(), name="abastecimiento"),
    path("abastecimiento/exportar/", ExportarAbastecimientoView.as_view(), name="abastecimiento-exportar"),
]
