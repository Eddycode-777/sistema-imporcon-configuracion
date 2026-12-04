from rest_framework import status
from django.http import HttpResponse
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser

from apps.catalog.application.dtos import (
    ActualizarCategoriaDTO,
    ActualizarPresentacionDTO,
    ActualizarProductoDTO,
    CategoriaDTO,
    CrearFotoProductoDTO,
    PresentacionDTO,
    ProductoDTO,
    AsignarEAN13DTO,
    CorregirCodigoDTO,
    EmitirEtiquetasDTO,
    ItemEmisionDTO,
    RegistrarGtinsDTO,
)
from apps.catalog.application.codigo_service import CodigoEtiquetaService
from apps.catalog.application.p3_service import CatalogacionP3Service
from apps.catalog.application.services import CatalogoService
from apps.catalog.infrastructure.repositories import (
    RepositorioCatalogo,
    RepositorioCodigos,
    RelojCatalogoDjango,
    UnitOfWorkCatalogoDjango,
)
from apps.security.infrastructure.audit_logger import RegistradorAuditoriaDual
from apps.catalog.infrastructure.barcode_generator import GeneradorEtiquetasBarcode
from apps.catalog.infrastructure.inventory_gateway import AdaptadorInventarioCatalogo
from apps.catalog.infrastructure.forecasting_gateway import AdaptadorFamiliasPredictivasCatalogo
from apps.catalog.infrastructure.p3_repository import RepositorioCatalogacionP3
from apps.catalog.infrastructure.photo_storage import AlmacenFotosCatalogoDjango
from apps.inventory.application.services import InventarioService
from apps.inventory.infrastructure.repositories import RepositorioInventario
from apps.inventory.infrastructure.stock_notifier import NotificadorStockInventario
from apps.catalog.presentation.permissions import CatalogoAdministrador, CatalogoAutenticado
from apps.catalog.presentation.serializers import (
    ActualizarCategoriaSerializer,
    ActualizarPresentacionSerializer,
    ActualizarProductoSerializer,
    CategoriaSerializer,
    FotoProductoSerializer,
    PresentacionSerializer,
    ProductoSerializer,
    AsignarEAN13Serializer,
    CorregirCodigoSerializer,
    EmitirEtiquetasSerializer,
    IniciarCatalogacionSerializer, VinculoP3Serializer, ConfirmarCatalogacionSerializer,
    DistribucionP3Serializer, ConfirmarIngresoP3Serializer,
    ActualizarVinculoP3Serializer, RetirarVinculoP3Serializer,
    RegistrarGtinsSerializer,
)


def _service():
    repo_catalogo = RepositorioCatalogo()
    inventario = InventarioService(RepositorioInventario(NotificadorStockInventario()), repo_catalogo)
    return CatalogoService(
        repo_catalogo,
        UnitOfWorkCatalogoDjango(),
        AlmacenFotosCatalogoDjango(),
        AdaptadorInventarioCatalogo(inventario),
        AdaptadorFamiliasPredictivasCatalogo(),
        RegistradorAuditoriaDual(),
    )


def _codigo_service():
    return CodigoEtiquetaService(
        RepositorioCatalogo(),
        RepositorioCodigos(RelojCatalogoDjango()),
        GeneradorEtiquetasBarcode(),
        UnitOfWorkCatalogoDjango(),
    )


def _usuario_actual(request):
    return (getattr(request, "usuario_payload", None) or {}).get("id_usuario")


def _p3_service():
    repo_catalogo=RepositorioCatalogo()
    inventario=InventarioService(RepositorioInventario(NotificadorStockInventario()),repo_catalogo)
    return CatalogacionP3Service(
        RepositorioCatalogacionP3(RelojCatalogoDjango()),
        repo_catalogo,
        AdaptadorInventarioCatalogo(inventario),
        UnitOfWorkCatalogoDjango(),
    )


def _booleano(valor, predeterminado=False):
    if valor is None:
        return predeterminado
    return str(valor).lower() in {"1", "true", "si", "sí"}


class CategoriaListCreateView(APIView):
    def get_permissions(self):
        permiso = CatalogoAdministrador if self.request.method == "POST" else CatalogoAutenticado
        return [permiso()]

    def get(self, request):
        return Response({
            "categorias": _service().listar_categorias(
                incluir_inactivas=_booleano(request.query_params.get("incluir_inactivas"))
            )
        })

    def post(self, request):
        serializer = CategoriaSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(
            _service().crear_categoria(CategoriaDTO(**serializer.validated_data)),
            status=status.HTTP_201_CREATED,
        )


class CategoriaDetailView(APIView):
    permission_classes = [CatalogoAdministrador]

    def patch(self, request, id_categoria):
        serializer = ActualizarCategoriaSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        datos = dict(serializer.validated_data)
        return Response(_service().actualizar_categoria(
            id_categoria,
            ActualizarCategoriaDTO(
                **datos,
                cambiar_padre="categoria_padre_id" in datos,
            ),
        ))

    def delete(self, request, id_categoria):
        return Response(_service().desactivar_categoria(id_categoria))


class ProductoListCreateView(APIView):
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    def get_permissions(self):
        permiso = CatalogoAdministrador if self.request.method == "POST" else CatalogoAutenticado
        return [permiso()]

    def get(self, request):
        categoria = request.query_params.get("categoria_id")
        activos = None if _booleano(request.query_params.get("incluir_inactivos")) else True
        productos = _service().listar_productos(
            texto=request.query_params.get("q") or None,
            categoria_id=int(categoria) if categoria else None,
            activos=activos,
        )
        return Response({"productos": productos})

    def post(self, request):
        serializer = ProductoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        datos = dict(serializer.validated_data)
        datos["usuario_id"] = _usuario_actual(request)
        return Response(
            _service().crear_producto(ProductoDTO(**datos)),
            status=status.HTTP_201_CREATED,
        )


class ProductoDetailView(APIView):
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_permissions(self):
        permiso = (
            CatalogoAdministrador
            if self.request.method in ("PATCH", "DELETE")
            else CatalogoAutenticado
        )
        return [permiso()]

    def get(self, request, id_producto):
        return Response(_service().detalle_producto(id_producto))

    def patch(self, request, id_producto):
        serializer = ActualizarProductoSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        datos = dict(serializer.validated_data)
        return Response(_service().actualizar_producto(
            id_producto,
            ActualizarProductoDTO(
                **datos,
                cambiar_familia_predictiva="familia_predictiva_id" in datos,
                usuario_id=_usuario_actual(request),
            ),
        ))

    def delete(self, request, id_producto):
        return Response(_service().desactivar_producto(id_producto, _usuario_actual(request)))


class PresentacionCreateView(APIView):
    permission_classes = [CatalogoAdministrador]

    def post(self, request, id_producto):
        serializer = PresentacionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(
            _service().crear_presentacion(
                id_producto, PresentacionDTO(**serializer.validated_data)
            ),
            status=status.HTTP_201_CREATED,
        )


class PresentacionDetailView(APIView):
    permission_classes = [CatalogoAdministrador]

    def patch(self, request, id_presentacion):
        serializer = ActualizarPresentacionSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        datos = dict(serializer.validated_data)
        return Response(_service().actualizar_presentacion(
            id_presentacion,
            ActualizarPresentacionDTO(
                **datos,
                cambiar_contenida="presentacion_contenida_id" in datos,
                cambiar_precio="precio_lista_bs" in datos,
            ),
        ))

    def delete(self, request, id_presentacion):
        return Response(_service().desactivar_presentacion(id_presentacion))


class ProductoFotoCreateView(APIView):
    permission_classes = [CatalogoAdministrador]

    def post(self, request, id_producto):
        serializer = FotoProductoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(
            _service().agregar_foto(
                id_producto, CrearFotoProductoDTO(**serializer.validated_data)
            ),
            status=status.HTTP_201_CREATED,
        )


class ProductoFotoDetailView(APIView):
    permission_classes = [CatalogoAdministrador]

    def patch(self, request, id_producto, id_foto):
        return Response(_service().marcar_foto_principal(id_producto, id_foto))

    def delete(self, request, id_producto, id_foto):
        return Response(_service().eliminar_foto(id_producto, id_foto))


class EtiquetaListView(APIView):
    permission_classes = [CatalogoAutenticado]

    def get(self, request):
        return Response({"etiquetas": _service().listar_etiquetas()})


class CodigoListView(APIView):
    permission_classes = [CatalogoAutenticado]

    def get(self, request):
        return Response({
            "identificaciones": _codigo_service().listar_identificaciones(
                texto=request.query_params.get("q") or None,
                simbologia=request.query_params.get("simbologia") or None,
                solo_pendientes=_booleano(request.query_params.get("pendientes")),
                incluir_inactivos=_booleano(
                    request.query_params.get("incluir_inactivos")
                ),
            )
        })


class GtinListCreateView(APIView):
    def get_permissions(self):
        permiso = CatalogoAdministrador if self.request.method == "POST" else CatalogoAutenticado
        return [permiso()]

    def get(self, request):
        return Response({
            "gtins": _codigo_service().listar_gtins(
                request.query_params.get("estado") or None
            )
        })

    def post(self, request):
        serializer = RegistrarGtinsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(
            {
                "gtins": _codigo_service().registrar_gtins(
                    RegistrarGtinsDTO(
                        usuario_id=_usuario_actual(request),
                        **serializer.validated_data,
                    )
                )
            },
            status=status.HTTP_201_CREATED,
        )


class EscanearCodigoView(APIView):
    permission_classes = [CatalogoAutenticado]

    def get(self, request):
        return Response(_codigo_service().escanear(request.query_params.get("valor")))


class AsignarEAN13View(APIView):
    permission_classes = [CatalogoAdministrador]

    def post(self, request, id_presentacion):
        serializer = AsignarEAN13Serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(
            _codigo_service().asignar_ean13(
                AsignarEAN13DTO(
                    presentacion_id=id_presentacion,
                    usuario_id=_usuario_actual(request),
                    **serializer.validated_data,
                )
            ),
            status=status.HTTP_201_CREATED,
        )


class GenerarCode128View(APIView):
    permission_classes = [CatalogoAdministrador]

    def post(self, request, id_presentacion):
        return Response(
            _codigo_service().generar_code128(
                id_presentacion, _usuario_actual(request)
            ),
            status=status.HTTP_201_CREATED,
        )


class CorregirCodigoView(APIView):
    permission_classes = [CatalogoAdministrador]

    def post(self, request, id_codigo):
        serializer = CorregirCodigoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(_codigo_service().corregir_codigo(
            CorregirCodigoDTO(
                codigo_id=id_codigo,
                usuario_id=_usuario_actual(request),
                **serializer.validated_data,
            )
        ))


class VistaPreviaSvgView(APIView):
    permission_classes = [CatalogoAutenticado]

    def get(self, request, id_codigo):
        return HttpResponse(
            _codigo_service().vista_previa_svg(id_codigo),
            content_type="image/svg+xml",
        )


class EmisionListView(APIView):
    permission_classes = [CatalogoAutenticado]

    def get(self, request, id_codigo):
        return Response({
            "emisiones": _codigo_service().listar_emisiones(id_codigo)
        })


class EmitirEtiquetasView(APIView):
    permission_classes = [CatalogoAdministrador]

    def post(self, request):
        serializer = EmitirEtiquetasSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        datos = serializer.validated_data
        contenido = _codigo_service().emitir(EmitirEtiquetasDTO(
            items=[ItemEmisionDTO(**item) for item in datos["items"]],
            accion=datos["accion"],
            formato=datos["formato"],
            usuario_id=_usuario_actual(request),
        ))
        formato = datos["formato"]
        respuesta = HttpResponse(
            contenido,
            content_type="application/pdf" if formato == "pdf" else "image/svg+xml",
        )
        respuesta["Content-Disposition"] = (
            'attachment; filename="etiquetas-imporcon.pdf"'
            if formato == "pdf"
            else 'attachment; filename="codigo-imporcon.svg"'
        )
        return respuesta


class P3PedidosView(APIView):
    permission_classes=[CatalogoAdministrador]
    def get(self,request): return Response({"pedidos":_p3_service().listar_pedidos(request.query_params.get("q"),request.query_params.get("marca"))})
class P3IngresosPendientesView(APIView):
    permission_classes=[CatalogoAutenticado]
    def get(self,request):
        producto=request.query_params.get("producto_id")
        return Response({"ingresos":_p3_service().listar_ingresos_pendientes(int(producto) if producto else None)})
class P3PedidoDetalleView(APIView):
    permission_classes=[CatalogoAdministrador]
    def get(self,request,pedido_id): return Response(_p3_service().detalle_pedido(pedido_id,request.query_params.get("marca")))
class P3LineaView(APIView):
    permission_classes=[CatalogoAdministrador]
    def get(self,request,linea_id): return Response(_p3_service().detalle_linea(linea_id))
    def post(self,request,linea_id):
        s=IniciarCatalogacionSerializer(data=request.data);s.is_valid(raise_exception=True)
        return Response(_p3_service().iniciar(linea_id,s.validated_data["requiere_desglose"],_usuario_actual(request)),status=201)
class P3VinculoView(APIView):
    permission_classes=[CatalogoAdministrador]
    def post(self,request,linea_id):
        s=VinculoP3Serializer(data=request.data);s.is_valid(raise_exception=True);d=s.validated_data
        return Response(
            _p3_service().identificar_producto_pcs(
                linea_id,
                d["producto_id"],
                d.get("observacion", ""),
                _usuario_actual(request),
            ),
            status=201,
        )
class P3VinculoDetalleView(APIView):
    permission_classes=[CatalogoAdministrador]
    def patch(self,request,vinculo_id):
        s=ActualizarVinculoP3Serializer(data=request.data);s.is_valid(raise_exception=True);d=s.validated_data
        return Response(
            _p3_service().corregir_identificacion_pcs(
                vinculo_id,
                d["producto_id"],
                d["motivo"],
                d.get("observacion", ""),
                _usuario_actual(request),
            )
        )
    def delete(self,request,vinculo_id):
        s=RetirarVinculoP3Serializer(data=request.data);s.is_valid(raise_exception=True)
        return Response(_p3_service().retirar_vinculo(vinculo_id,s.validated_data["motivo"],_usuario_actual(request)))
class P3ConfirmarCatalogacionView(APIView):
    permission_classes=[CatalogoAdministrador]
    def post(self,request,linea_id):
        s=ConfirmarCatalogacionSerializer(data=request.data);s.is_valid(raise_exception=True);d=s.validated_data
        return Response(_p3_service().confirmar(linea_id,d["desglose_completo"],d["observacion"],_usuario_actual(request)))
class P3DistribucionView(APIView):
    permission_classes=[CatalogoAdministrador]
    def post(self,request,vinculo_id):
        s=DistribucionP3Serializer(data=request.data);s.is_valid(raise_exception=True);d=s.validated_data
        return Response(_p3_service().distribuir_incidencia(vinculo_id,d["incidencia_id"],d["presentacion_id"],d["afectadas"],d["recuperadas"],_usuario_actual(request)),status=201)
class P3RevisionIngresoView(APIView):
    permission_classes=[CatalogoAdministrador]
    def get(self,request,vinculo_id): return Response(_p3_service().revisar_ingreso(vinculo_id,request.query_params.get("justificacion","")))
    def post(self,request,vinculo_id):
        s=ConfirmarIngresoP3Serializer(data=request.data);s.is_valid(raise_exception=True);d=s.validated_data
        filas=[{"presentacion_id":f["presentacion_id"],"cantidad":f["cantidad"]} for f in d["filas"]]
        return Response(_p3_service().confirmar_ingreso(vinculo_id,filas,d["justificacion_incidencias"],d["clave_idempotencia"],_usuario_actual(request)),status=201)
class P3MarcasPedidoView(APIView):
    permission_classes=[CatalogoAutenticado]
    def get(self,request,pedido_id): return Response({"marcas":_p3_service().marcas_pedido(pedido_id)})
