from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.clients.application.dtos import (
    ActualizarClienteDTO,
    ActualizarDescuentosDTO,
    ClienteDTO,
    FiltroClientesDTO,
)
from apps.clients.application.services import ClientesService
from apps.clients.infrastructure.audit import AuditoriaClientesAdapter
from apps.clients.infrastructure.repositories import RepositorioClientes, UnitOfWorkClientesDjango
from apps.clients.presentation.permissions import ClientesAdministrador
from apps.clients.presentation.serializers import (
    ActualizarClienteSerializer,
    CambioCreditoSerializer,
    CambioEstadoSerializer,
    ClienteSerializer,
    CoincidenciasSerializer,
    DescuentosSerializer,
    FiltroClientesSerializer,
    LimitesCreditoSerializer,
)


def _servicio():
    return ClientesService(
        RepositorioClientes(), UnitOfWorkClientesDjango(), AuditoriaClientesAdapter()
    )


def _usuario(request):
    return (getattr(request, "usuario_payload", None) or {}).get("id_usuario")


def _ip(request):
    reenviada = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return reenviada.split(",")[0].strip() if reenviada else request.META.get("REMOTE_ADDR", "")


class ClientesListCreateView(APIView):
    permission_classes = [ClientesAdministrador]

    def get(self, request):
        serializer = FiltroClientesSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        activo = {"activos": True, "inactivos": False, "todos": None}[d["estado"]]
        return Response(_servicio().listar(FiltroClientesDTO(
            texto=d["q"], clasificacion=d["clasificacion"],
            estado_credito=d["estado_credito"], activo=activo,
            pagina=d["pagina"], tamano=d["tamano"],
        )))

    def post(self, request):
        serializer = ClienteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(
            _servicio().crear(ClienteDTO(**serializer.validated_data), _usuario(request), _ip(request)),
            status=status.HTTP_201_CREATED,
        )


class ClienteDetailView(APIView):
    permission_classes = [ClientesAdministrador]

    def get(self, request, cliente_id):
        return Response(_servicio().detalle(cliente_id))

    def patch(self, request, cliente_id):
        serializer = ActualizarClienteSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        return Response(_servicio().actualizar(
            cliente_id, ActualizarClienteDTO(**serializer.validated_data),
            _usuario(request), _ip(request),
        ))


class ClienteCreditoView(APIView):
    permission_classes = [ClientesAdministrador]

    def patch(self, request, cliente_id):
        serializer = CambioCreditoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        return Response(_servicio().cambiar_credito(
            cliente_id, d["estado_credito"], d["motivo"], _usuario(request), _ip(request)
        ))


class ClienteLimitesCreditoView(APIView):
    permission_classes = [ClientesAdministrador]

    def patch(self, request, cliente_id):
        serializer = LimitesCreditoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        return Response(_servicio().actualizar_limites_credito(
            cliente_id, d["limite_creditos_activos"], d["limite_credito_bs"], d["motivo"],
            _usuario(request), _ip(request),
        ))


class ClienteEstadoView(APIView):
    permission_classes = [ClientesAdministrador]

    def patch(self, request, cliente_id):
        serializer = CambioEstadoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        return Response(_servicio().cambiar_estado(
            cliente_id, d["activo"], d["motivo"], _usuario(request), _ip(request)
        ))


class CoincidenciasClientesView(APIView):
    permission_classes = [ClientesAdministrador]

    def get(self, request):
        serializer = CoincidenciasSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        return Response(_servicio().coincidencias(serializer.validated_data["q"]))


class DescuentosClientesView(APIView):
    permission_classes = [ClientesAdministrador]

    def get(self, request):
        return Response(_servicio().descuentos())

    def put(self, request):
        serializer = DescuentosSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        return Response(_servicio().actualizar_descuentos(
            ActualizarDescuentosDTO(d["nuevo"], d["fijo"], d["version"]),
            _usuario(request), _ip(request),
        ))

