"""
Repositorios Django — Módulo de Abastecimiento e Importaciones.

Implementan los contratos de `application/interfaces.py` usando el ORM. Esta es la
única capa, junto con `models.py`, que toca Django.

Cada repositorio traduce entre la entidad de dominio (con sus nombres de negocio,
por ejemplo `id_pedido`) y el modelo ORM (con sus nombres de columna, por ejemplo
`pedido_id`). Esa traducción vive acá y en ningún otro lado.

Convenciones:
  · Los valores de los Enum se guardan como texto (el `.value`), nunca el nombre del
    miembro. Cambiar el nombre de un miembro no debe invalidar los datos ya
    guardados.
  · Al leer, el texto se convierte de vuelta al Enum del dominio. Si el texto no
    corresponde a ningún miembro, se lanza el error del dominio en vez de devolver un
    `None` silencioso: un estado desconocido es un dato corrupto y ocultarlo
    convertiría un error visible en un comportamiento raro más adelante.
"""

from datetime import date
import hashlib
from dataclasses import replace
from decimal import Decimal
from typing import List, Optional

from django.db import IntegrityError, transaction
from django.db.models import Count, Max, Prefetch, Q

from apps.supply.application.interfaces import (
    IRepositorioAgenteCompra,
    IRepositorioConsultaPrecioReferencia,
    IRepositorioDocumentoPedido,
    IRepositorioEnvioCotizacion,
    IRepositorioConfirmacionCotizacion,
    IRepositorioHistorialPedido,
    IRepositorioPedido,
    IRepositorioProveedor,
    IRepositorioSolicitudCotizacion,
)
from apps.supply.domain.constants import (
    DecisionConciliacion,
    DecisionRonda,
    EstadoCumplimiento,
    EstadoItemCotizacion,
    EstadoLinea,
    EstadoPlanificacionLinea,
    EstadoPedido,
    EstadoSolicitud,
    EstadoTokenFormulario,
    EtiquetaAvance,
    MetodoEnvio,
    OrigenCambio,
    TipoItemCotizacion,
    ViaRespuestaCotizacion,
)
from apps.supply.domain.entities import (
    AgenteCompraEntidad,
    DocumentoPdfPedidoEntidad,
    EnvioSolicitudCotizacionEntidad,
    HistorialCambioPedidoEntidad,
    ItemCotizacionEntidad,
    LineaPedidoEntidad,
    PedidoConLineasEntidad,
    PedidoEntidad,
    ProveedorEntidad,
    RondaCotizacionEntidad,
    SolicitudConItemsEntidad,
    SolicitudCotizacionEntidad,
)
from apps.supply.domain.exceptions import EstadoInvalidoError
from apps.supply.infrastructure.models import (
    ModeloAgenteCompra,
    ModeloConsultaPrecioReferencia,
    ModeloDocumentoPdfPedido,
    ModeloEnvioSolicitudCotizacion,
    ModeloConfirmacionCotizacion,
    ModeloHistorialCambioPedido,
    ModeloItemCotizacion,
    ModeloLineaPedido,
    ModeloOrigenLineaExcel,
    ModeloPedido,
    ModeloProveedor,
    ModeloRondaCotizacion,
    ModeloSolicitudCotizacion,
)


# ─── Helpers de conversión Enum ↔ texto ───────────────────────────────────────

def _a_enum(texto, enum_principal, codigo_http_entidad=None):
    """
    Convierte un texto de la base de datos al Enum del dominio.

    Si el texto no corresponde a ningún miembro lanza `EstadoInvalidoError`. Un estado
    desconocido significa que hay datos corruptos o que alguien escribió en la tabla
    saltándose la aplicación, y en los dos casos lo correcto es enterarse.
    """
    try:
        return enum_principal(texto)
    except ValueError:
        raise EstadoInvalidoError(
            "El valor '%s' guardado no corresponde a ningún %s válido."
            % (texto, enum_principal.__name__)
        )


# ─── Traducción de nombres de dominio a columnas del modelo ───────────────────
#
# El dominio llama `proveedor_id` a lo que el modelo llama `id_proveedor_id`, porque
# una clave foránea en Django expone el id con el sufijo `_id`. Sin esta traducción,
# `setattr(modelo, "proveedor_id", 7)` crearía un atributo nuevo que Django ignora al
# guardar: el método respondería que tuvo éxito y el proveedor no quedaría vinculado.
# El fallo sería invisible hasta que alguien revisara el pedido a ojo.

_TRADUCCION_PEDIDO = {
    "agente_compra_id": "id_agente_id",
}

_TRADUCCION_LINEA = {
    "proveedor_id": "id_proveedor_id",
    "grupo_carton_id": "id_grupo_carton_id",
}

_TRADUCCION_PROVEEDOR = {
    "agente_compra_id": "id_agente_id",
}


def _aplicar(modelo, campos, traduccion):
    """
    Escribe en el modelo los campos indicados y guarda.

    Regla: se ignoran los valores `None`. `**campos` es una actualización PARCIAL, y en
    una actualización parcial un `None` significa "no me fijes en este campo", no
    "vacíame este campo". Confundir las dos cosas dejaría columnas NOT NULL en null.

    Para limpiar un campo hay que decirlo explícitamente con un método dedicado
    (`actualizar_revision`), no pasando `None` por acá.
    """
    for campo, valor in campos.items():
        if valor is not None:
            setattr(modelo, traduccion.get(campo, campo), valor)
    modelo.save()
    return modelo


# ─── Agente de compra ─────────────────────────────────────────────────────────

def _entidad_agente(modelo: ModeloAgenteCompra) -> AgenteCompraEntidad:
    return AgenteCompraEntidad(
        id_agente=modelo.id_agente,
        nombre=modelo.nombre,
        empresa=modelo.empresa,
        telefono_wechat=modelo.telefono_wechat,
        email=modelo.email,
        fecha_registro=modelo.fecha_registro,
    )


class RepositorioAgenteCompra(IRepositorioAgenteCompra):

    def crear(self, nombre, empresa=None, telefono_wechat=None, email=None):
        modelo = ModeloAgenteCompra.objects.create(
            nombre=nombre,
            empresa=empresa,
            telefono_wechat=telefono_wechat,
            email=email,
            fecha_registro=date.today(),
        )
        return _entidad_agente(modelo)

    def obtener_por_id(self, id_agente):
        modelo = ModeloAgenteCompra.objects.filter(id_agente=id_agente).first()
        return _entidad_agente(modelo) if modelo else None

    def listar(self):
        return [_entidad_agente(m) for m in ModeloAgenteCompra.objects.all()]

    def actualizar(self, id_agente, **campos):
        modelo = ModeloAgenteCompra.objects.get(id_agente=id_agente)
        for campo, valor in campos.items():
            if valor is not None:
                setattr(modelo, campo, valor)
        modelo.save()
        return _entidad_agente(modelo)


# ─── Proveedor ────────────────────────────────────────────────────────────────

def _entidad_proveedor(modelo: ModeloProveedor) -> ProveedorEntidad:
    return ProveedorEntidad(
        id_proveedor=modelo.id_proveedor,
        codigo_tienda=modelo.codigo_tienda,
        nombre=modelo.nombre,
        telefono=modelo.telefono,
        linea_producto=modelo.linea_producto,
        agente_compra_id=modelo.id_agente_id,
        fecha_registro=modelo.fecha_registro,
    )


class RepositorioProveedor(IRepositorioProveedor):

    def crear(self, codigo_tienda, nombre=None, telefono=None, linea_producto=None,
              agente_compra_id=None):
        modelo = ModeloProveedor.objects.create(
            codigo_tienda=codigo_tienda,
            nombre=nombre,
            telefono=telefono,
            linea_producto=linea_producto,
            id_agente_id=agente_compra_id,
            fecha_registro=date.today(),
        )
        return _entidad_proveedor(modelo)

    def obtener_por_id(self, id_proveedor):
        modelo = ModeloProveedor.objects.filter(id_proveedor=id_proveedor).first()
        return _entidad_proveedor(modelo) if modelo else None

    def obtener_por_codigo(self, codigo_tienda):
        modelo = ModeloProveedor.objects.filter(codigo_tienda__iexact=codigo_tienda).first()
        return _entidad_proveedor(modelo) if modelo else None

    def listar(self, agente_compra_id=None):
        consulta = ModeloProveedor.objects.all()
        if agente_compra_id is not None:
            consulta = consulta.filter(id_agente_id=agente_compra_id)
        return [_entidad_proveedor(m) for m in consulta]

    def actualizar(self, id_proveedor, **campos):
        modelo = ModeloProveedor.objects.get(id_proveedor=id_proveedor)
        _aplicar(modelo, campos, _TRADUCCION_PROVEEDOR)
        return _entidad_proveedor(modelo)


# ─── Pedido ───────────────────────────────────────────────────────────────────

def _entidad_pedido(modelo: ModeloPedido) -> PedidoEntidad:
    return PedidoEntidad(
        id_pedido=modelo.id_pedido,
        numero_pedido=modelo.numero_pedido,
        agente_compra_id=modelo.id_agente_id,
        nota_destino=modelo.nota_destino,
        etiqueta_avance=(
            _a_enum(modelo.etiqueta_avance, EtiquetaAvance)
            if modelo.etiqueta_avance else None
        ),
        estado=_a_enum(modelo.estado, EstadoPedido),
        origen=modelo.origen,
        fecha_creacion=modelo.fecha_creacion,
        fecha_paso_gestion=modelo.fecha_paso_gestion,
        fecha_excel_confirmado=modelo.fecha_excel_confirmado,
        total_productos=getattr(modelo, "total_productos", 0),
    )


def _entidad_linea(modelo: ModeloLineaPedido) -> LineaPedidoEntidad:
    return LineaPedidoEntidad(
        id_linea=modelo.id_linea,
        pedido_id=modelo.id_pedido_id,
        producto_id=modelo.producto_id,
        descripcion_nueva=modelo.descripcion_nueva,
        proveedor_id=modelo.id_proveedor_id,
        proveedor_texto=modelo.proveedor_texto,
        indicaciones_compra=modelo.indicaciones_compra,
        foto_planificacion=(
            modelo.foto_planificacion.url if modelo.foto_planificacion else None
        ),
        cantidad=modelo.cantidad,
        cantidad_pedida=modelo.cantidad_pedida,
        precio_unitario_rmb=modelo.precio_unitario_rmb,
        precio_fob_usd=modelo.precio_fob_usd,
        codigo_item_excel=modelo.codigo_item_excel,
        grupo_carton_id=modelo.id_grupo_carton_id,
        cartones=modelo.cartones,
        cbm_total=modelo.cbm_total,
        estado_cumplimiento=(
            _a_enum(modelo.estado_cumplimiento, EstadoCumplimiento)
            if modelo.estado_cumplimiento else None
        ),
        es_detalle_excel=modelo.es_detalle_excel,
        estado_conciliacion=(
            _a_enum(modelo.estado_conciliacion, DecisionConciliacion)
            if modelo.estado_conciliacion else None
        ),
        unidad_texto=modelo.unidad_texto,
        estado_linea=_a_enum(modelo.estado_linea, EstadoLinea),
        estado_planificacion=_a_enum(
            modelo.estado_planificacion, EstadoPlanificacionLinea
        ),
        agregada_post_gestion=modelo.agregada_post_gestion,
        requiere_revision=modelo.requiere_revision,
        motivo_revision=modelo.motivo_revision,
        estado_incorporacion=modelo.estado_incorporacion,
        fecha_creacion=modelo.fecha_creacion,
    )


class RepositorioPedido(IRepositorioPedido):

    # ── Lectura ──

    def obtener_por_id(self, id_pedido):
        modelo = ModeloPedido.objects.filter(id_pedido=id_pedido).first()
        return _entidad_pedido(modelo) if modelo else None

    def obtener_por_numero(self, numero_pedido):
        modelo = ModeloPedido.objects.filter(numero_pedido=numero_pedido).first()
        return _entidad_pedido(modelo) if modelo else None

    def obtener_con_lineas(self, id_pedido):
        modelo = ModeloPedido.objects.filter(id_pedido=id_pedido).first()
        if not modelo:
            return None
        lineas = [
            _entidad_linea(m)
            for m in ModeloLineaPedido.objects.filter(id_pedido_id=id_pedido)
        ]
        return PedidoConLineasEntidad(pedido=_entidad_pedido(modelo), lineas=lineas)

    def listar(self, estado=None, agente_compra_id=None):
        consulta = ModeloPedido.objects.annotate(
            total_productos=Count(
                "lineas",
                filter=Q(lineas__estado_linea=EstadoLinea.ACTIVA.value, lineas__es_detalle_excel=False),
                distinct=True,
            )
        )
        if estado is not None:
            consulta = consulta.filter(estado=_a_enum(estado, EstadoPedido).value)
        if agente_compra_id is not None:
            consulta = consulta.filter(id_agente_id=agente_compra_id)
        return [_entidad_pedido(m) for m in consulta]

    def listar_lineas(self, id_pedido, solo_activas=False):
        consulta = ModeloLineaPedido.objects.filter(id_pedido_id=id_pedido)
        if solo_activas:
            consulta = consulta.filter(estado_linea=EstadoLinea.ACTIVA.value)
        return [_entidad_linea(m) for m in consulta]

    def obtener_linea(self, id_linea):
        modelo = ModeloLineaPedido.objects.filter(id_linea=id_linea).first()
        return _entidad_linea(modelo) if modelo else None

    def obtener_referencia_precio_mas_reciente(self, id_linea):
        ultima = (
            ModeloConsultaPrecioReferencia.objects
            .filter(id_linea_id=id_linea)
            .order_by("-fecha_consulta", "-id_consulta")
            .first()
        )
        return ultima.precio_referencia_rmb if ultima else None

    # ── Escritura ──

    def listar_origenes_excel(self, id_pedido):
        origenes = {}
        consulta = (
            ModeloOrigenLineaExcel.objects
            .filter(id_linea__id_pedido_id=id_pedido)
            .order_by("id_linea_id", "pestana_origen", "numero_fila_origen", "id_origen")
        )
        for origen in consulta:
            origenes.setdefault(origen.id_linea_id, []).append({
                "pestana_origen": origen.pestana_origen,
                "numero_fila_origen": origen.numero_fila_origen,
                "tipo_fuente": origen.tipo_fuente,
                "codigo_item_excel": origen.codigo_item_excel,
            })
        return origenes

    def crear(self, agente_compra_id, nota_destino=None, etiqueta_avance=None, origen="manual"):
        """
        Crea el pedido en `en_preparacion` con su número correlativo.

        El número se genera leyendo el máximo existente y se reintenta ante una
        colisión. Dos pedidos creados en el mismo instante pueden calcular el mismo
        número; el `unique=True` de la columna es la garantía real y el reintento
        resuelve la carrera sin necesidad de bloquear la tabla.
        """
        for intento in range(5):
            numero = self._generar_numero_pedido()
            try:
                with transaction.atomic():
                    modelo = ModeloPedido.objects.create(
                        numero_pedido=numero,
                        id_agente_id=agente_compra_id,
                        nota_destino=nota_destino,
                        etiqueta_avance=etiqueta_avance,
                        estado=EstadoPedido.EN_PREPARACION.value,
                        origen=origen,
                    )
                return _entidad_pedido(modelo)
            except IntegrityError:
                if intento == 4:
                    raise
        raise IntegrityError(
            "No se pudo asignar un número de pedido libre tras 5 intentos."
        )

    def _generar_numero_pedido(self) -> str:
        """
        Calcula el siguiente número correlativo con el formato `PED-0001`.

        Se apoya en el orden lexicográfico del texto, que coincide con el numérico
        mientras todos los números tengan la misma cantidad de dígitos. Por eso el
        formato es de ancho fijo con ceros a la izquierda: `PED-9` ordenaría después
        de `PED-10` y el correlativo volvería hacia atrás.
        """
        ultimo = (
            ModeloPedido.objects
            .filter(numero_pedido__startswith="PED-")
            .order_by("-numero_pedido")
            .values_list("numero_pedido", flat=True)
            .first()
        )
        consecutivo = int(ultimo.split("-")[1]) + 1 if ultimo else 1
        return "PED-%04d" % consecutivo

    def actualizar_pedido(self, id_pedido, **campos):
        modelo = ModeloPedido.objects.get(id_pedido=id_pedido)
        _aplicar(modelo, campos, _TRADUCCION_PEDIDO)
        return _entidad_pedido(modelo)

    def crear_linea(self, id_pedido, producto_id=None, descripcion_nueva=None,
                    proveedor_id=None, proveedor_texto=None,
                    indicaciones_compra=None, foto_planificacion=None,
                    cantidad=Decimal("0"),
                    precio_unitario_rmb=None,
                    unidad_texto=None,
                    agregada_post_gestion=False,
                    estado_incorporacion="aprobada"):
        modelo = ModeloLineaPedido.objects.create(
            id_pedido_id=id_pedido,
            producto_id=producto_id,
            descripcion_nueva=descripcion_nueva,
            id_proveedor_id=proveedor_id,
            proveedor_texto=proveedor_texto,
            indicaciones_compra=indicaciones_compra,
            foto_planificacion=foto_planificacion,
            cantidad=cantidad,
            precio_unitario_rmb=precio_unitario_rmb,
            unidad_texto=unidad_texto,
            agregada_post_gestion=agregada_post_gestion,
            estado_incorporacion=estado_incorporacion,
        )
        return _entidad_linea(modelo)

    def actualizar_linea(self, id_linea, **campos):
        modelo = ModeloLineaPedido.objects.get(id_linea=id_linea)
        _aplicar(modelo, campos, _TRADUCCION_LINEA)
        return _entidad_linea(modelo)

    def eliminar_foto_planificacion(self, id_linea):
        modelo = ModeloLineaPedido.objects.get(id_linea=id_linea)
        if modelo.foto_planificacion:
            modelo.foto_planificacion.delete(save=False)
            modelo.foto_planificacion = None
            modelo.save(update_fields=["foto_planificacion"])
        return _entidad_linea(modelo)

    def actualizar_revision(self, id_linea, requiere, motivo):
        """
        Fija la marca de revisión y su motivo en una sola operación.

        Existe aparte de `actualizar_linea` porque desmarchar una revisión tiene que
        BORRAR el motivo, y `actualizar_linea` ignora los `None` a propósito —en una
        actualización parcial, `None` significa "no me fijes" y no "vacíame"—. Con un
        método dedicado, `save(update_fields=...)` declara exactamente qué columnas
        cambian y el motivo efectivamente se borra.
        """
        modelo = ModeloLineaPedido.objects.get(id_linea=id_linea)
        modelo.requiere_revision = requiere
        modelo.motivo_revision = motivo
        modelo.estado_planificacion = (
            EstadoPlanificacionLinea.POR_REVISAR.value
            if requiere
            else EstadoPlanificacionLinea.LISTO.value
        )
        modelo.save(
            update_fields=[
                "requiere_revision", "motivo_revision", "estado_planificacion"
            ]
        )
        return _entidad_linea(modelo)

    def actualizar_estado_planificacion(self, id_linea, estado):
        modelo = ModeloLineaPedido.objects.get(id_linea=id_linea)
        modelo.estado_planificacion = estado
        # Compatibilidad con clientes antiguos que todavía leen la marca anterior.
        modelo.requiere_revision = estado == EstadoPlanificacionLinea.POR_REVISAR.value
        if not modelo.requiere_revision:
            modelo.motivo_revision = None
        modelo.save(
            update_fields=[
                "estado_planificacion", "requiere_revision", "motivo_revision"
            ]
        )
        return _entidad_linea(modelo)

    def eliminar_linea(self, id_linea):
        ModeloLineaPedido.objects.filter(id_linea=id_linea).delete()

    def anular_linea(self, id_linea):
        modelo = ModeloLineaPedido.objects.get(id_linea=id_linea)
        modelo.estado_linea = EstadoLinea.ANULADA.value
        modelo.save(update_fields=["estado_linea"])
        return _entidad_linea(modelo)

    def marcar_lineas_como_armado_original(self, id_pedido):
        # `agregada_post_gestion=False` sobre las líneas VIGENTES (no anuladas): una
        # línea anulada antes del paso a gestión no forma parte del armado que se le
        # muestra al agente.
        actualizadas = ModeloLineaPedido.objects.filter(
            id_pedido_id=id_pedido,
            estado_linea=EstadoLinea.ACTIVA.value,
        ).update(agregada_post_gestion=False)
        return actualizadas

    def siguiente_numero_ronda(self, id_item) -> int:
        # Serializa la numeración de rondas del mismo ítem. La restricción UNIQUE
        # actúa como segunda defensa ante escrituras concurrentes.
        ModeloItemCotizacion.objects.select_for_update().get(id_item=id_item)
        maximo = (
            ModeloRondaCotizacion.objects
            .filter(id_item_id=id_item)
            .aggregate(m=Max("numero_ronda"))["m"]
        )
        return (maximo or 0) + 1


# ─── Consulta de precio de referencia ─────────────────────────────────────────

class RepositorioConsultaPrecioReferencia(IRepositorioConsultaPrecioReferencia):

    def crear(self, id_linea, agente_compra_id, precio_referencia_rmb, disponible,
              nota=None, fecha_consulta=None):
        ModeloConsultaPrecioReferencia.objects.create(
            id_linea_id=id_linea,
            id_agente_id=agente_compra_id,
            precio_referencia_rmb=precio_referencia_rmb,
            disponible=disponible,
            nota=nota,
            fecha_consulta=fecha_consulta or date.today(),
        )

    def listar_por_linea(self, id_linea):
        return [
            {
                "id_consulta": c.id_consulta,
                "precio_referencia_rmb": c.precio_referencia_rmb,
                "disponible": c.disponible,
                "nota": c.nota,
                "fecha_consulta": c.fecha_consulta,
            }
            for c in ModeloConsultaPrecioReferencia.objects
            .filter(id_linea_id=id_linea)
            .order_by("-fecha_consulta", "-id_consulta")
        ]


# ─── Solicitudes, ítems y rondas ──────────────────────────────────────────────

def _entidad_solicitud(modelo: ModeloSolicitudCotizacion) -> SolicitudCotizacionEntidad:
    return SolicitudCotizacionEntidad(
        id_solicitud=modelo.id_solicitud,
        pedido_id=modelo.id_pedido_id,
        agente_compra_id=modelo.id_agente_id,
        estado=_a_enum(modelo.estado, EstadoSolicitud),
        fecha_creacion=modelo.fecha_creacion,
    )


def _entidad_item(modelo: ModeloItemCotizacion) -> ItemCotizacionEntidad:
    return ItemCotizacionEntidad(
        id_item=modelo.id_item,
        solicitud_id=modelo.id_solicitud_id,
        linea_pedido_id=modelo.id_linea_id,
        tipo=_a_enum(modelo.tipo, TipoItemCotizacion),
        cantidad_adicional=modelo.cantidad_adicional,
        estado_item=_a_enum(modelo.estado_item, EstadoItemCotizacion),
        cantidad_antes_aprobacion=modelo.cantidad_antes_aprobacion,
        cantidad_despues_aprobacion=modelo.cantidad_despues_aprobacion,
        precio_antes_aprobacion=modelo.precio_antes_aprobacion,
        precio_despues_aprobacion=modelo.precio_despues_aprobacion,
        motivo_rechazo=modelo.motivo_rechazo,
        unidad_aprobada=modelo.unidad_aprobada,
        proveedor_aprobado_texto=modelo.proveedor_aprobado_texto,
        observacion_aprobacion=modelo.observacion_aprobacion,
        fecha_decision=modelo.fecha_decision,
    )


def _entidad_ronda(modelo: ModeloRondaCotizacion) -> RondaCotizacionEntidad:
    return RondaCotizacionEntidad(
        id_ronda=modelo.id_ronda,
        item_id=modelo.id_item_id,
        numero_ronda=modelo.numero_ronda,
        proveedor_id=modelo.id_proveedor_id,
        proveedor_texto=modelo.proveedor_texto,
        precio_unitario_rmb=modelo.precio_unitario_rmb,
        disponibilidad=modelo.disponibilidad,
        comentario_agente=modelo.comentario_agente,
        foto_producto=(
            modelo.foto_producto_archivo.url
            if modelo.foto_producto_archivo
            else modelo.foto_producto
        ),
        via_respuesta=_a_enum(modelo.via_respuesta, ViaRespuestaCotizacion),
        fecha_respuesta=modelo.fecha_respuesta,
        decision=_a_enum(modelo.decision, DecisionRonda),
    )


class RepositorioSolicitudCotizacion(IRepositorioSolicitudCotizacion):

    def crear_solicitud(self, id_pedido, agente_compra_id):
        modelo = ModeloSolicitudCotizacion.objects.create(
            id_pedido_id=id_pedido,
            id_agente_id=agente_compra_id,
            estado=EstadoSolicitud.BORRADOR.value,
        )
        return _entidad_solicitud(modelo)

    def obtener_solicitud(self, id_solicitud, bloquear=False):
        consulta = ModeloSolicitudCotizacion.objects
        if bloquear:
            consulta = consulta.select_for_update()
        modelo = consulta.filter(id_solicitud=id_solicitud).first()
        return _entidad_solicitud(modelo) if modelo else None

    def obtener_solicitud_con_items(self, id_solicitud):
        consulta_items = ModeloItemCotizacion.objects.select_related(
            "id_linea"
        ).prefetch_related("rondas")
        modelo = (
            ModeloSolicitudCotizacion.objects
            .prefetch_related(Prefetch("items", queryset=consulta_items))
            .filter(id_solicitud=id_solicitud)
            .first()
        )
        if not modelo:
            return None
        modelos_item = list(modelo.items.all())
        items = [_entidad_item(item) for item in modelos_item]
        rondas = {
            item.id_item: [_entidad_ronda(ronda) for ronda in item.rondas.all()]
            for item in modelos_item
        }
        lineas = {
            item.id_linea_id: _entidad_linea(item.id_linea)
            for item in modelos_item
        }
        return SolicitudConItemsEntidad(
            solicitud=_entidad_solicitud(modelo),
            items=items,
            rondas_por_item=rondas,
            lineas_por_id=lineas,
        )

    def actualizar_solicitud(self, id_solicitud, **campos):
        modelo = ModeloSolicitudCotizacion.objects.get(id_solicitud=id_solicitud)
        for campo, valor in campos.items():
            if valor is not None:
                setattr(modelo, campo, valor)
        modelo.save()
        return _entidad_solicitud(modelo)

    def eliminar_solicitud(self, id_solicitud):
        ModeloSolicitudCotizacion.objects.filter(id_solicitud=id_solicitud).delete()

    def listar_solicitudes(self, id_pedido=None, estado=None):
        consulta = ModeloSolicitudCotizacion.objects.all()
        if id_pedido is not None:
            consulta = consulta.filter(id_pedido_id=id_pedido)
        if estado is not None:
            consulta = consulta.filter(estado=_a_enum(estado, EstadoSolicitud).value)
        return [_entidad_solicitud(m) for m in consulta]

    def crear_item(self, id_linea, tipo, id_solicitud=None, cantidad_adicional=None):
        modelo = ModeloItemCotizacion.objects.create(
            id_linea_id=id_linea,
            id_solicitud_id=id_solicitud,
            tipo=_a_enum(tipo, TipoItemCotizacion).value,
            cantidad_adicional=cantidad_adicional,
            estado_item=EstadoItemCotizacion.PENDIENTE.value,
        )
        return _entidad_item(modelo)

    def obtener_item(self, id_item):
        modelo = ModeloItemCotizacion.objects.filter(id_item=id_item).first()
        return _entidad_item(modelo) if modelo else None

    def actualizar_item(self, id_item, **campos):
        modelo = ModeloItemCotizacion.objects.get(id_item=id_item)
        for campo, valor in campos.items():
            if valor is not None:
                setattr(modelo, campo, valor)
        modelo.save()
        return _entidad_item(modelo)

    def convertir_item_a_producto_nuevo(self, id_item, id_linea_nueva):
        modelo = ModeloItemCotizacion.objects.get(id_item=id_item)
        modelo.id_linea_id = id_linea_nueva
        modelo.tipo = TipoItemCotizacion.NUEVO_PRODUCTO.value
        modelo.cantidad_adicional = None
        modelo.save(update_fields=["id_linea", "tipo", "cantidad_adicional"])
        return _entidad_item(modelo)

    def eliminar_item(self, id_item):
        ModeloItemCotizacion.objects.filter(id_item=id_item).delete()

    def listar_items_por_linea(self, id_linea):
        return [
            _entidad_item(m)
            for m in ModeloItemCotizacion.objects.filter(id_linea_id=id_linea)
        ]

    def crear_ronda(self, id_item, numero_ronda, precio_unitario_rmb, via_respuesta,
                    proveedor_id=None, proveedor_texto=None, foto_producto=None,
                    disponibilidad="disponible", comentario_agente=None,
                    fecha_respuesta=None, decision="pendiente"):
        campos_foto = {}
        if foto_producto:
            if hasattr(foto_producto, "chunks"):
                campos_foto["foto_producto_archivo"] = foto_producto
            else:
                campos_foto["foto_producto"] = foto_producto
        modelo = ModeloRondaCotizacion.objects.create(
            id_item_id=id_item,
            numero_ronda=numero_ronda,
            precio_unitario_rmb=precio_unitario_rmb,
            disponibilidad=disponibilidad,
            comentario_agente=comentario_agente,
            via_respuesta=_a_enum(via_respuesta, ViaRespuestaCotizacion).value,
            # La clave foránea se llama `id_proveedor`, así que Django espera el sufijo
            # `_id`. Escribir `proveedor_id=` sería un argumento desconocido y el
            # `create()` fallaría al construir el modelo.
            id_proveedor_id=proveedor_id,
            proveedor_texto=proveedor_texto,
            **campos_foto,
            fecha_respuesta=fecha_respuesta or date.today(),
            decision=_a_enum(decision, DecisionRonda).value,
        )
        return _entidad_ronda(modelo)

    def obtener_ronda(self, id_ronda):
        modelo = ModeloRondaCotizacion.objects.filter(id_ronda=id_ronda).first()
        return _entidad_ronda(modelo) if modelo else None

    def listar_rondas(self, id_item):
        return [
            _entidad_ronda(m)
            for m in ModeloRondaCotizacion.objects
            .filter(id_item_id=id_item)
            .order_by("numero_ronda")
        ]

    def actualizar_ronda(self, id_ronda, **campos):
        modelo = ModeloRondaCotizacion.objects.get(id_ronda=id_ronda)
        for campo, valor in campos.items():
            if valor is not None:
                setattr(modelo, campo, valor)
        modelo.save()
        return _entidad_ronda(modelo)

    def ultima_ronda_pendiente(self, id_item):
        """
        Última ronda registrada del ítem, sin filtrar por decisión.

        Se llama "pendiente" por el uso que le da el servicio —la que se va a
        decidir— pero el método NO filtra: trae la última exista o no. Si la dueña ya
        rechazó una ronda, la que tiene que aparecer en pantalla es esa rechazada con
        su motivo, no una anterior que quizá nunca vio.
        """
        modelo = (
            ModeloRondaCotizacion.objects
            .filter(id_item_id=id_item)
            .order_by("-numero_ronda")
            .first()
        )
        return _entidad_ronda(modelo) if modelo else None


# ─── Envíos y tokens ──────────────────────────────────────────────────────────

def _entidad_envio(modelo: ModeloEnvioSolicitudCotizacion) -> EnvioSolicitudCotizacionEntidad:
    return EnvioSolicitudCotizacionEntidad(
        id_envio=modelo.id_envio,
        solicitud_id=modelo.id_solicitud_id,
        metodo=_a_enum(modelo.metodo, MetodoEnvio),
        fecha_envio=modelo.fecha_envio,
        pdf_url=modelo.pdf_url,
        token_formulario=modelo.token_formulario,
        estado_token=_a_enum(modelo.estado_token, EstadoTokenFormulario),
        fecha_expiracion=modelo.fecha_expiracion,
    )


class RepositorioEnvioCotizacion(IRepositorioEnvioCotizacion):

    def crear_envio(self, id_solicitud, metodo, token_formulario, pdf_url=None,
                    fecha_expiracion=None):
        modelo = ModeloEnvioSolicitudCotizacion.objects.create(
            id_solicitud_id=id_solicitud,
            metodo=_a_enum(metodo, MetodoEnvio).value,
            token_formulario=hashlib.sha256(token_formulario.encode("utf-8")).hexdigest(),
            pdf_url=pdf_url,
            fecha_expiracion=fecha_expiracion,
            estado_token=EstadoTokenFormulario.ACTIVO.value,
        )
        # El token original se devuelve una sola vez al caso de uso; la base de
        # datos conserva únicamente su huella.
        return replace(_entidad_envio(modelo), token_formulario=token_formulario)

    def obtener_envio_por_token(self, token, bloquear=False):
        consulta = ModeloEnvioSolicitudCotizacion.objects.filter(
            token_formulario=hashlib.sha256(token.encode("utf-8")).hexdigest()
        )
        if bloquear:
            consulta = consulta.select_for_update()
        modelo = consulta.first()
        return _entidad_envio(modelo) if modelo else None

    def actualizar_envio(self, id_envio, **campos):
        modelo = ModeloEnvioSolicitudCotizacion.objects.get(id_envio=id_envio)
        for campo, valor in campos.items():
            if valor is not None:
                setattr(modelo, campo, valor)
        modelo.save()
        return _entidad_envio(modelo)

    def invalidar_tokens_de_solicitud(self, id_solicitud):
        # No toca los tokens ya usados: siguen siendo "usados" para siempre. Cambiar
        # ese estado tiraría abajo la evidencia de que un enlace se consumió.
        return ModeloEnvioSolicitudCotizacion.objects.filter(
            id_solicitud_id=id_solicitud,
            estado_token=EstadoTokenFormulario.ACTIVO.value,
        ).update(estado_token=EstadoTokenFormulario.EXPIRADO.value)


# ─── Documentos e historial ───────────────────────────────────────────────────

class RepositorioConfirmacionCotizacion(IRepositorioConfirmacionCotizacion):

    @staticmethod
    def _a_dict(modelo):
        reemplazo = modelo.versiones_reemplazo.order_by("-version").first()
        return {
            "id_confirmacion": modelo.id_confirmacion,
            "id_pedido": modelo.id_pedido_id,
            "id_solicitud": modelo.id_solicitud_id,
            "numero": modelo.numero,
            "version": modelo.version,
            "estado": modelo.estado,
            "token_publico": modelo.token_publico,
            "fecha_expiracion": modelo.fecha_expiracion,
            "archivo_url": modelo.archivo_url,
            "contenido": modelo.contenido_snapshot,
            "reemplaza_id": modelo.reemplaza_id,
            "reemplazada_por_id": reemplazo.id_confirmacion if reemplazo else None,
            "nota_version": modelo.nota_version,
            "fecha_generacion": modelo.fecha_generacion,
            "fecha_envio": modelo.fecha_envio,
        }

    def siguiente_numero(self, id_pedido):
        ModeloPedido.objects.select_for_update().get(id_pedido=id_pedido)
        ultimo = (
            ModeloConfirmacionCotizacion.objects
            .filter(id_pedido_id=id_pedido)
            .aggregate(maximo=Max("numero"))["maximo"]
        )
        return (ultimo or 0) + 1

    def siguiente_version(self, id_solicitud):
        ModeloSolicitudCotizacion.objects.select_for_update().get(
            id_solicitud=id_solicitud
        )
        ultima = (
            ModeloConfirmacionCotizacion.objects
            .filter(id_solicitud_id=id_solicitud)
            .aggregate(maxima=Max("version"))["maxima"]
        )
        return (ultima or 0) + 1

    def crear(self, **campos):
        modelo = ModeloConfirmacionCotizacion.objects.create(
            id_pedido_id=campos["id_pedido"],
            id_solicitud_id=campos["id_solicitud"],
            numero=campos["numero"],
            version=campos["version"],
            estado=campos["estado"],
            token_publico=campos["token_publico"],
            fecha_expiracion=campos["fecha_expiracion"],
            archivo_url=campos["archivo_url"],
            contenido_snapshot=campos["contenido"],
            reemplaza_id=campos.get("reemplaza_id"),
            nota_version=campos.get("nota_version"),
            id_usuario_id=campos["usuario_id"],
        )
        return self._a_dict(modelo)

    def obtener(self, id_confirmacion):
        modelo = ModeloConfirmacionCotizacion.objects.filter(
            id_confirmacion=id_confirmacion
        ).first()
        return self._a_dict(modelo) if modelo else None

    def obtener_por_token(self, token):
        modelo = ModeloConfirmacionCotizacion.objects.filter(token_publico=token).first()
        return self._a_dict(modelo) if modelo else None

    def listar_por_solicitud(self, id_solicitud):
        return [
            self._a_dict(modelo)
            for modelo in ModeloConfirmacionCotizacion.objects.filter(
                id_solicitud_id=id_solicitud
            ).order_by("numero", "version")
        ]

    def actualizar(self, id_confirmacion, **campos):
        modelo = ModeloConfirmacionCotizacion.objects.get(id_confirmacion=id_confirmacion)
        for campo, valor in campos.items():
            if valor is not None:
                setattr(modelo, campo, valor)
        modelo.save()
        return self._a_dict(modelo)


class RepositorioDocumentoPedido(IRepositorioDocumentoPedido):

    def crear_documento(self, id_pedido, archivo_url):
        modelo = ModeloDocumentoPdfPedido.objects.create(
            id_pedido_id=id_pedido,
            archivo_url=archivo_url,
        )
        return DocumentoPdfPedidoEntidad(
            id_documento=modelo.id_documento,
            pedido_id=modelo.id_pedido_id,
            archivo_url=modelo.archivo_url,
            fecha_generacion=modelo.fecha_generacion,
        )

    def listar_documentos(self, id_pedido):
        return [
            DocumentoPdfPedidoEntidad(
                id_documento=m.id_documento,
                pedido_id=m.id_pedido_id,
                archivo_url=m.archivo_url,
                fecha_generacion=m.fecha_generacion,
            )
            for m in ModeloDocumentoPdfPedido.objects
            .filter(id_pedido_id=id_pedido)
            .order_by("-fecha_generacion")
        ]


class RepositorioHistorialPedido(IRepositorioHistorialPedido):

    def registrar(self, id_pedido, descripcion_cambio, origen_cambio, usuario_id):
        modelo = ModeloHistorialCambioPedido.objects.create(
            id_pedido_id=id_pedido,
            descripcion_cambio=descripcion_cambio,
            origen_cambio=_a_enum(origen_cambio, OrigenCambio).value,
            id_usuario_id=usuario_id,
        )
        return HistorialCambioPedidoEntidad(
            id_cambio=modelo.id_cambio,
            pedido_id=modelo.id_pedido_id,
            descripcion_cambio=modelo.descripcion_cambio,
            origen_cambio=_a_enum(modelo.origen_cambio, OrigenCambio),
            usuario_id=modelo.id_usuario_id,
            fecha_cambio=modelo.fecha_cambio,
        )

    def listar(self, id_pedido):
        return [
            HistorialCambioPedidoEntidad(
                id_cambio=m.id_cambio,
                pedido_id=m.id_pedido_id,
                descripcion_cambio=m.descripcion_cambio,
                origen_cambio=_a_enum(m.origen_cambio, OrigenCambio),
                usuario_id=m.id_usuario_id,
                fecha_cambio=m.fecha_cambio,
            )
            for m in ModeloHistorialCambioPedido.objects
            .filter(id_pedido_id=id_pedido)
            .order_by("-fecha_cambio")
        ]
