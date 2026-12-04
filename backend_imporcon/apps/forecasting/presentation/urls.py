from django.urls import path

from apps.forecasting.presentation.views import (
    CrearBorradorPedidoView,
    CalcularNecesidadCompraView,
    FamiliasPredictivasView,
    GenerarPlanificacionPronosticoView,
    GenerarPronosticoView,
    ModelosPredictivosView,
    PlanificacionCompraDetalleView,
    PlanificacionesCompraView,
)


app_name = "forecasting"

urlpatterns = [
    path("familias/", FamiliasPredictivasView.as_view(), name="familias"),
    path("modelos/", ModelosPredictivosView.as_view(), name="modelos"),
    path("pronosticos/", GenerarPronosticoView.as_view(), name="pronosticos"),
    path(
        "pronosticos/planificacion/",
        GenerarPlanificacionPronosticoView.as_view(),
        name="pronosticos-planificacion",
    ),
    path(
        "necesidades-compra/",
        CalcularNecesidadCompraView.as_view(),
        name="necesidades-compra",
    ),
    path(
        "planificaciones/",
        PlanificacionesCompraView.as_view(),
        name="planificaciones",
    ),
    path(
        "planificaciones/<int:planificacion_id>/",
        PlanificacionCompraDetalleView.as_view(),
        name="planificacion-detalle",
    ),
    path(
        "planificaciones/<int:planificacion_id>/crear-borrador-pedido/",
        CrearBorradorPedidoView.as_view(),
        name="crear-borrador-pedido",
    ),
]
