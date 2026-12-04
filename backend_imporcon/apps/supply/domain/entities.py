"""
Entidades del dominio — Módulo de Abastecimiento e Importaciones.

Son dataclasses puras: no conocen Django, ni la base de datos, ni el request HTTP.
Esa separación es lo que permite probar las reglas del negocio sin levantar nada.

Cada entidad lleva el identificador de negocio (`id_pedido`, `id_linea`) y no el
nombre de la columna primaria de Django. El repositorio hace la traducción en las
dos direcciones, y así el dominio no queda atado a cómo se llamen las tablas.
"""

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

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


# ─── Catálogos base ───────────────────────────────────────────────────────────

@dataclass(frozen=True)
class AgenteCompraEntidad:
    """
    Intermediaria en China que sirve de nexo con los proveedores.

    No es un proveedor:cotiza, coordina y responde. Por eso es una entidad aparte y
    no un campo de texto dentro de `pedido`.
    """

    id_agente: int
    nombre: str
    empresa: Optional[str] = None
    telefono_wechat: Optional[str] = None
    email: Optional[str] = None
    fecha_registro: Optional[date] = None


@dataclass(frozen=True)
class ProveedorEntidad:
    """
    Tienda en China de la que se compran los productos.

    `codigo_tienda` es el identificador que la dueña usa en China ("Shop N°"), y lo
    reconoce antes que el nombre. El alta es siempre manual: no se crea un proveedor
    al importar un Excel aunque el archivo traiga un nombre de tienda desconocido,
    porque un alta automática sin teléfono ni producto asociado no sirve para
    reorderar después.
    """

    id_proveedor: int
    codigo_tienda: str
    nombre: Optional[str] = None
    telefono: Optional[str] = None
    linea_producto: Optional[str] = None
    agente_compra_id: Optional[int] = None
    fecha_registro: Optional[date] = None


# ─── Pedido ───────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class PedidoEntidad:
    """
    Un pedido en preparación para un viaje a China.

    `numero_pedido` no lo elige la dueña: lo genera el sistema al crear el registro,
    porque un número manual se repite y un pedido sin número no se puede citar en
    una conversación con el agente.

    `fecha_limite_modificacion` es `fecha_paso_gestion + 48 horas`. Es lo único que
    la ventana acota: la anulación del armado original. Las operaciones de
    cotización no las limita, y esa distinción es el motivo de que el campo viva en
    la tabla en vez de calcularse cada vez.
    """

    id_pedido: int
    numero_pedido: str
    agente_compra_id: int
    nota_destino: Optional[str] = None
    etiqueta_avance: Optional[EtiquetaAvance] = None
    estado: EstadoPedido = EstadoPedido.EN_PREPARACION
    origen: str = "manual"
    fecha_creacion: Optional[datetime] = None
    fecha_paso_gestion: Optional[datetime] = None
    fecha_excel_confirmado: Optional[datetime] = None
    total_productos: int = 0

    def esta_en_preparacion(self) -> bool:
        return self.estado == EstadoPedido.EN_PREPARACION

    def esta_en_gestion(self) -> bool:
        return self.estado == EstadoPedido.EN_GESTION_CON_AGENTE

    def esta_cerrado(self) -> bool:
        """`confirmado` o `cancelado`: ya no admite preparación ni cotización."""
        return self.estado in (EstadoPedido.CONFIRMADO, EstadoPedido.CANCELADO)


@dataclass(frozen=True)
class LineaPedidoEntidad:
    """
    Un producto dentro de un pedido.

    Puede ser un producto ya identificado del catálogo o una descripción
    provisional. Eso explica por qué `descripcion_nueva` es obligatoria cuando
    `producto_id` es nulo, y por qué no se exige ninguno de los dos: una necesidad
    general ("decoración de mesa") se anota ahora y se desglosa en productos
    concretos más adelante.

    `agregada_post_gestion` es lo que permite mostrar el armado original aparte de
    lo agregado después, que es la distinción que la dueña necesita comunicarle al
    agente: "esto es lo nuevo".
    """

    id_linea: int
    pedido_id: int
    producto_id: Optional[int] = None
    descripcion_nueva: Optional[str] = None
    proveedor_id: Optional[int] = None
    proveedor_texto: Optional[str] = None
    indicaciones_compra: Optional[str] = None
    foto_planificacion: Optional[str] = None
    cantidad: Decimal = Decimal("0")
    cantidad_pedida: Optional[Decimal] = None
    precio_unitario_rmb: Optional[Decimal] = None
    precio_fob_usd: Optional[Decimal] = None
    codigo_item_excel: Optional[str] = None
    grupo_carton_id: Optional[int] = None
    cartones: Optional[Decimal] = None
    cbm_total: Optional[Decimal] = None
    estado_cumplimiento: Optional[EstadoCumplimiento] = None
    es_detalle_excel: bool = False
    estado_conciliacion: Optional[DecisionConciliacion] = None
    unidad_texto: Optional[str] = None
    estado_linea: EstadoLinea = EstadoLinea.ACTIVA
    estado_planificacion: EstadoPlanificacionLinea = EstadoPlanificacionLinea.POR_REVISAR
    agregada_post_gestion: bool = False
    requiere_revision: bool = False
    motivo_revision: Optional[str] = None
    estado_incorporacion: str = "aprobada"
    fecha_creacion: Optional[date] = None

    def esta_anulada(self) -> bool:
        return self.estado_linea == EstadoLinea.ANULADA

    def es_del_armado_original(self) -> bool:
        """Línea creada antes de pasar a gestión con el agente."""
        return not self.agregada_post_gestion

    def tiene_descripcion_valida(self) -> bool:
        """O tiene producto identificado, o tiene descripción. Nunca ambas vacías."""
        return self.producto_id is not None or bool((self.descripcion_nueva or "").strip())


# ─── Consulta informal de precio ──────────────────────────────────────────────

@dataclass(frozen=True)
class ConsultaPrecioReferenciaEntidad:
    """
    Precio orientativo pedido al agente fuera del ciclo formal.

    Separate de la cotización a propósito: no genera rondas, ni espera aprobación,
    ni compromete nada. Si fuera parte del ciclo formal, cada consulta por WeChat
    obligaría a montar un formulario PDF.
    """

    id_consulta: Optional[int]
    linea_pedido_id: int
    agente_compra_id: int
    precio_referencia_rmb: Decimal
    disponible: bool
    nota: Optional[str] = None
    fecha_consulta: Optional[date] = None


# ─── Ciclo formal de cotización ───────────────────────────────────────────────

@dataclass(frozen=True)
class SolicitudCotizacionEntidad:
    """
    Agrupación de uno o varios ítems enviados al agente.

    Nace siempre desde un pedido: no existe cotización huérfana, porque lo que se
    cotiza es una línea de un pedido y sin esa referencia no se sabe a qué aplicar
    la respuesta.
    """

    id_solicitud: Optional[int]
    pedido_id: int
    agente_compra_id: int
    estado: EstadoSolicitud = EstadoSolicitud.BORRADOR
    fecha_creacion: Optional[date] = None

    def esta_cerrada(self) -> bool:
        return self.estado == EstadoSolicitud.CERRADA


@dataclass(frozen=True)
class ItemCotizacionEntidad:
    """
    Un ítem a cotizar dentro de una solicitud.

    `solicitud_id` es nulo a propósito. El paso a gestión con el agente genera
    ítems `registro_directo` sin solicitud: el precio ya se cerró en persona y no
    hay nada que enviar. Obligar a crear una solicitud para registrar un hecho ya
    consumado sería burocracia, no trazabilidad.

    `cantidad_adicional` es un incremento, no el total. El agente necesita saber
    cuánto más producir; si se le mandara el total, ordenaría producción de más.
    """

    id_item: Optional[int]
    solicitud_id: Optional[int]
    linea_pedido_id: int
    tipo: TipoItemCotizacion
    cantidad_adicional: Optional[Decimal] = None
    estado_item: EstadoItemCotizacion = EstadoItemCotizacion.PENDIENTE
    cantidad_antes_aprobacion: Optional[Decimal] = None
    cantidad_despues_aprobacion: Optional[Decimal] = None
    precio_antes_aprobacion: Optional[Decimal] = None
    precio_despues_aprobacion: Optional[Decimal] = None
    motivo_rechazo: Optional[str] = None
    unidad_aprobada: Optional[str] = None
    proveedor_aprobado_texto: Optional[str] = None
    observacion_aprobacion: Optional[str] = None
    fecha_decision: Optional[datetime] = None

    def es_aumento_cantidad(self) -> bool:
        return self.tipo == TipoItemCotizacion.AUMENTO_CANTIDAD

    def es_registro_directo(self) -> bool:
        """Precio ya cerrado en China: no espera respuesta de nadie."""
        return self.tipo == TipoItemCotizacion.REGISTRO_DIRECTO

    def esta_pendiente(self) -> bool:
        return self.estado_item == EstadoItemCotizacion.PENDIENTE


@dataclass(frozen=True)
class RondaCotizacionEntidad:
    """
    Respuesta del agente sobre un ítem, con su fecha.

    Nunca se sobrescribe una ronda anterior. Si el precio se recotiza y cambia, lo
    que hay que saber después es cuánto valía antes y cuándo se supo: ese es el
    historial de precios en el tiempo, y se pierde con un UPDATE.
    """

    id_ronda: Optional[int]
    item_id: int
    numero_ronda: int
    proveedor_id: Optional[int] = None
    proveedor_texto: Optional[str] = None
    precio_unitario_rmb: Optional[Decimal] = None
    disponibilidad: str = "disponible"
    comentario_agente: Optional[str] = None
    foto_producto: Optional[str] = None
    via_respuesta: ViaRespuestaCotizacion = ViaRespuestaCotizacion.FORMULARIO
    fecha_respuesta: Optional[date] = None
    decision: DecisionRonda = DecisionRonda.PENDIENTE

    def esta_pendiente(self) -> bool:
        return self.decision == DecisionRonda.PENDIENTE


@dataclass(frozen=True)
class EnvioSolicitudCotizacionEntidad:
    """
    Registro de un envío al agente, con su token de un solo uso.

    La base conserva la huella SHA-256 del token y sus fechas de vigencia. El valor
    original solo se devuelve al crearlo para construir el enlace público; así una
    lectura accidental de la tabla no permite reutilizar enlaces activos.
    """

    id_envio: Optional[int]
    solicitud_id: int
    metodo: MetodoEnvio = MetodoEnvio.LINK_MANUAL
    fecha_envio: Optional[datetime] = None
    pdf_url: Optional[str] = None
    token_formulario: Optional[str] = None
    estado_token: EstadoTokenFormulario = EstadoTokenFormulario.ACTIVO
    fecha_expiracion: Optional[datetime] = None

    def esta_expirado(self, ahora: datetime) -> bool:
        """
        El token venció si pasó el plazo.

        Se comprueba la fecha y no solo el estado, porque el paso de ACTIVO a
        EXPIRADO tiene que ocurrir aunque nadie abra la página: si el estado
        quedara en ACTIVO para siempre, un enlace de tres días atrás seguiría
        funcionando.
        """
        if self.estado_token == EstadoTokenFormulario.USADO:
            return True
        if self.fecha_expiracion is None:
            return False
        return ahora >= self.fecha_expiracion

    def es_utilizable(self, ahora: datetime) -> bool:
        return (
            self.estado_token == EstadoTokenFormulario.ACTIVO
            and not self.esta_expirado(ahora)
        )


# ─── Documentos e historial ───────────────────────────────────────────────────

@dataclass(frozen=True)
class DocumentoPdfPedidoEntidad:
    """
    PDF formal del pedido, generado al pasar a gestión con el agente.

    Se conserva cada versión aunque el archivo sea el mismo. El PDF es lo que se
    lleva a las gestiones posteriores y el agente puede haber reaccionado a una
    versión anterior: sin el historial no se puede probar qué se le mostró.
    """

    id_documento: Optional[int]
    pedido_id: int
    archivo_url: str
    fecha_generacion: Optional[datetime] = None


@dataclass(frozen=True)
class HistorialCambioPedidoEntidad:
    """
    Rastro de un cambio con impacto en precio o cantidad.

    `origen_cambio` es lo que permite responder "¿esto cambió por la ventana de 48
    horas o por una cotización posterior?", que es la primera pregunta que hace
    cualquiera que revise el pedido más tarde.
    """

    id_cambio: Optional[int]
    pedido_id: int
    descripcion_cambio: str
    origen_cambio: OrigenCambio
    usuario_id: Optional[int] = None
    fecha_cambio: Optional[datetime] = None


# ─── Agregados de lectura ─────────────────────────────────────────────────────

@dataclass(frozen=True)
class PedidoConLineasEntidad:
    """
    Pedido y sus líneas, para las pantallas de detalle.

    Existe como agregado y no se reconstruye en la capa de aplicación porque siempre
    se necesitan juntos: la pantalla de detalle muestra líneas, y la de preparación
    muestra líneas. Pedirlas por separado obligaría a dos viajes a la base de datos
    para pintar una vista.
    """

    pedido: PedidoEntidad
    lineas: List[LineaPedidoEntidad] = field(default_factory=list)

    @property
    def lineas_activas(self) -> List[LineaPedidoEntidad]:
        return [linea for linea in self.lineas if not linea.esta_anulada()]

    @property
    def armado_original(self) -> List[LineaPedidoEntidad]:
        return [l for l in self.lineas_activas if l.es_del_armado_original()]

    @property
    def agregadas_post_gestion(self) -> List[LineaPedidoEntidad]:
        return [l for l in self.lineas_activas if not l.es_del_armado_original()]

    @property
    def hay_lineas_en_revision(self) -> bool:
        return any(
            linea.estado_planificacion == EstadoPlanificacionLinea.POR_REVISAR
            for linea in self.lineas_activas
        )


@dataclass(frozen=True)
class SolicitudConItemsEntidad:
    """Solicitud con sus ítems y las rondas de cada uno."""

    solicitud: SolicitudCotizacionEntidad
    items: List[ItemCotizacionEntidad] = field(default_factory=list)
    rondas_por_item: dict = field(default_factory=dict)
    lineas_por_id: dict = field(default_factory=dict)

    @property
    def items_pendientes(self) -> List[ItemCotizacionEntidad]:
        return [item for item in self.items if item.esta_pendiente()]
