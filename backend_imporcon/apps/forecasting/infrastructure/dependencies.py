from functools import lru_cache

from django.conf import settings
from django.utils import timezone

from apps.forecasting.application.services import (
    CalcularNecesidadCompraService,
    GenerarPlanificacionPronosticoService,
    GenerarPronosticoService,
    ListarFamiliasPredictivasService,
    ListarModelosPredictivosService,
    CrearBorradorPedidoService,
    GuardarPlanificacionCompraService,
    ListarPlanificacionesCompraService,
    ObtenerPlanificacionCompraService,
)
from apps.forecasting.infrastructure.family_repository import RepositorioFamiliasPredictivas
from apps.forecasting.infrastructure.predictive_calendar import CalendarioPredictivoComercial
from apps.forecasting.infrastructure.planning_repository import RepositorioDatosPlanificacionCompra
from apps.forecasting.infrastructure.prophet_repository import RepositorioModelosProphet
from apps.forecasting.infrastructure.planning_persistence import (
    CreadorBorradorPedidoAbastecimiento,
    RepositorioPlanificacionesCompra,
)


@lru_cache(maxsize=1)
def repositorio_modelos_predictivos() -> RepositorioModelosProphet:
    return RepositorioModelosProphet(settings.FORECASTING_MODELS_DIR)


def servicio_generar_pronostico() -> GenerarPronosticoService:
    return GenerarPronosticoService(
        repositorio_modelos_predictivos(),
        CalendarioPredictivoComercial(),
    )


def servicio_listar_modelos() -> ListarModelosPredictivosService:
    return ListarModelosPredictivosService(repositorio_modelos_predictivos())


def servicio_listar_familias() -> ListarFamiliasPredictivasService:
    return ListarFamiliasPredictivasService(RepositorioFamiliasPredictivas())


def servicio_generar_planificacion() -> GenerarPlanificacionPronosticoService:
    repositorio = repositorio_modelos_predictivos()
    generador = GenerarPronosticoService(repositorio, CalendarioPredictivoComercial())
    return GenerarPlanificacionPronosticoService(
        generador,
        repositorio,
        proveedor_hoy=timezone.localdate,
    )


def servicio_calcular_necesidad_compra() -> CalcularNecesidadCompraService:
    return CalcularNecesidadCompraService(
        servicio_generar_planificacion(),
        RepositorioDatosPlanificacionCompra(),
    )


def servicio_guardar_planificacion() -> GuardarPlanificacionCompraService:
    return GuardarPlanificacionCompraService(
        servicio_calcular_necesidad_compra(),
        RepositorioPlanificacionesCompra(),
        repositorio_modelos_predictivos(),
    )


def servicio_listar_planificaciones() -> ListarPlanificacionesCompraService:
    return ListarPlanificacionesCompraService(RepositorioPlanificacionesCompra())


def servicio_obtener_planificacion() -> ObtenerPlanificacionCompraService:
    return ObtenerPlanificacionCompraService(RepositorioPlanificacionesCompra())


def servicio_crear_borrador_pedido() -> CrearBorradorPedidoService:
    return CrearBorradorPedidoService(CreadorBorradorPedidoAbastecimiento())
