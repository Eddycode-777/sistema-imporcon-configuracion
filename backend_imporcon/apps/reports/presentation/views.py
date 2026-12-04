from django.http import HttpResponse
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.reports.application.dtos import FiltroAbastecimientoDTO, FiltroCobranzaDTO, FiltroInventarioDTO, FiltroVentasDTO
from apps.reports.application.services import ReportesService
from apps.reports.infrastructure.repositories import RepositorioReportes, RelojReportes
from apps.reports.infrastructure.documents import GeneradorDocumentosReportes
from apps.security.presentation.permissions import EsAdministrador
from .serializers import FormatoExportacionSerializer, ReporteAbastecimientoSerializer, ReporteCobranzaSerializer, ReporteInventarioSerializer, ReporteVentasSerializer


def _servicio(con_documentos=False):
    generador = GeneradorDocumentosReportes() if con_documentos else None
    return ReportesService(RepositorioReportes(), RelojReportes(), generador)


def _formato(request):
    serializer = FormatoExportacionSerializer(data=request.query_params)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data["formato"]


def _archivo(documento):
    respuesta = HttpResponse(documento["contenido"], content_type=documento["mime"])
    respuesta["Content-Disposition"] = f'attachment; filename="{documento["nombre"]}"'
    respuesta["X-Content-Type-Options"] = "nosniff"
    return respuesta


class ReporteVentasView(APIView):
    permission_classes = [EsAdministrador]

    def get(self, request):
        serializer = ReporteVentasSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        return Response(_servicio().ventas(FiltroVentasDTO(**serializer.validated_data)))


class ReporteInventarioView(APIView):
    permission_classes = [EsAdministrador]

    def get(self, request):
        serializer = ReporteInventarioSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        return Response(_servicio().inventario(FiltroInventarioDTO(**serializer.validated_data)))


class ReporteCuentasPorCobrarView(APIView):
    permission_classes = [EsAdministrador]

    def get(self, request):
        serializer = ReporteCobranzaSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        return Response(_servicio().cuentas_por_cobrar(FiltroCobranzaDTO(**serializer.validated_data)))


class ReporteAbastecimientoView(APIView):
    permission_classes = [EsAdministrador]

    def get(self, request):
        serializer = ReporteAbastecimientoSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        return Response(_servicio().abastecimiento(FiltroAbastecimientoDTO(**serializer.validated_data)))


class ExportarVentasView(APIView):
    permission_classes = [EsAdministrador]

    def get(self, request):
        serializer = ReporteVentasSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        documento = _servicio(True).exportar_ventas(
            FiltroVentasDTO(**serializer.validated_data), _formato(request)
        )
        return _archivo(documento)


class ExportarInventarioView(APIView):
    permission_classes = [EsAdministrador]

    def get(self, request):
        serializer = ReporteInventarioSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        documento = _servicio(True).exportar_inventario(
            FiltroInventarioDTO(**serializer.validated_data), _formato(request)
        )
        return _archivo(documento)


class ExportarCuentasPorCobrarView(APIView):
    permission_classes = [EsAdministrador]

    def get(self, request):
        serializer = ReporteCobranzaSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        documento = _servicio(True).exportar_cuentas_por_cobrar(
            FiltroCobranzaDTO(**serializer.validated_data), _formato(request)
        )
        return _archivo(documento)


class ExportarAbastecimientoView(APIView):
    permission_classes = [EsAdministrador]

    def get(self, request):
        serializer = ReporteAbastecimientoSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        documento = _servicio(True).exportar_abastecimiento(
            FiltroAbastecimientoDTO(**serializer.validated_data), _formato(request)
        )
        return _archivo(documento)
