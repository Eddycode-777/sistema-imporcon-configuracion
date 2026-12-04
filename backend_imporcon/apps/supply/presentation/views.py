"""
Vistas del Módulo de Abastecimiento e Importaciones — IMPORCON S.R.L.

Cada vista:
  1. Valida la entrada con un Serializer.
  2. Construye el DTO correspondiente.
  3. Llama al servicio de Application.
  4. Serializa el DTO de salida y lo devuelve como JSON.

Las vistas NO contienen lógica de negocio. Ni una comparación de estados, ni una
ventana de 48 horas, ni un cálculo de precio. Todo eso vive en el dominio, y esta capa
solo traduce HTTP.

Las únicas dos cosas que hacen además de traducir son resolver el `usuario_id` del
JWT —que el historial de cambios exige— y convertir DTOs a JSON.
"""

from dataclasses import asdict
from datetime import date, datetime
from decimal import Decimal
import json
import logging
from pathlib import Path

from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.exceptions import ParseError
from rest_framework.response import Response
from rest_framework.views import APIView
from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse

from apps.supply.application.dtos.cotizacion_dto import (
    CrearSolicitudCotizacionDTO,
    DecidirItemDTO,
    EnviarSolicitudDTO,
    RegistrarConsultaReferenciaDTO,
    RegistrarItemCotizacionDTO,
    RegistrarCotizacionManualDTO,
    RegistrarRespuestaItemDTO,
    ResponderFormularioDTO,
)
from apps.supply.application.dtos.pedido_dto import (
    ActualizarLineaDTO,
    ActualizarPedidoDTO,
    CrearLineaDTO,
    CrearPedidoDTO,
    CrearProveedorDTO,
    RegistrarPrecioNegociadoDTO,
)
from apps.supply.application.services.cotizacion_service import CotizacionService
from apps.supply.application.services.pedido_service import PedidoService
from apps.supply.application.services.registro_cotizacion_manual_service import (
    RegistroCotizacionManualService,
)
from apps.supply.application.services.importacion_excel_service import ImportacionExcelService
from apps.supply.application.services.recepcion_service import RecepcionService
from apps.security.infrastructure.audit_logger import RegistradorAuditoriaDual
from apps.supply.infrastructure.exportacion_acceso_cotizacion import generar_pdf_acceso_cotizacion
from apps.supply.infrastructure.exportacion_confirmacion import GeneradorPdfConfirmacion
from apps.supply.infrastructure.importacion_excel_gateway import ImportacionExcelGateway
from apps.supply.infrastructure.recepcion_repository import RepositorioRecepcion
from apps.supply.domain.exceptions import CampoObligatorioError, OperacionNoPermitidaError
from apps.supply.infrastructure.exportacion_planificacion import (
    generar_excel_planificacion,
    generar_pdf_planificacion,
    generar_pdf_resumen_vigente,
)
from apps.supply.infrastructure.repositories import (
    RepositorioAgenteCompra,
    RepositorioConsultaPrecioReferencia,
    RepositorioDocumentoPedido,
    RepositorioEnvioCotizacion,
    RepositorioConfirmacionCotizacion,
    RepositorioHistorialPedido,
    RepositorioPedido,
    RepositorioProveedor,
    RepositorioSolicitudCotizacion,
)
from apps.supply.infrastructure.servicios_infraestructura import (
    GeneradorPdfPedido,
    GeneradorToken,
    RelojSistema,
    UnitOfWorkDjango,
)
from apps.supply.presentation.permissions import (
    EsAgenteExterno,
    SupplyAdministrador,
    SupplyAutenticado,
    SupplyRecepcionOperativa,
)
from apps.supply.presentation.serializers import (
    ActualizarLineaSerializer,
    ActualizarPedidoSerializer,
    CancelarPedidoSerializer,
    CrearAgenteCompraSerializer,
    CrearLineaSerializer,
    CrearPedidoSerializer,
    CrearProveedorSerializer,
    CrearSolicitudSerializer,
    DecidirItemSerializer,
    EnviarSolicitudSerializer,
    FiltroPedidosSerializer,
    FiltroSolicitudesSerializer,
    PasarAGestionSerializer,
    RegistrarConsultaReferenciaSerializer,
    RegistrarItemCotizacionSerializer,
    RegistrarCotizacionManualSerializer,
    RespuestaManualSerializer,
    ResponderFormularioSerializer,
    FotoRespuestaCotizacionSerializer,
    RevisionLineaSerializer,
    EstadoPlanificacionLineaSerializer,
    ConteoRecepcionSerializer,
    IncidenciaRecepcionSerializer,
    ActualizarIncidenciaRecepcionSerializer,
    RectificarIncidenciaRecepcionSerializer,
    MotivoRecepcionSerializer,
)

logger = logging.getLogger(__name__)


MAX_TAMANO_EXCEL_BYTES = 20 * 1024 * 1024


def _validar_archivo_excel(archivo):
    """Devuelve un mensaje de error cuando el Excel no es apto para importarse."""
    if not archivo or not archivo.name.lower().endswith(".xlsx"):
        return "Seleccione un archivo .xlsx válido."
    if archivo.size > MAX_TAMANO_EXCEL_BYTES:
        return "El archivo Excel supera el tamaño máximo permitido de 20 MB."
    return None


# ─── Utilidades de la capa ────────────────────────────────────────────────────

def _json(dto) -> dict:
    """
    Convierte un DTO a un dict apto para JSON.

    `asdict` recorre los dataclasses anidados, así que un `PedidoDetalleDTO` con
    `LineaDTO`s dentro se aplana en una sola llamada.

    `Decimal` y `date` no son serializables por `json`. DRF los resuelve solo cuando
    valida con un `ModelSerializer`, pero acá no hay modelo: hay DTOs. Por eso se
    convierten a texto explícitamente. Es lo correcto para este dominio: los precios
    van en RMB con cuatro decimales y las cantidades con tres, y mandarlos como
    string evita que el `float` del navegador redondee 12.3456 a 12.35.
    """
    return _convertir(asdict(dto))


def _convertir(valor):
    """Convierte recursivamente `Decimal` y fechas a texto. El resto pasa igual."""
    if isinstance(valor, Decimal):
        return str(valor)
    if isinstance(valor, (datetime, date)):
        return valor.isoformat()
    if isinstance(valor, dict):
        return {k: _convertir(v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [_convertir(v) for v in valor]
    return valor


def _usuario_actual(request) -> int:
    """
    Devuelve el id del usuario autenticado.

    Si no hay id, lanza el error del dominio en vez de continuar con `None`. Todas las
    vistas que llaman a esto exigen `SupplyAutenticado`, así que un id ausente
    significaría un token válido sin id, y guardar un cambio con `usuario_id = None`
    rompería una columna NOT NULL con un error que no dice nada.
    """
    payload = getattr(request, "usuario_payload", None) or {}
    id_usuario = payload.get("id_usuario")
    if id_usuario is None:
        raise CampoObligatorioError("usuario")
    return id_usuario


def _entero(opcion, valor):
    """
    Convierte un parámetro de query a entero.

    Los `query_params` de DRF siempre son texto, y sin esto un filtro por
    `id_pedido=7` llegaría al repositorio como la cadena `"7"`. PostgreSQL la
    aceptaría por comparación laxa en algunos casos y no en otros, que es la peor
    forma de fallar.
    """
    if valor in (None, ""):
        return None
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


# ─── Fábrica de servicios (Composición Root) ──────────────────────────────────
#
# Aquí se ensamblan las dependencias. Es el ÚNICO lugar del módulo donde se conocen
# las implementaciones concretas: los servicios solo reciben contratos, y por eso
# ninguno de ellos importa Django.

def _crear_pedido_service() -> PedidoService:
    return PedidoService(
        repo_pedido=RepositorioPedido(),
        repo_proveedor=RepositorioProveedor(),
        repo_agente=RepositorioAgenteCompra(),
        repo_consulta_referencia=RepositorioConsultaPrecioReferencia(),
        repo_cotizacion=RepositorioSolicitudCotizacion(),
        repo_documentos=RepositorioDocumentoPedido(),
        repo_historial=RepositorioHistorialPedido(),
        generador_pdf=GeneradorPdfPedido(),
        reloj=RelojSistema(),
        uow=UnitOfWorkDjango(),
    )


def _crear_cotizacion_service() -> CotizacionService:
    return CotizacionService(
        repo_pedido=RepositorioPedido(),
        repo_cotizacion=RepositorioSolicitudCotizacion(),
        repo_envio=RepositorioEnvioCotizacion(),
        repo_historial=RepositorioHistorialPedido(),
        generador_token=GeneradorToken(),
        reloj=RelojSistema(),
        uow=UnitOfWorkDjango(),
        repo_confirmacion=RepositorioConfirmacionCotizacion(),
        generador_pdf_confirmacion=GeneradorPdfConfirmacion(),
        repo_agente=RepositorioAgenteCompra(),
        url_base_formulario=(
            getattr(settings, "FRONTEND_URL", "http://localhost:4200").rstrip("/")
            + "/cotizacion/formulario"
        ),
    )


def _crear_registro_cotizacion_manual_service() -> RegistroCotizacionManualService:
    return RegistroCotizacionManualService(
        pedido_service=_crear_pedido_service(),
        cotizacion_service=_crear_cotizacion_service(),
        uow=UnitOfWorkDjango(),
    )


def _crear_recepcion_service() -> RecepcionService:
    return RecepcionService(
        RepositorioRecepcion(), RelojSistema(), UnitOfWorkDjango(),
        RegistradorAuditoriaDual(),
    )


def _crear_importacion_excel_service() -> ImportacionExcelService:
    return ImportacionExcelService(ImportacionExcelGateway(RelojSistema()))


# ─── Agentes de compra ────────────────────────────────────────────────────────

class AgenteCompraListView(APIView):
    """Agentes de compra registrados, para el selector del formulario de pedido."""

    permission_classes = [SupplyAutenticado]

    def get(self, request):
        agentes = _crear_pedido_service().listar_agentes()
        return Response({"agentes": [_json(a) for a in agentes]})


class AgenteCompraCreateView(APIView):
    """Alta de agente de compra."""

    permission_classes = [SupplyAdministrador]

    def post(self, request):
        datos = CrearAgenteCompraSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        id_agente = _crear_pedido_service().registrar_agente(**datos.validated_data)
        return Response({"id_agente": id_agente}, status=status.HTTP_201_CREATED)


# ─── Proveedores ──────────────────────────────────────────────────────────────

class ProveedorListCreateView(APIView):
    """
    Lista y crea proveedores.

    El alta es exclusivamente manual, así que este endpoint no tiene forma de crear
    varios de golpe ni de inferirlos de un archivo.
    """

    permission_classes = [SupplyAutenticado]

    def get(self, request):
        proveedores = _crear_pedido_service().listar_proveedores(
            agente_compra_id=_entero(None, request.query_params.get("agente_compra_id"))
        )
        return Response({"proveedores": [_json(p) for p in proveedores]})

    def post(self, request):
        datos = CrearProveedorSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        id_proveedor = _crear_pedido_service().registrar_proveedor(
            CrearProveedorDTO(**datos.validated_data)
        )
        return Response({"id_proveedor": id_proveedor}, status=status.HTTP_201_CREATED)


# ─── Pedidos ──────────────────────────────────────────────────────────────────

class PedidoListCreateView(APIView):
    """Lista pedidos y crea uno nuevo."""

    permission_classes = [SupplyAutenticado]

    def get(self, request):
        datos = FiltroPedidosSerializer(data=request.query_params)
        datos.is_valid(raise_exception=True)
        pedidos = _crear_pedido_service().listar_pedidos(
            estado=datos.validated_data.get("estado"),
            agente_compra_id=datos.validated_data.get("agente_compra_id"),
        )
        return Response({"pedidos": [_json(p) for p in pedidos]})

    def post(self, request):
        datos = CrearPedidoSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        pedido = _crear_pedido_service().crear_pedido(CrearPedidoDTO(**datos.validated_data))
        return Response(_json(pedido), status=status.HTTP_201_CREATED)


class PedidoDetailView(APIView):
    """
    Detalle del pedido con líneas y estado de la ventana de 48 horas.

    `lineas_en_revision` viene aparte de `hay_lineas_en_revision` porque un booleano
    obliga al frontend a recargar el pedido para saber QUÉ revisar. La dueña necesita
    ver los motivos, no un cartel que diga que hay algo.
    """

    permission_classes = [SupplyAutenticado]

    def get(self, request, id_pedido):
        service = _crear_pedido_service()
        detalle = service.obtener_detalle(id_pedido)
        return Response(
            {
                "pedido": _json(detalle.pedido),
                "lineas": [_json(l) for l in detalle.lineas],
                "armado_original": [_json(l) for l in detalle.armado_original],
                "agregadas_post_gestion": [_json(l) for l in detalle.agregadas_post_gestion],
                "detalles_excel": [_json(l) for l in detalle.detalles_excel],
                "detalles_embarcados": [_json(l) for l in detalle.detalles_embarcados],
                "detalles_en_bodega": [_json(l) for l in detalle.detalles_en_bodega],
                "detalles_no_entregados": [_json(l) for l in detalle.detalles_no_entregados],
                "hay_lineas_en_revision": detalle.hay_lineas_en_revision,
                "total_rondas_pendientes": detalle.total_rondas_pendientes,
                "lineas_en_revision": [_json(l) for l in service.listar_lineas_para_revision(id_pedido)],
            }
        )


class PedidoUpdateView(APIView):
    """Edita los datos del pedido. Solo en `en_preparacion`."""

    permission_classes = [SupplyAutenticado]

    def patch(self, request, id_pedido):
        datos = ActualizarPedidoSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        pedido = _crear_pedido_service().actualizar_pedido(
            id_pedido, ActualizarPedidoDTO(**datos.validated_data)
        )
        return Response(_json(pedido))


class PedidoCancelarView(APIView):
    """Cancela el pedido. Estado final."""

    permission_classes = [SupplyAutenticado]

    def post(self, request, id_pedido):
        datos = CancelarPedidoSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        pedido = _crear_pedido_service().cancelar_pedido(
            id_pedido=id_pedido,
            usuario_id=_usuario_actual(request),
            motivo=datos.validated_data.get("motivo"),
        )
        return Response(_json(pedido))


class PedidoHistorialView(APIView):
    """Historial de cambios del pedido, del más reciente al más antiguo."""

    permission_classes = [SupplyAutenticado]

    def get(self, request, id_pedido):
        return Response({"historial": _convertir(_crear_pedido_service().listar_historial(id_pedido))})


class PedidoDocumentosView(APIView):
    """Versiones del documento formal generado para el pedido."""

    permission_classes = [SupplyAutenticado]

    def get(self, request, id_pedido):
        documentos = _crear_pedido_service().listar_documentos(id_pedido)
        return Response({"documentos": _convertir(documentos)})


def _detalle_exportable(id_pedido):
    detalle = _crear_pedido_service().obtener_detalle(id_pedido)
    if detalle.pedido.estado != "en_preparacion":
        raise OperacionNoPermitidaError(
            "La lista de planificación solo se exporta mientras el pedido está en preparación."
        )
    return detalle


class PedidoPlanificacionPdfView(APIView):
    permission_classes = [SupplyAutenticado]

    def get(self, request, id_pedido):
        detalle = _detalle_exportable(id_pedido)
        respuesta = HttpResponse(
            generar_pdf_planificacion(detalle), content_type="application/pdf"
        )
        respuesta["Content-Disposition"] = (
            f'attachment; filename="planificacion_{detalle.pedido.numero_pedido}.pdf"'
        )
        return respuesta


class PedidoPlanificacionExcelView(APIView):
    permission_classes = [SupplyAutenticado]

    def get(self, request, id_pedido):
        detalle = _detalle_exportable(id_pedido)
        respuesta = HttpResponse(
            generar_excel_planificacion(detalle),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        respuesta["Content-Disposition"] = (
            f'attachment; filename="planificacion_{detalle.pedido.numero_pedido}.xlsx"'
        )
        return respuesta


class PedidoResumenVigentePdfView(APIView):
    permission_classes = [SupplyAutenticado]

    def get(self, request, id_pedido):
        detalle = _crear_pedido_service().obtener_detalle(id_pedido)
        respuesta = HttpResponse(
            generar_pdf_resumen_vigente(detalle), content_type="application/pdf"
        )
        respuesta["Content-Disposition"] = (
            f'attachment; filename="resumen_vigente_{detalle.pedido.numero_pedido}.pdf"'
        )
        return respuesta


# ─── Líneas ──────────────────────────────────────────────────────────────────

class LineaListCreateView(APIView):
    """
    Agrega una línea al pedido.

    Acepta en `en_preparacion` y en `en_gestion_con_agente`. En el segundo caso la
    línea nace marcada como agregada post gestión, que es lo que permite mostrarla
    separada del armado original y comunicarle al agente "esto es lo nuevo".
    """

    permission_classes = [SupplyAutenticado]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def post(self, request, id_pedido):
        datos = CrearLineaSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        linea = _crear_pedido_service().agregar_linea(
            id_pedido, CrearLineaDTO(**datos.validated_data)
        )
        return Response(_json(linea), status=status.HTTP_201_CREATED)


class LineaDetailView(APIView):
    """Actualiza o elimina una línea. Solo en `en_preparacion`."""

    permission_classes = [SupplyAutenticado]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def patch(self, request, id_linea):
        datos = ActualizarLineaSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        linea = _crear_pedido_service().actualizar_linea(
            id_linea, ActualizarLineaDTO(**datos.validated_data)
        )
        return Response(_json(linea))

    def delete(self, request, id_linea):
        _crear_pedido_service().eliminar_linea(id_linea)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PedidoRevisionLineaView(APIView):
    """Marca o desmarca una línea para revisión."""

    permission_classes = [SupplyAutenticado]

    def patch(self, request, id_linea):
        datos = RevisionLineaSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        linea = _crear_pedido_service().marcar_requiere_revision(
            id_linea=id_linea,
            requiere=datos.validated_data["requiere_revision"],
            motivo=datos.validated_data.get("motivo_revision"),
        )
        return Response(
            {
                "id_linea": linea.id_linea,
                "requiere_revision": linea.requiere_revision,
                "motivo_revision": linea.motivo_revision,
            }
        )


class PedidoEstadoPlanificacionLineaView(APIView):
    """Actualiza el estado visible de un producto durante la planificación."""

    permission_classes = [SupplyAutenticado]

    def patch(self, request, id_linea):
        datos = EstadoPlanificacionLineaSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        linea = _crear_pedido_service().cambiar_estado_planificacion(
            id_linea, datos.validated_data["estado_planificacion"]
        )
        return Response(
            {
                "id_linea": linea.id_linea,
                "estado_planificacion": linea.estado_planificacion,
            }
        )


# ─── Consulta informal de precio ──────────────────────────────────────────────

class LineaConsultaReferenciaView(APIView):
    """Registra un precio de referencia pedido al agente, sin compromiso."""

    permission_classes = [SupplyAutenticado]

    def post(self, request, id_linea):
        datos = RegistrarConsultaReferenciaSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        service = _crear_pedido_service()
        service.registrar_consulta_referencia(
            RegistrarConsultaReferenciaDTO(id_linea=id_linea, **datos.validated_data)
        )
        return Response(
            {
                "id_linea": id_linea,
                "precio_referencia_rmb": str(
                    service.obtener_ultimo_precio_referencia(id_linea)
                ),
            },
            status=status.HTTP_201_CREATED,
        )


# ─── Paso a gestión con el agente ─────────────────────────────────────────────

class PedidoPasarAGestionView(APIView):
    """
    Paso a gestión con el agente: registro manual masivo de precios reales.

    La respuesta dice explícitamente cuántos ítems se crearon y cuántas líneas
    quedaron como armado original. La dueña necesita ver esos números: son la
    confirmación de que el paso ocurrió, y sin ellos solo tendría un 201 que no dice
    nada.
    """

    permission_classes = [SupplyAutenticado]

    def post(self, request, id_pedido):
        datos = PasarAGestionSerializer(data=request.data)
        datos.is_valid(raise_exception=True)

        precios = [RegistrarPrecioNegociadoDTO(**p) for p in datos.validated_data["precios"]]
        resultado = _crear_pedido_service().pasar_a_gestion_con_agente(
            id_pedido=id_pedido,
            precios=precios,
            usuario_id=_usuario_actual(request),
        )
        return Response(
            {
                "pedido": _json(resultado.pedido),
                "lineas_armado_original": resultado.lineas_armado_original,
                "items_registro_directo": resultado.items_registro_directo,
                "url_documento": resultado.url_pdf,
            }
        )


# ─── Solicitudes de cotización ───────────────────────────────────────────────

class SolicitudListCreateView(APIView):
    """Lista y abre solicitudes de cotización."""

    permission_classes = [SupplyAutenticado]

    def get(self, request):
        datos = FiltroSolicitudesSerializer(data=request.query_params)
        datos.is_valid(raise_exception=True)
        solicitudes = _crear_cotizacion_service().listar_solicitudes(
            id_pedido=_entero(None, request.query_params.get("id_pedido")),
            estado=datos.validated_data.get("estado"),
        )
        return Response({"solicitudes": [_json(s) for s in solicitudes]})

    def post(self, request):
        datos = CrearSolicitudSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        solicitud = _crear_cotizacion_service().crear_solicitud(
            CrearSolicitudCotizacionDTO(**datos.validated_data)
        )
        return Response(
            {
                "id_solicitud": solicitud.id_solicitud,
                "id_pedido": solicitud.id_pedido,
                "estado": solicitud.estado,
            },
            status=status.HTTP_201_CREATED,
        )


class SolicitudDetailView(APIView):
    """Detalle de una solicitud con sus ítems, todas sus rondas y su última ronda."""

    permission_classes = [SupplyAutenticado]

    def get(self, request, id_solicitud):
        return Response(_json(_crear_cotizacion_service().obtener_solicitud(id_solicitud)))

    def delete(self, request, id_solicitud):
        _crear_cotizacion_service().eliminar_solicitud_vacia(id_solicitud)
        return Response(status=status.HTTP_204_NO_CONTENT)


class SolicitudEnviarView(APIView):
    """Genera el enlace público seguro que se representa como QR en la interfaz."""

    permission_classes = [SupplyAutenticado]

    def post(self, request, id_solicitud):
        datos = EnviarSolicitudSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        resultado = _crear_cotizacion_service().enviar_solicitud(
            EnviarSolicitudDTO(id_solicitud=id_solicitud, **datos.validated_data)
        )
        return Response(_json(resultado), status=status.HTTP_201_CREATED)


class SolicitudAccesoPdfView(APIView):
    """Descarga una hoja PDF con el QR y el enlace del formulario público."""

    permission_classes = [SupplyAutenticado]

    def get(self, request, token):
        formulario = _crear_cotizacion_service().abrir_formulario_agente(token)
        url = (
            getattr(settings, "FRONTEND_URL", "http://localhost:4200").rstrip("/")
            + "/cotizacion/formulario/"
            + token
        )
        contenido = generar_pdf_acceso_cotizacion(
            url,
            formulario.numero_pedido or "",
            formulario.fecha_expiracion,
        )
        respuesta = HttpResponse(contenido, content_type="application/pdf")
        respuesta["Content-Disposition"] = (
            'attachment; filename="cotizacion_%s_qr.pdf"'
            % (formulario.numero_pedido or formulario.id_solicitud)
        )
        return respuesta


class SolicitudCerrarView(APIView):
    """Cierra la solicitud y genera la lista de aprobados cuando corresponde."""

    permission_classes = [SupplyAutenticado]

    def post(self, request, id_solicitud):
        resultado = _crear_cotizacion_service().cerrar_solicitud(
            id_solicitud, _usuario_actual(request)
        )
        return Response(_json(resultado))


class ConfirmacionMarcarEnviadaView(APIView):
    permission_classes = [SupplyAutenticado]

    def post(self, request, id_confirmacion):
        confirmacion = _crear_cotizacion_service().marcar_confirmacion_enviada(id_confirmacion)
        return Response(_json(confirmacion))


class ConfirmacionNuevaVersionView(APIView):
    permission_classes = [SupplyAutenticado]

    def post(self, request, id_confirmacion):
        nota = str(request.data.get("nota_version", "")).strip()
        confirmacion = _crear_cotizacion_service().crear_nueva_version_confirmacion(
            id_confirmacion, nota, _usuario_actual(request)
        )
        return Response(_json(confirmacion), status=status.HTTP_201_CREATED)


class ConfirmacionPublicaView(APIView):
    permission_classes = [EsAgenteExterno]
    authentication_classes = []

    def get(self, request, token):
        contenido = _json(_crear_cotizacion_service().abrir_confirmacion_publica(token))
        contenido["archivo_url"] = request.build_absolute_uri(
            f"/api/supply/publico/confirmacion/{token}/pdf/"
        )
        return Response(contenido)


class ConfirmacionPublicaPdfView(APIView):
    permission_classes = [EsAgenteExterno]
    authentication_classes = []

    def get(self, request, token):
        confirmacion = _crear_cotizacion_service().abrir_confirmacion_publica(token)
        prefijo = settings.MEDIA_URL.rstrip("/") + "/"
        relativa = confirmacion.archivo_url.split(prefijo, 1)[-1]
        ruta = (Path(settings.MEDIA_ROOT) / relativa).resolve()
        raiz = Path(settings.MEDIA_ROOT).resolve()
        if raiz not in ruta.parents or not ruta.is_file():
            raise Http404
        return FileResponse(
            ruta.open("rb"), content_type="application/pdf",
            as_attachment=True,
            filename=f"confirmacion_{confirmacion.numero}_v{confirmacion.version}.pdf",
        )


class SolicitudItemCreateView(APIView):
    """
    Agrega un ítem a cotizar sobre una línea existente de esta solicitud.

    La línea tiene que ser del mismo pedido que la solicitud. Si no, el servicio lo
    rechaza: mezclaría precios entre pedidos distintos.
    """

    permission_classes = [SupplyAutenticado]

    def post(self, request, id_solicitud):
        datos = RegistrarItemCotizacionSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        campos = dict(datos.validated_data)
        campos["id_solicitud"] = id_solicitud
        item = _crear_cotizacion_service().registrar_item(
            RegistrarItemCotizacionDTO(**campos)
        )
        return Response(_json(item), status=status.HTTP_201_CREATED)


# ─── Decisiones sobre ítems ───────────────────────────────────────────────────

class ItemDecisionView(APIView):
    """Aprueba o rechaza un ítem. Siempre de a uno."""

    permission_classes = [SupplyAutenticado]

    def post(self, request, id_item):
        datos = DecidirItemSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        item = _crear_cotizacion_service().decidir_item(
            DecidirItemDTO(id_item=id_item, **datos.validated_data),
            usuario_id=_usuario_actual(request),
        )
        return Response(_json(item))

    def put(self, request, id_item):
        datos = DecidirItemSerializer(data={**request.data, "aprobar": True})
        datos.is_valid(raise_exception=True)
        item = _crear_cotizacion_service().actualizar_aprobacion(
            DecidirItemDTO(id_item=id_item, **datos.validated_data),
            usuario_id=_usuario_actual(request),
        )
        return Response(_json(item))


class ItemCompraSeparadaView(APIView):
    """Aplica una respuesta de aumento como compra separada cuando cambió el precio."""

    permission_classes = [SupplyAutenticado]

    def post(self, request, id_item):
        item = _crear_cotizacion_service().convertir_a_compra_separada(
            id_item, usuario_id=_usuario_actual(request)
        )
        return Response(_json(item), status=status.HTTP_201_CREATED)


class ItemCotizacionDeleteView(APIView):
    """Quita un producto únicamente mientras su cotización sigue en borrador."""

    permission_classes = [SupplyAutenticado]

    def delete(self, request, id_item):
        _crear_cotizacion_service().eliminar_item_borrador(id_item)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ItemRecotizarView(APIView):
    """
    Prepara un ítem ya decidido para volver a cotizarlo.

    Crea un ítem NUEVO del mismo tipo sobre la misma línea en vez de editar el viejo,
    para que el historial muestre la secuencia completa de precios y no un único
    registro con el último valor.
    """

    permission_classes = [SupplyAutenticado]

    def post(self, request, id_item):
        item = _crear_cotizacion_service().re_registrar_item_para_recotizar(id_item)
        return Response(_json(item), status=status.HTTP_201_CREATED)


class PedidoItemsPendientesView(APIView):
    """Ítems de cotización sin decidir: la cola de trabajo de la dueña."""

    permission_classes = [SupplyAutenticado]

    def get(self, request, id_pedido):
        items = _crear_cotizacion_service().listar_items_pendientes(id_pedido)
        return Response(
            {
                "total_pendientes": len(items),
                "items": [_json(i) for i in items],
            }
        )


# ─── Respuesta manual ─────────────────────────────────────────────────────────

class RespuestaManualView(APIView):
    """
    Registra la respuesta que la dueña transcribe de lo que le dijo el agente.

    Es el camino para cuando el agente contesta por WeChat o por llamada. La vía queda
    guardada como `manual` para poder distinguir de dónde salió cada precio.
    """

    permission_classes = [SupplyAutenticado]

    def post(self, request):
        datos = RespuestaManualSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        respuestas = [RegistrarRespuestaItemDTO(**r) for r in datos.validated_data["respuestas"]]
        resultado = _crear_cotizacion_service().registrar_respuesta_manual(respuestas)
        return Response(_convertir(resultado), status=status.HTTP_201_CREATED)


class RegistrarCotizacionManualView(APIView):
    """Registra y aprueba una cotización ya acordada, sin crear ningún envío."""

    permission_classes = [SupplyAutenticado]

    def post(self, request, id_pedido):
        datos = RegistrarCotizacionManualSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        resultado = _crear_registro_cotizacion_manual_service().registrar(
            RegistrarCotizacionManualDTO(
                id_pedido=id_pedido, **datos.validated_data
            ),
            usuario_id=_usuario_actual(request),
        )
        return Response(_json(resultado), status=status.HTTP_201_CREATED)


# ─── Formulario público del agente ────────────────────────────────────────────

class FormularioAgenteView(APIView):
    """
    Abre el formulario de cotización con el token. Endpoint PÚBLICO.

    `EsAgenteExterno` desactiva el `IsAuthenticated` de lasettings globales. El token
    es lo único que autoriza: el agente no tiene usuario y no va a tener uno.
    """

    permission_classes = [EsAgenteExterno]
    authentication_classes = []

    def get(self, request, token):
        formulario = _crear_cotizacion_service().abrir_formulario_agente(token)
        return Response(_json(formulario))


class FormularioAgenteResponderView(APIView):
    """
    Recibe la respuesta del agente. Endpoint PÚBLICO.

    Sin sesión y sin token en el cuerpo: el token va en la URL. Al terminar, el token
    queda consumido y el enlace deja de servir.
    """

    permission_classes = [EsAgenteExterno]
    authentication_classes = []
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def post(self, request, token):
        respuestas_entrada = request.data.get("respuestas")
        if isinstance(respuestas_entrada, str):
            try:
                respuestas_entrada = json.loads(respuestas_entrada)
            except json.JSONDecodeError as exc:
                raise ParseError("El contenido de las respuestas no es un JSON válido.") from exc
        datos = ResponderFormularioSerializer(
            data={"respuestas": respuestas_entrada}
        )
        datos.is_valid(raise_exception=True)
        respuestas = []
        for respuesta in datos.validated_data["respuestas"]:
            archivo = request.FILES.get("foto_%s" % respuesta["id_item"])
            if archivo:
                foto = FotoRespuestaCotizacionSerializer(data={"foto": archivo})
                foto.is_valid(raise_exception=True)
                respuesta["foto_producto"] = foto.validated_data["foto"]
            respuestas.append(RegistrarRespuestaItemDTO(**respuesta))
        resultado = _crear_cotizacion_service().registrar_respuesta_agente(
            ResponderFormularioDTO(token=token, respuestas=respuestas)
        )
        return Response(_convertir(resultado))


# ─── Importación del Excel de cierre ──────────────────────────────────────────

class ImportacionExcelAnalizarView(APIView):
    permission_classes = [SupplyAutenticado]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, id_pedido):
        archivo = request.FILES.get("archivo")
        error_archivo = _validar_archivo_excel(archivo)
        if error_archivo:
            return Response({"detail": error_archivo}, status=400)
        try:
            resultado = _crear_importacion_excel_service().analizar(archivo)
        except Exception:
            logger.exception("No se pudo analizar el Excel del pedido %s", id_pedido)
            return Response(
                {"detail": "No se pudo leer el Excel. Verifique el formato del archivo."},
                status=400,
            )
        resultado["pedido_id"] = id_pedido
        return Response(resultado)


class ImportacionExcelPrepararView(APIView):
    permission_classes = [SupplyAutenticado]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, id_pedido):
        archivo = request.FILES.get("archivo")
        error_archivo = _validar_archivo_excel(archivo)
        if error_archivo:
            return Response({"detail": error_archivo}, status=400)
        try:
            decisiones = json.loads(request.data.get("decisiones", "{}"))
            encabezado = json.loads(request.data.get("encabezado", "{}"))
            permitido = {k: encabezado.get(k) for k in (
                "codigo_contenedor", "numero_sello", "tipo_contenedor", "buque",
                "puerto_origen", "puerto_destino", "numero_invoice",
                "fecha_partida", "fecha_estimada_llegada") if encabezado.get(k) not in (None, "")}
            return Response(
                _crear_importacion_excel_service().preparar(
                    id_pedido, archivo, decisiones, permitido
                ),
                status=201,
            )
        except (ValueError, json.JSONDecodeError) as exc:
            return Response({"detail": str(exc)}, status=400)


class ImportacionExcelSesionView(APIView):
    permission_classes = [SupplyAutenticado]

    def get(self, request, sesion_id):
        return Response(_crear_importacion_excel_service().obtener(sesion_id))

    def patch(self, request, sesion_id):
        try:
            return Response(
                _crear_importacion_excel_service().conciliar(
                    sesion_id, request.data.get("decisiones", [])
                )
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=400)


class ImportacionExcelConfirmarView(APIView):
    permission_classes = [SupplyAutenticado]

    def post(self, request, sesion_id):
        try:
            return Response(_crear_importacion_excel_service().confirmar(sesion_id))
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=409)


# ─── Recepción e incidencias ──────────────────────────────────────────────────

class RecepcionPorPedidoView(APIView):
    permission_classes = [SupplyRecepcionOperativa]
    def get(self, request, id_pedido):
        return Response(_convertir(_crear_recepcion_service().obtener_por_pedido(id_pedido)))


class RecepcionDetalleView(APIView):
    permission_classes = [SupplyRecepcionOperativa]
    def get(self, request, id_recepcion):
        return Response(_convertir(_crear_recepcion_service().obtener(id_recepcion)))


class RecepcionConteoView(APIView):
    permission_classes = [SupplyRecepcionOperativa]
    def patch(self, request, id_recepcion):
        serializer=ConteoRecepcionSerializer(data=request.data); serializer.is_valid(raise_exception=True)
        d=serializer.validated_data
        resultado=_crear_recepcion_service().registrar_conteo(id_recepcion,d["cajas_contadas"],_usuario_actual(request),d.get("motivo"))
        return Response(_convertir(resultado))


class RecepcionIncidenciaCrearView(APIView):
    permission_classes = [SupplyRecepcionOperativa]
    parser_classes = [MultiPartParser, FormParser]
    def post(self, request, id_recepcion):
        serializer=IncidenciaRecepcionSerializer(data=request.data); serializer.is_valid(raise_exception=True)
        datos=dict(serializer.validated_data)
        if "linea_pedido_id" in datos: datos["id_linea_id"]=datos.pop("linea_pedido_id")
        return Response(_convertir(_crear_recepcion_service().crear_incidencia(id_recepcion,datos,_usuario_actual(request))),status=201)


class RecepcionIncidenciaActualizarView(APIView):
    permission_classes = [SupplyRecepcionOperativa]
    parser_classes = [MultiPartParser, FormParser]
    def patch(self, request, id_recepcion, id_incidencia):
        serializer=ActualizarIncidenciaRecepcionSerializer(data=request.data,partial=True); serializer.is_valid(raise_exception=True)
        datos=dict(serializer.validated_data); motivo=datos.pop("motivo",None)
        if "linea_pedido_id" in datos: datos["id_linea_id"]=datos.pop("linea_pedido_id")
        return Response(_convertir(_crear_recepcion_service().actualizar_incidencia(id_recepcion,id_incidencia,datos,_usuario_actual(request),motivo)))


class RecepcionIncidenciaAnularView(APIView):
    permission_classes = [SupplyRecepcionOperativa]
    def post(self, request, id_recepcion, id_incidencia):
        serializer=MotivoRecepcionSerializer(data=request.data); serializer.is_valid(raise_exception=True)
        return Response(_convertir(_crear_recepcion_service().anular_incidencia(id_recepcion,id_incidencia,serializer.validated_data["motivo"],_usuario_actual(request))))


class RecepcionIncidenciaRectificarView(APIView):
    permission_classes = [SupplyAdministrador]
    def patch(self, request, id_recepcion, id_incidencia):
        serializer = RectificarIncidenciaRecepcionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        datos = dict(serializer.validated_data)
        motivo = datos.pop("motivo")
        return Response(_convertir(_crear_recepcion_service().rectificar_incidencia_finalizada(
            id_recepcion, id_incidencia, datos, _usuario_actual(request), motivo
        )))


class RecepcionFinalizarView(APIView):
    permission_classes = [SupplyAdministrador]
    def post(self, request, id_recepcion):
        return Response(_convertir(_crear_recepcion_service().finalizar(id_recepcion,_usuario_actual(request))))


class RecepcionReabrirView(APIView):
    permission_classes = [SupplyAdministrador]
    def post(self, request, id_recepcion):
        serializer=MotivoRecepcionSerializer(data=request.data); serializer.is_valid(raise_exception=True)
        return Response(_convertir(_crear_recepcion_service().reabrir(id_recepcion,serializer.validated_data["motivo"],_usuario_actual(request))))
