from rest_framework import status
from rest_framework.response import Response
from django.http import HttpResponse
from rest_framework.views import APIView

from apps.sales.application.dtos import (
    GuardarPedidoDTO,
    LineaPedidoDTO,
    RegistrarPreparacionDTO,
    ReportarFaltanteDTO,
    ResolverFaltanteDTO,
)
from apps.sales.application.services import PedidosService
from apps.sales.infrastructure.repositories import (
    IntegracionesPedidosDjango,
    RelojDjango,
    RepositorioPedidos,
    UnitOfWorkPedidosDjango,
)
from apps.sales.presentation.permissions import PedidosAutenticado, VentasAdministrador, VentasConsulta
from apps.sales.presentation.serializers import (
    AnularPagoSerializer,
    ConfirmarVentaSerializer,
    ConteoSerializer,
    ConsultaCodigoSerializer,
    EscaneoSerializer,
    FaltanteSerializer,
    FiltroPedidosSerializer,
    GuardarPedidoSerializer,
    MotivoSerializer,
    PreparadoresSerializer,
    ProductoPreparacionSerializer,
    ResolverFaltanteSerializer,
    ReversionSerializer,
    EnviarDocumentoSerializer,
    FiltroVentasSerializer,
    RegistrarPagoSerializer,
    CrearPlanPagoSerializer,
)
from apps.catalog.infrastructure.repositories import RepositorioCatalogo
from apps.inventory.application.services import InventarioService
from apps.inventory.infrastructure.repositories import RepositorioInventario
from apps.inventory.infrastructure.stock_notifier import NotificadorStockInventario
from apps.notifications.infrastructure.order_notifier import NotificadorPedidoPreparado
from apps.sales.application.sales_dtos import AplicacionPagoDTO, ConfirmarVentaDTO, CrearPlanPagoDTO, LineaVentaDTO, MedioPagoDTO, PlanPagoConfirmacionDTO, RegistrarPagoDTO
from apps.sales.application.sales_services import VentasService
from apps.sales.infrastructure.sales_documents import DocumentosVentasAdapter
from apps.security.infrastructure.audit_logger import RegistradorAuditoriaDual
from apps.sales.infrastructure.sales_repository import RepositorioVentas, UnitOfWorkVentasDjango


def _servicio():
    return PedidosService(
        RepositorioPedidos(), IntegracionesPedidosDjango(),
        UnitOfWorkPedidosDjango(), RelojDjango(), NotificadorPedidoPreparado(),
    )


def _usuario(request):
    return (getattr(request, "usuario_payload", None) or {}).get("id_usuario")


def _ventas_servicio():
    return VentasService(
        RepositorioVentas(), IntegracionesPedidosDjango(),
        InventarioService(RepositorioInventario(NotificadorStockInventario()), RepositorioCatalogo()),
        UnitOfWorkVentasDjango(), RelojDjango(), DocumentosVentasAdapter(),
        RegistradorAuditoriaDual(),
    )


def _medios(datos):
    return [MedioPagoDTO(**m) for m in datos]


def _venta_dto(datos):
    plan = datos.get("plan_pago")
    return ConfirmarVentaDTO(
        cliente_id=datos.get("cliente_id") or 0, pedido_id=datos.get("pedido_id"),
        condicion_pago=datos["condicion_pago"], identidad_verificada=datos["identidad_verificada"],
        numero_nota_fisica=datos.get("numero_nota_fisica"),
        lineas=[LineaVentaDTO(**l) for l in datos.get("lineas", [])], medios=_medios(datos.get("medios", [])),
        clave_idempotencia=datos["clave_idempotencia"],
        plan_pago=PlanPagoConfirmacionDTO(**plan) if plan else None,
    )


def _pago_dto(datos):
    return RegistrarPagoDTO(
        cliente_id=datos["cliente_id"], tipo=datos["tipo"],
        medios=_medios(datos["medios"]), aplicaciones=[AplicacionPagoDTO(**a) for a in datos.get("aplicaciones", [])],
        fecha_pago=datos.get("fecha_pago"), observacion=datos.get("observacion", ""),
        clave_idempotencia=datos["clave_idempotencia"],
    )


def _guardar_dto(datos):
    return GuardarPedidoDTO(
        cliente_id=datos.get("cliente_id"), fecha_hora_entrega=datos.get("fecha_hora_entrega"),
        observaciones=datos.get("observaciones", ""),
        lineas=[LineaPedidoDTO(**linea) for linea in datos.get("lineas", [])],
        preparador_ids=datos.get("preparador_ids", []),
        clave_idempotencia=datos["clave_idempotencia"],
    )


class PedidosView(APIView):
    permission_classes = [PedidosAutenticado]

    def get(self, request):
        serializer = FiltroPedidosSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        return Response(_servicio().listar(serializer.validated_data))

    def post(self, request):
        serializer = GuardarPedidoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(_servicio().crear(_guardar_dto(serializer.validated_data), _usuario(request)), status=status.HTTP_201_CREATED)

    def get_permissions(self):
        clases = [VentasAdministrador] if self.request.method == "POST" else self.permission_classes
        return [clase() for clase in clases]


class PedidoCrearConfirmadoView(APIView):
    permission_classes = [VentasAdministrador]

    def post(self, request):
        serializer = GuardarPedidoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        pedido = _servicio().crear_confirmado(_guardar_dto(serializer.validated_data), _usuario(request))
        return Response(pedido, status=status.HTTP_201_CREATED)


class PedidoDetalleView(APIView):
    permission_classes = [PedidosAutenticado]

    def get(self, request, pedido_id):
        return Response(_servicio().detalle(pedido_id))

    def patch(self, request, pedido_id):
        serializer = GuardarPedidoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(_servicio().actualizar(pedido_id, _guardar_dto(serializer.validated_data), _usuario(request)))

    def get_permissions(self):
        clases = [VentasAdministrador] if self.request.method == "PATCH" else self.permission_classes
        return [clase() for clase in clases]


class PedidoConfirmarView(APIView):
    permission_classes = [VentasAdministrador]
    def post(self, request, pedido_id):
        return Response(_servicio().confirmar(pedido_id, _usuario(request)))


class PedidoCancelarView(APIView):
    permission_classes = [VentasAdministrador]
    def post(self, request, pedido_id):
        serializer = MotivoSerializer(data=request.data); serializer.is_valid(raise_exception=True)
        return Response(_servicio().cancelar(pedido_id, serializer.validated_data["motivo"], _usuario(request)))


class PedidoPreparadoresView(APIView):
    permission_classes = [VentasAdministrador]
    def put(self, request, pedido_id):
        serializer = PreparadoresSerializer(data=request.data); serializer.is_valid(raise_exception=True)
        return Response(_servicio().asignar(pedido_id, serializer.validated_data["usuario_ids"], _usuario(request)))


class BandejaPreparacionView(APIView):
    permission_classes = [PedidosAutenticado]
    def get(self, request):
        filtros = {"estado": "", "asignado_a": _usuario(request), "pagina": int(request.query_params.get("pagina", 1)), "tamano": 100}
        resultado = _servicio().listar(filtros)
        resultado["resultados"] = [p for p in resultado["resultados"] if p["estado"] in ["pendiente_preparacion", "en_preparacion"]]
        resultado["total"] = len(resultado["resultados"])
        return Response(resultado)


class PedidoEscanearView(APIView):
    permission_classes = [PedidosAutenticado]
    def post(self, request, pedido_id):
        serializer = EscaneoSerializer(data=request.data); serializer.is_valid(raise_exception=True); d = serializer.validated_data
        dto = RegistrarPreparacionDTO(pedido_id, _usuario(request), d["clave_idempotencia"], codigo=d["codigo"])
        return Response(_servicio().escanear(dto), status=status.HTTP_201_CREATED)


class PedidoContarView(APIView):
    permission_classes = [PedidosAutenticado]
    def post(self, request, pedido_id):
        serializer = ConteoSerializer(data=request.data); serializer.is_valid(raise_exception=True); d = serializer.validated_data
        dto = RegistrarPreparacionDTO(pedido_id, _usuario(request), d["clave_idempotencia"], producto_id=d["producto_id"], presentacion_id=d["presentacion_id"], cantidad=d["cantidad"])
        return Response(_servicio().contar(dto), status=status.HTTP_201_CREATED)


class PedidoTomarProductoView(APIView):
    permission_classes = [PedidosAutenticado]
    def post(self, request, pedido_id):
        serializer = ProductoPreparacionSerializer(data=request.data); serializer.is_valid(raise_exception=True)
        return Response(_servicio().tomar_producto(
            pedido_id, serializer.validated_data["producto_id"], _usuario(request),
        ))


class PedidoLiberarProductoView(APIView):
    permission_classes = [PedidosAutenticado]
    def post(self, request, pedido_id):
        serializer = ProductoPreparacionSerializer(data=request.data); serializer.is_valid(raise_exception=True)
        return Response(_servicio().liberar_producto(
            pedido_id, serializer.validated_data["producto_id"], _usuario(request),
        ))


class EventoRevertirView(APIView):
    permission_classes = [PedidosAutenticado]
    def post(self, request, pedido_id, evento_id):
        serializer = ReversionSerializer(data=request.data); serializer.is_valid(raise_exception=True); d = serializer.validated_data
        return Response(_servicio().revertir(pedido_id, evento_id, d["motivo"], d["clave_idempotencia"], _usuario(request)), status=status.HTTP_201_CREATED)


class PedidoFaltantesView(APIView):
    permission_classes = [PedidosAutenticado]
    def post(self, request, pedido_id):
        serializer = FaltanteSerializer(data=request.data); serializer.is_valid(raise_exception=True); d = serializer.validated_data
        dto = ReportarFaltanteDTO(pedido_id, d["producto_id"], d["cantidad_base_faltante"], d["descripcion"], _usuario(request))
        return Response(_servicio().reportar_faltante(dto), status=status.HTTP_201_CREATED)


class ResolverFaltanteView(APIView):
    permission_classes = [PedidosAutenticado]
    def post(self, request, incidencia_id):
        serializer = ResolverFaltanteSerializer(data=request.data); serializer.is_valid(raise_exception=True); d = serializer.validated_data
        dto = ResolverFaltanteDTO(incidencia_id, d.get("detalle_id"), d.get("nueva_cantidad_vigente"), d["resolucion"], _usuario(request))
        return Response(_servicio().resolver_faltante(dto))


class PedidoFinalizarView(APIView):
    permission_classes = [PedidosAutenticado]
    def post(self, request, pedido_id):
        return Response(_servicio().finalizar(pedido_id, _usuario(request)))


class OpcionesPedidosView(APIView):
    permission_classes = [VentasAdministrador]
    def get(self, request):
        return Response(_servicio().opciones())


class ConsultaProductoCodigoView(APIView):
    permission_classes = [PedidosAutenticado]

    def get(self, request):
        serializer = ConsultaCodigoSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        return Response(_servicio().consultar_producto(serializer.validated_data["codigo"]))


class VentasView(APIView):
    permission_classes = [VentasConsulta]

    def get(self, request):
        serializer = FiltroVentasSerializer(data=request.query_params); serializer.is_valid(raise_exception=True)
        return Response(_ventas_servicio().listar(serializer.validated_data))

    def post(self, request):
        serializer = ConfirmarVentaSerializer(data=request.data); serializer.is_valid(raise_exception=True)
        return Response(_ventas_servicio().confirmar_rapida(_venta_dto(serializer.validated_data), _usuario(request)), status=status.HTTP_201_CREATED)

    def get_permissions(self):
        clases = [VentasAdministrador] if self.request.method == "POST" else self.permission_classes
        return [clase() for clase in clases]


class VentaOpcionesView(APIView):
    permission_classes = [VentasAdministrador]
    def get(self, request):
        return Response(_ventas_servicio().opciones())


class VentaDetalleView(APIView):
    permission_classes = [VentasConsulta]
    def get(self, request, venta_id):
        return Response(_ventas_servicio().detalle(venta_id))


class ConvertirPedidoVentaView(APIView):
    permission_classes = [VentasAdministrador]
    def post(self, request, pedido_id):
        datos = dict(request.data); datos["pedido_id"] = pedido_id
        serializer = ConfirmarVentaSerializer(data=datos); serializer.is_valid(raise_exception=True)
        return Response(_ventas_servicio().convertir_pedido(_venta_dto(serializer.validated_data), _usuario(request)), status=status.HTTP_201_CREATED)


class DeudaClienteView(APIView):
    permission_classes = [VentasAdministrador]
    def get(self, request, cliente_id):
        return Response(_ventas_servicio().deuda_cliente(cliente_id))


class PagosView(APIView):
    permission_classes = [VentasAdministrador]
    def get(self, request):
        cliente_id = request.query_params.get("cliente_id")
        return Response(_ventas_servicio().listar_pagos(int(cliente_id) if cliente_id else None))
    def post(self, request):
        serializer = RegistrarPagoSerializer(data=request.data); serializer.is_valid(raise_exception=True)
        return Response(_ventas_servicio().registrar_pago(_pago_dto(serializer.validated_data), _usuario(request)), status=status.HTTP_201_CREATED)


class PagoDetalleView(APIView):
    permission_classes = [VentasAdministrador]
    def get(self, request, pago_id):
        return Response(_ventas_servicio().detalle_pago(pago_id))


class AnularPagoView(APIView):
    permission_classes = [VentasAdministrador]
    def post(self, request, pago_id):
        serializer = AnularPagoSerializer(data=request.data); serializer.is_valid(raise_exception=True)
        reemplazo = serializer.validated_data.get("reemplazo")
        return Response(_ventas_servicio().anular_pago(
            pago_id, serializer.validated_data["motivo"], _usuario(request), _pago_dto(reemplazo) if reemplazo else None,
        ))


class DocumentoVentaView(APIView):
    permission_classes = [VentasConsulta]
    def get(self, request, venta_id):
        servicio = _ventas_servicio()
        venta = servicio.detalle(venta_id)
        respuesta = HttpResponse(servicio.documento_venta(venta_id), content_type="application/pdf")
        respuesta["Content-Disposition"] = f'inline; filename="{venta["codigo"]}.pdf"'
        return respuesta


class DocumentoPagoView(APIView):
    permission_classes = [VentasAdministrador]
    def get(self, request, pago_id):
        servicio = _ventas_servicio()
        pago = servicio.detalle_pago(pago_id)
        respuesta = HttpResponse(servicio.documento_pago(pago_id), content_type="application/pdf")
        respuesta["Content-Disposition"] = f'inline; filename="{pago["codigo"]}.pdf"'
        return respuesta


class EnviarDocumentoView(APIView):
    permission_classes = [VentasAdministrador]
    def post(self, request, tipo, objeto_id):
        serializer = EnviarDocumentoSerializer(data=request.data); serializer.is_valid(raise_exception=True)
        return Response(_ventas_servicio().enviar_documento(
            tipo, objeto_id, serializer.validated_data["destinatario"], _usuario(request),
        ))


class PlanPagoVentaView(APIView):
    permission_classes = [VentasAdministrador]

    def get(self, request, venta_id):
        return Response(_ventas_servicio().obtener_plan_pago(venta_id))

    def post(self, request, venta_id):
        datos = request.data.copy()
        datos["venta_id"] = venta_id
        serializer = CrearPlanPagoSerializer(data=datos)
        serializer.is_valid(raise_exception=True)
        dto = CrearPlanPagoDTO(**serializer.validated_data)
        return Response(
            _ventas_servicio().crear_plan_pago(dto, _usuario(request)),
            status=status.HTTP_201_CREATED,
        )
