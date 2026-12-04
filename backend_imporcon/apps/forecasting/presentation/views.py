from rest_framework.response import Response
from rest_framework.views import APIView

from apps.forecasting.application.dtos import (
    CrearBorradorPedidoDTO,
    DistribucionManualFamiliaDTO,
    GuardarPlanificacionCompraDTO,
    ParticipacionProductoDTO,
    SolicitudNecesidadCompraDTO,
    SolicitudPlanificacionPronosticoDTO,
    SolicitudPronosticoDTO,
)
from apps.forecasting.infrastructure.dependencies import (
    servicio_crear_borrador_pedido,
    servicio_generar_pronostico,
    servicio_generar_planificacion,
    servicio_calcular_necesidad_compra,
    servicio_listar_familias,
    servicio_listar_modelos,
    servicio_guardar_planificacion,
    servicio_listar_planificaciones,
    servicio_obtener_planificacion,
)
from apps.security.presentation.permissions import EsAdministrador
from apps.forecasting.presentation.serializers import (
    BorradorPedidoCreadoSerializer,
    CrearBorradorPedidoSerializer,
    GuardarPlanificacionCompraSerializer,
    ModeloPredictivoDisponibleSerializer,
    FamiliaPredictivaSerializer,
    ResultadoPronosticoSerializer,
    ResultadoPlanificacionPronosticoSerializer,
    SolicitudPlanificacionPronosticoSerializer,
    ResultadoNecesidadCompraSerializer,
    SolicitudNecesidadCompraSerializer,
    SolicitudPronosticoSerializer,
    PlanificacionCompraGuardadaSerializer,
)


def _manuales(datos):
    return tuple(
        DistribucionManualFamiliaDTO(
            familia=item["familia"],
            participaciones=tuple(
                ParticipacionProductoDTO(**participacion)
                for participacion in item["participaciones"]
            ),
        )
        for item in datos["distribuciones_manuales"]
    )


def _usuario_id(request):
    return (getattr(request, "usuario_payload", None) or {}).get("id_usuario")


class FamiliasPredictivasView(APIView):
    permission_classes = [EsAdministrador]

    def get(self, request):
        familias = servicio_listar_familias().ejecutar()
        return Response({"familias": FamiliaPredictivaSerializer(familias, many=True).data})


class ModelosPredictivosView(APIView):
    permission_classes = [EsAdministrador]

    def get(self, request):
        configuraciones = servicio_listar_modelos().ejecutar()
        salida = ModeloPredictivoDisponibleSerializer(configuraciones, many=True)
        return Response(salida.data)


class GenerarPronosticoView(APIView):
    permission_classes = [EsAdministrador]

    def post(self, request):
        entrada = SolicitudPronosticoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        resultado = servicio_generar_pronostico().ejecutar(
            SolicitudPronosticoDTO(**entrada.validated_data)
        )
        return Response(ResultadoPronosticoSerializer(resultado).data)


class GenerarPlanificacionPronosticoView(APIView):
    permission_classes = [EsAdministrador]

    def post(self, request):
        entrada = SolicitudPlanificacionPronosticoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        resultado = servicio_generar_planificacion().ejecutar(
            SolicitudPlanificacionPronosticoDTO(**entrada.validated_data)
        )
        return Response(ResultadoPlanificacionPronosticoSerializer(resultado).data)


class CalcularNecesidadCompraView(APIView):
    permission_classes = [EsAdministrador]

    def post(self, request):
        entrada = SolicitudNecesidadCompraSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data
        resultado = servicio_calcular_necesidad_compra().ejecutar(
            SolicitudNecesidadCompraDTO(
                fecha_estimada_llegada=datos["fecha_estimada_llegada"],
                semanas_cobertura=datos["semanas_cobertura"],
                familias=datos["familias"],
                distribuciones_manuales=_manuales(datos),
            )
        )
        return Response(ResultadoNecesidadCompraSerializer(resultado).data)
    GuardarPlanificacionCompraDTO,
    servicio_guardar_planificacion,
    servicio_listar_planificaciones,
    servicio_obtener_planificacion,
    GuardarPlanificacionCompraSerializer,
    PlanificacionCompraGuardadaSerializer,


class PlanificacionesCompraView(APIView):
    permission_classes = [EsAdministrador]

    def get(self, request):
        resultado = servicio_listar_planificaciones().ejecutar()
        return Response(
            {"planificaciones": PlanificacionCompraGuardadaSerializer(resultado, many=True).data}
        )

    def post(self, request):
        entrada = GuardarPlanificacionCompraSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data
        resultado = servicio_guardar_planificacion().ejecutar(
            GuardarPlanificacionCompraDTO(
                fecha_estimada_llegada=datos["fecha_estimada_llegada"],
                semanas_cobertura=datos["semanas_cobertura"],
                familias=datos["familias"],
                escenario=datos["escenario"],
                usuario_id=_usuario_id(request),
                distribuciones_manuales=_manuales(datos),
            )
        )
        return Response(PlanificacionCompraGuardadaSerializer(resultado).data, status=201)


class PlanificacionCompraDetalleView(APIView):
    permission_classes = [EsAdministrador]

    def get(self, request, planificacion_id):
        resultado = servicio_obtener_planificacion().ejecutar(planificacion_id)
        return Response(PlanificacionCompraGuardadaSerializer(resultado).data)


class CrearBorradorPedidoView(APIView):
    permission_classes = [EsAdministrador]

    def post(self, request, planificacion_id):
        entrada = CrearBorradorPedidoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        resultado = servicio_crear_borrador_pedido().ejecutar(
            CrearBorradorPedidoDTO(
                planificacion_id=planificacion_id,
                usuario_id=_usuario_id(request),
                **entrada.validated_data,
            )
        )
        return Response(BorradorPedidoCreadoSerializer(resultado).data, status=201)
