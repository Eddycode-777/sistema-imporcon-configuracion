from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalog.infrastructure.repositories import RepositorioCatalogo
from apps.inventory.application.dtos import AccionCasoDTO, AperturaDTO, AumentoInventarioDTO, CasoInventarioDTO, CorreccionInventarioDTO, FilaCorreccionDTO, FilaMovimientoDTO, UbicacionDTO
from apps.inventory.application.i2_services import AjustesInventarioService
from apps.inventory.application.services import InventarioService
from apps.inventory.infrastructure.repositories import RepositorioInventario
from apps.inventory.infrastructure.i2_repository import RepositorioAjustesInventario, UnitOfWorkAjustesInventarioDjango
from apps.security.infrastructure.audit_logger import RegistradorAuditoriaDual
from apps.inventory.infrastructure.stock_notifier import NotificadorStockInventario
from apps.inventory.presentation.permissions import InventarioAdministrador, InventarioAutenticado, InventarioReportar
from apps.inventory.presentation.serializers import AccionCasoSerializer, AperturaSerializer, ActualizarCasoSerializer, ActualizarUbicacionSerializer, AumentoInventarioSerializer, CasoInventarioSerializer, ConfiguracionProductoSerializer, ConfirmarConciliacionSerializer, CorreccionCasoSerializer, CorreccionInventarioSerializer, ExplicacionIdempotenteSerializer, ExplicacionSerializer, FiltroCasosSerializer, FiltroConciliacionesSerializer, FiltroExistenciasSerializer, UbicacionSerializer


def _servicio():
    return InventarioService(RepositorioInventario(NotificadorStockInventario()),RepositorioCatalogo())


def _servicio_i2():
    return AjustesInventarioService(
        RepositorioAjustesInventario(), RepositorioCatalogo(),
        UnitOfWorkAjustesInventarioDjango(), RegistradorAuditoriaDual(),
    )


def _usuario(request):
    return (getattr(request,"usuario_payload",None) or {}).get("id_usuario")


def _confirmar_apertura(request,producto_id):
    serializer=AperturaSerializer(data=request.data);serializer.is_valid(raise_exception=True);datos=serializer.validated_data
    dto=AperturaDTO(producto_id,[FilaMovimientoDTO(**fila) for fila in datos["filas"]],datos["confirma_cero"],datos["clave_idempotencia"],_usuario(request))
    return Response(_servicio().confirmar_apertura(dto),status=status.HTTP_201_CREATED)


class InventarioListaView(APIView):
    permission_classes=[InventarioAutenticado]
    def get(self,request):
        serializer=FiltroExistenciasSerializer(data=request.query_params);serializer.is_valid(raise_exception=True);d=serializer.validated_data
        return Response(_servicio().listar(d["q"],d.get("ubicacion_id"),d["apertura"],d["bajo_minimo"],d["incluir_inactivos"],d["pagina"],d["tamano"],d["con_ingresos_pendientes"]))


class InventarioProductoView(APIView):
    def get_permissions(self):return [(InventarioAdministrador if self.request.method=="POST" else InventarioAutenticado)()]
    def get(self,request,producto_id):return Response(_servicio().detalle(producto_id))
    def post(self,request,producto_id):return _confirmar_apertura(request,producto_id)


class ComprasProductoView(APIView):
    permission_classes=[InventarioAdministrador]
    def get(self,request,producto_id):return Response(_servicio().compras(producto_id))


class AperturaProductoView(APIView):
    permission_classes=[InventarioAdministrador]
    def post(self,request,producto_id):return _confirmar_apertura(request,producto_id)


class ConfiguracionProductoView(APIView):
    permission_classes=[InventarioAdministrador]
    def put(self,request,producto_id):
        serializer=ConfiguracionProductoSerializer(data=request.data);serializer.is_valid(raise_exception=True);d=serializer.validated_data
        return Response(_servicio().configurar(producto_id,d.get("stock_minimo_base"),d["ubicacion_ids"]))


class UbicacionesView(APIView):
    def get_permissions(self):return [(InventarioAdministrador if self.request.method=="POST" else InventarioAutenticado)()]
    def get(self,request):return Response({"ubicaciones":_servicio().listar_ubicaciones(str(request.query_params.get("incluir_inactivas","")).lower() in ("1","true","si"))})
    def post(self,request):
        serializer=UbicacionSerializer(data=request.data);serializer.is_valid(raise_exception=True)
        return Response(_servicio().crear_ubicacion(UbicacionDTO(**serializer.validated_data)),status=status.HTTP_201_CREATED)


class UbicacionDetalleView(APIView):
    permission_classes=[InventarioAdministrador]
    def patch(self,request,ubicacion_id):
        serializer=ActualizarUbicacionSerializer(data=request.data);serializer.is_valid(raise_exception=True);d=serializer.validated_data
        return Response(_servicio().actualizar_ubicacion(ubicacion_id,d["referencia"]))
    def delete(self,request,ubicacion_id):return Response(_servicio().desactivar_ubicacion(ubicacion_id))


class CasosInventarioView(APIView):
    permission_classes=[InventarioReportar]
    def get(self,request):
        serializer=FiltroCasosSerializer(data=request.query_params);serializer.is_valid(raise_exception=True);d=serializer.validated_data
        return Response(_servicio_i2().listar_casos(d["q"],d.get("producto_id"),d["motivo"],d["estado"],d["pagina"],d["tamano"],d.get("fecha_desde"),d.get("fecha_hasta")))
    def post(self,request):
        serializer=CasoInventarioSerializer(data=request.data);serializer.is_valid(raise_exception=True);d=serializer.validated_data
        dto=CasoInventarioDTO(d["producto_id"],d["motivo"],d["explicacion"],_usuario(request),d.get("presentacion_id"),d.get("cantidad"),d.get("fotografia"),d["clave_idempotencia"])
        return Response(_servicio_i2().crear_caso(dto),status=status.HTTP_201_CREATED)


class CasoInventarioDetalleView(APIView):
    def get_permissions(self):return [(InventarioAdministrador if self.request.method=="PATCH" else InventarioAutenticado)()]
    def get(self,request,caso_id):return Response(_servicio_i2().detalle_caso(caso_id))
    def patch(self,request,caso_id):
        serializer=ActualizarCasoSerializer(data=request.data);serializer.is_valid(raise_exception=True);d=serializer.validated_data
        return Response(_servicio_i2().actualizar_caso(caso_id,d.get("presentacion_id"),d.get("cantidad"),d["explicacion"],d.get("fotografia"),_usuario(request)))


def _accion_caso(request,caso_id,metodo,serializer_class=AccionCasoSerializer):
    serializer=serializer_class(data=request.data);serializer.is_valid(raise_exception=True);d=serializer.validated_data
    dto=AccionCasoDTO(caso_id,d["presentacion_id"],d["cantidad"],d["explicacion"],d["clave_idempotencia"],_usuario(request),d.get("fotografia"),d.get("direccion"),d.get("accion_corregida_id"))
    return Response(getattr(_servicio_i2(),metodo)(dto),status=status.HTTP_201_CREATED)


class ConfirmarPerdidaView(APIView):
    permission_classes=[InventarioAdministrador]
    def post(self,request,caso_id):return _accion_caso(request,caso_id,"confirmar_perdida")


class RecuperarCasoView(APIView):
    permission_classes=[InventarioAdministrador]
    def post(self,request,caso_id):return _accion_caso(request,caso_id,"recuperar")


class CorregirCasoView(APIView):
    permission_classes=[InventarioAdministrador]
    def post(self,request,caso_id):return _accion_caso(request,caso_id,"corregir_caso",CorreccionCasoSerializer)


class CerrarCasoView(APIView):
    permission_classes=[InventarioAdministrador]
    def post(self,request,caso_id):
        serializer=ExplicacionSerializer(data=request.data);serializer.is_valid(raise_exception=True)
        return Response(_servicio_i2().cerrar_sin_perdida(caso_id,serializer.validated_data["explicacion"],_usuario(request)))


class ReabrirCasoView(APIView):
    permission_classes=[InventarioAdministrador]
    def post(self,request,caso_id):
        serializer=ExplicacionSerializer(data=request.data);serializer.is_valid(raise_exception=True)
        return Response(_servicio_i2().reabrir(caso_id,serializer.validated_data["explicacion"],_usuario(request)))


class AnularCasoView(APIView):
    permission_classes=[InventarioAdministrador]
    def post(self,request,caso_id):
        serializer=ExplicacionIdempotenteSerializer(data=request.data);serializer.is_valid(raise_exception=True);d=serializer.validated_data
        return Response(_servicio_i2().anular(caso_id,d["explicacion"],d["clave_idempotencia"],_usuario(request)),status=status.HTTP_201_CREATED)


class CorreccionesInventarioView(APIView):
    permission_classes=[InventarioAdministrador]
    def post(self,request):
        serializer=CorreccionInventarioSerializer(data=request.data);serializer.is_valid(raise_exception=True);d=serializer.validated_data
        dto=CorreccionInventarioDTO(d["operacion_origen_id"],[FilaCorreccionDTO(**f) for f in d["filas"]],d["explicacion"],d["clave_idempotencia"],_usuario(request),d.get("fotografia"))
        return Response(_servicio_i2().corregir_registro(dto),status=status.HTTP_201_CREATED)


class AumentoInventarioView(APIView):
    permission_classes=[InventarioAdministrador]
    def post(self,request,producto_id):
        serializer=AumentoInventarioSerializer(data=request.data);serializer.is_valid(raise_exception=True);d=serializer.validated_data
        dto=AumentoInventarioDTO(producto_id,d["presentacion_id"],d["cantidad"],d["explicacion"],d["clave_idempotencia"],_usuario(request))
        return Response(_servicio_i2().registrar_aumento(dto),status=status.HTTP_201_CREATED)


class ConciliacionesInventarioView(APIView):
    permission_classes=[InventarioAutenticado]
    def get(self,request):
        serializer=FiltroConciliacionesSerializer(data=request.query_params);serializer.is_valid(raise_exception=True)
        return Response(_servicio_i2().listar_conciliaciones(serializer.validated_data["estado"]))


class ConciliacionInventarioDetalleView(APIView):
    def get_permissions(self):return [(InventarioAdministrador if self.request.method=="POST" else InventarioAutenticado)()]
    def get(self,request,ingreso_id):return Response(_servicio_i2().detalle_conciliacion(ingreso_id))
    def post(self,request,ingreso_id):
        serializer=ConfirmarConciliacionSerializer(data=request.data);serializer.is_valid(raise_exception=True);d=serializer.validated_data
        return Response(_servicio_i2().confirmar_conciliacion(ingreso_id,d["revision_origen"],d["explicacion"],d["clave_idempotencia"],_usuario(request)),status=status.HTTP_201_CREATED)
