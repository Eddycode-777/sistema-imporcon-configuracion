"""
DTOs de entrada y salida — Ciclo de cotización.

Mismo criterio que `pedido_dto.py`: los DTOs son la forma de los datos que cruzan
la frontera de la capa, no entidades de dominio ni modelos de Django.
"""

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any, List, Optional


# ─── Consulta informal de precio ──────────────────────────────────────────────

@dataclass
class RegistrarConsultaReferenciaDTO:
    """
    Precio de referencia pedido al agente por una vía informal.

    No lleva cantidad ni compromiso: es un dato informativo. Por eso el tipo se llama
    "consulta" y no "solicitud", y por eso no genera rondas ni ítems.
    """

    id_linea: int
    precio_referencia_rmb: Decimal
    disponible: bool = True
    nota: Optional[str] = None
    fecha_consulta: Optional[date] = None


# ─── Solicitudes ──────────────────────────────────────────────────────────────

@dataclass
class CrearSolicitudCotizacionDTO:
    """
    Apertura de una solicitud de cotización.

    Se crea vacía y se le agregan ítems. Permitir crearla ya con la lista de ítems
    obligaría a decidir el agrupamiento antes de ver qué se va a cotizar, que es
    justamente lo que la dueña todavía no sabe al empezar.
    """

    id_pedido: int


@dataclass
class RegistrarItemCotizacionDTO:
    """
    Alta de un ítem a cotizar sobre una línea existente.

    La línea SIEMPRE viene de antemano, incluso para producto nuevo o descripción
    provisional (sección 5 del spec): se crea la línea sin precio y después se cotiza
    esa línea.

    `cantidad_adicional` es un incremento, no el total, y solo aplica a
    `aumento_cantidad`. Mandarle el total haría que el agente ordenara producción de
    más.
    """

    id_linea: int
    tipo: str
    id_solicitud: Optional[int] = None
    cantidad_adicional: Optional[Decimal] = None


@dataclass
class CrearSolicitudConItemsDTO:
    """Apertura de solicitud con sus ítems en una sola operación."""

    id_pedido: int
    items: List[RegistrarItemCotizacionDTO] = field(default_factory=list)


@dataclass
class RegistrarCotizacionManualDTO:
    """Cotización ya acordada que la propietaria registra en una sola operación.

    ``cantidad`` es el total cuando se trata de un producto nuevo y el incremento
    cuando se vincula una línea existente. La diferencia queda expresada por
    ``tipo`` para evitar inferencias por nombre, que producirían duplicados o
    fusiones incorrectas.
    """

    id_pedido: int
    tipo: str
    cantidad: Decimal
    precio_unitario_rmb: Decimal
    unidad: str
    id_linea: Optional[int] = None
    descripcion_nueva: Optional[str] = None
    producto_id: Optional[int] = None
    proveedor_id: Optional[int] = None
    proveedor_texto: Optional[str] = None
    observacion: Optional[str] = None


# ─── Envío al agente ──────────────────────────────────────────────────────────

@dataclass
class EnviarSolicitudDTO:
    """
    Generación del acceso público a una solicitud.

    Se genera un token de un solo uso para construir el QR. El sistema no entrega el
    enlace por correo: la propietaria comparte el QR por su canal habitual.

    `id_items` es opcional a propósito: puede enviarse la solicitud completa o solo
    algunos ítems pendientes. Enviar la solicitud entera es lo normal, pero la
    dueña a veces prefiere mandar una parte si el agente tardó en responder el resto.
    """

    id_solicitud: int
    metodo: str = "link_manual"
    id_items: Optional[List[int]] = None
    horas_validez: int = 72


@dataclass
class ResultadoEnvioDTO:
    """Datos que la dueña necesita para hacérselo llegar al agente."""

    id_envio: int
    metodo: str
    token_formulario: str
    url_formulario: str
    fecha_expiracion: datetime
    cantidad_items: int
    correo_enviado: bool = False
    email_destino: Optional[str] = None


# ─── Respuesta del agente ─────────────────────────────────────────────────────

@dataclass
class RegistrarRespuestaItemDTO:
    """
    Respuesta del agente sobre UN ítem.

    Una respuesta por ítem y no por solicitud: el agente suele acertar en ocho ítems
    y fallar en dos, y mandar la respuesta completa de golpe obligaría a la dueña a
    repetir a mano lo que sí sirve.

    La falta de proveedor vinculado no impide registrar la respuesta. Si solo se
    conoce una referencia textual, se conserva en `proveedor_texto`.
    """

    id_item: int
    precio_unitario_rmb: Optional[Decimal] = None
    proveedor_id: Optional[int] = None
    proveedor_texto: Optional[str] = None
    foto_producto: Optional[Any] = None
    disponibilidad: str = "disponible"
    comentario_agente: Optional[str] = None
    via_respuesta: str = "formulario"
    fecha_respuesta: Optional[date] = None


@dataclass
class ResponderFormularioDTO:
    """
    Respuesta completa enviada por el agente desde el formulario público.

    El agente manda precio, proveedor y foto de cada ítem. El endpoint es público —
    no hay sesión ni la habrá— así que la única autorización es el token, y por eso
    el servicio tiene que invalidarlo al terminar.
    """

    token: str
    respuestas: List[RegistrarRespuestaItemDTO] = field(default_factory=list)


@dataclass
class DecidirItemDTO:
    """
    Decisión de la dueña sobre un ítem cotizado.

    `aprobar` decide, `rechazar` descarta la ronda. La decisión es siempre por ítem:
    aprobar en bloque convertiría un error de precio en un pedido entero equivocado.
    """

    id_item: int
    aprobar: bool
    motivo_rechazo: Optional[str] = None
    cantidad_final: Optional[Decimal] = None
    unidad: Optional[str] = None
    precio_unitario_rmb: Optional[Decimal] = None
    proveedor_id: Optional[int] = None
    proveedor_texto: Optional[str] = None
    observacion: Optional[str] = None


# ─── Salida ───────────────────────────────────────────────────────────────────

@dataclass
class RondaDTO:
    id_ronda: int
    numero_ronda: int
    precio_unitario_rmb: Optional[Decimal]
    decision: str = "pendiente"
    disponibilidad: str = "disponible"
    comentario_agente: Optional[str] = None
    proveedor_id: Optional[int] = None
    proveedor_texto: Optional[str] = None
    foto_producto: Optional[str] = None
    via_respuesta: str = "formulario"
    fecha_respuesta: Optional[date] = None


@dataclass
class ItemCotizacionDTO:
    id_item: int
    id_linea: int
    tipo: str
    estado_item: str = "pendiente"
    cantidad_adicional: Optional[Decimal] = None
    descripcion_linea: Optional[str] = None
    cantidad_linea: Optional[Decimal] = None
    precio_actual_linea: Optional[Decimal] = None
    rondas: List[RondaDTO] = field(default_factory=list)
    ultima_ronda: Optional[RondaDTO] = None
    cantidad_antes_aprobacion: Optional[Decimal] = None
    cantidad_despues_aprobacion: Optional[Decimal] = None
    precio_antes_aprobacion: Optional[Decimal] = None
    precio_despues_aprobacion: Optional[Decimal] = None
    motivo_rechazo: Optional[str] = None
    unidad_aprobada: Optional[str] = None
    proveedor_aprobado_texto: Optional[str] = None
    observacion_aprobacion: Optional[str] = None
    fecha_decision: Optional[datetime] = None


@dataclass
class ConfirmacionCotizacionDTO:
    id_confirmacion: int
    id_pedido: int
    id_solicitud: int
    numero: int
    version: int
    estado: str
    token_publico: str
    fecha_expiracion: datetime
    archivo_url: str
    fecha_generacion: Optional[datetime] = None
    fecha_envio: Optional[datetime] = None
    reemplaza_id: Optional[int] = None
    reemplazada_por_id: Optional[int] = None
    nota_version: Optional[str] = None
    contenido: dict = field(default_factory=dict)


@dataclass
class ResultadoCierreSolicitudDTO:
    solicitud: "SolicitudCotizacionDTO"
    confirmacion: Optional[ConfirmacionCotizacionDTO] = None
    mensaje: str = ""


@dataclass
class SolicitudCotizacionDTO:
    id_solicitud: int
    id_pedido: int
    estado: str
    fecha_creacion: Optional[date] = None
    items: List[ItemCotizacionDTO] = field(default_factory=list)
    total_items: int = 0
    items_pendientes: int = 0
    items_aprobados: int = 0
    items_rechazados: int = 0
    confirmaciones: List[ConfirmacionCotizacionDTO] = field(default_factory=list)


@dataclass
class ItemCotizacionFormularioDTO:
    """
    Ítem tal como lo ve el agente en el formulario público.

    Es una forma DISTINTA a propósito. El agente no necesita los estados internos,
    ni las rondas viejas, ni los identificadores de usuario: necesita qué producto
    es, cuánto quiere de más y cuál era el último precio de referencia conocido.
    Exponer el modelo completo en un endpoint público filtraría la estructura interna
    del pedido.
    """

    id_item: int
    descripcion: str
    tipo: str
    cantidad_actual: Optional[Decimal] = None
    cantidad_adicional: Optional[Decimal] = None
    precio_referencia_rmb: Optional[Decimal] = None


@dataclass
class FormularioCotizacionDTO:
    """Lo que el agente abre con su token de un solo uso."""

    id_solicitud: int
    numero_pedido: Optional[str] = None
    nota_destino: Optional[str] = None
    agente_nombre: Optional[str] = None
    fecha_expiracion: Optional[datetime] = None
    items: List[ItemCotizacionFormularioDTO] = field(default_factory=list)
