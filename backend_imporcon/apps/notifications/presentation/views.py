from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.notifications.application.services import NotificacionesService
from apps.notifications.infrastructure.repositories import RepositorioNotificaciones, RelojNotificaciones
from apps.security.presentation.permissions import EsAdministrador
from .serializers import ListadoNotificacionesSerializer


def _servicio():
    return NotificacionesService(RepositorioNotificaciones(), RelojNotificaciones())


def _usuario_id(request):
    return request.usuario_payload["id_usuario"]


class NotificacionesView(APIView):
    permission_classes = [EsAdministrador]

    def get(self, request):
        consulta = ListadoNotificacionesSerializer(data=request.query_params)
        consulta.is_valid(raise_exception=True)
        return Response(_servicio().listar(_usuario_id(request), **consulta.validated_data))


class ContadorNotificacionesView(APIView):
    permission_classes = [EsAdministrador]

    def get(self, request):
        return Response(_servicio().contador(_usuario_id(request)))


class LeerNotificacionView(APIView):
    permission_classes = [EsAdministrador]

    def patch(self, request, notificacion_id):
        resultado = _servicio().marcar_leida(notificacion_id, _usuario_id(request))
        if resultado is None:
            return Response({"error": "Notificación no encontrada."}, status=status.HTTP_404_NOT_FOUND)
        return Response(resultado)


class LeerTodasNotificacionesView(APIView):
    permission_classes = [EsAdministrador]

    def post(self, request):
        return Response(_servicio().marcar_todas_leidas(_usuario_id(request)))
