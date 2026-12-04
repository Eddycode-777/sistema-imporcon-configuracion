from rest_framework.response import Response
from rest_framework.views import APIView

from apps.dashboard.application.services import DashboardService
from apps.dashboard.infrastructure.repositories import RepositorioDashboard, RelojDashboard
from apps.security.presentation.permissions import EsAdministrador
from .serializers import ConsultaDashboardSerializer


class ResumenAdministradorView(APIView):
    permission_classes = [EsAdministrador]

    def get(self, request):
        consulta = ConsultaDashboardSerializer(data=request.query_params)
        consulta.is_valid(raise_exception=True)
        servicio = DashboardService(RepositorioDashboard(), RelojDashboard())
        return Response(servicio.resumen_administrador(consulta.validated_data["periodo"]))
