"""
DTOs de entrada y salida — Pedido y líneas.

Un DTO es la forma de los datos que CRUZAN una frontera: no son entidades de
dominio ni modelos de Django. Existen para que la capa de presentación no dependa
de la forma interna de la base de datos.

La diferencia práctica que suele confundir: cambiar una columna en el modelo NO
debería romper el contrato con el frontend. Con DTOs, el servicio traduce.
"""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional


# ─── Agente y proveedor ───────────────────────────────────────────────────────

@dataclass
class CrearAgenteCompraDTO:
    nombre: str
    empresa: Optional[str] = None
    telefono_wechat: Optional[str] = None
    email: Optional[str] = None


@dataclass
class CrearProveedorDTO:
    codigo_tienda: str
    nombre: Optional[str] = None
    telefono: Optional[str] = None
    linea_producto: Optional[str] = None
    agente_compra_id: Optional[int] = None


# ─── Pedido ───────────────────────────────────────────────────────────────────

@dataclass
class CrearPedidoDTO:
    """
    Alta de pedido.

    Solo agente y nota de destino. No se pide proveedor ni producto: el spec (4.1)
    dice que el pedido puede guardarse con 0 productos y que no requiere proveedor
    ni para crearse ni para pasar a gestión.

    No lleva `estado`: el pedido SIEMPRE nace en `en_preparacion`. Permitir que quien
    llama elija el estado de nacimiento abriría la puerta a crear un pedido ya
    confirmado, que es justamente lo que el spec prohíbe.
    """

    agente_compra_id: int
    nota_destino: Optional[str] = None
    etiqueta_avance: Optional[str] = None
    origen: str = "manual"


@dataclass
class ActualizarPedidoDTO:
    """Edición de los datos del pedido, no de su estado."""

    nota_destino: Optional[str] = None
    etiqueta_avance: Optional[str] = None
    agente_compra_id: Optional[int] = None


# ─── Líneas ───────────────────────────────────────────────────────────────────

@dataclass
class CrearLineaDTO:
    """
    Alta de línea de pedido.

    `producto_id` y `descripcion_nueva` son ambos opcionales en la forma, pero el
    dominio exige al menos uno. Esa regla NO se repite acá: repetirla en el DTO
    duplicaría la validación en dos lugares y siempre habría uno desactualizado.
    """

    descripcion_nueva: Optional[str] = None
    producto_id: Optional[int] = None
    proveedor_id: Optional[int] = None
    proveedor_texto: Optional[str] = None
    indicaciones_compra: Optional[str] = None
    foto_planificacion: Optional[Any] = None
    cantidad: Decimal = Decimal("0")
    precio_unitario_rmb: Optional[Decimal] = None
    unidad_texto: Optional[str] = None


@dataclass
class ActualizarLineaDTO:
    """Edición directa de línea. Solo aplica en `en_preparacion`."""

    descripcion_nueva: Optional[str] = None
    producto_id: Optional[int] = None
    proveedor_id: Optional[int] = None
    proveedor_texto: Optional[str] = None
    indicaciones_compra: Optional[str] = None
    foto_planificacion: Optional[Any] = None
    eliminar_foto_planificacion: bool = False
    cantidad: Optional[Decimal] = None
    precio_unitario_rmb: Optional[Decimal] = None
    unidad_texto: Optional[str] = None


# ─── Registro de precios negociados en China ─────────────────────────────────

@dataclass
class RegistrarPrecioNegociadoDTO:
    """
    Precio real acordado en persona durante el viaje a China.

    Se usa dentro del paso «Pasar a gestión con el agente». Cada renglón dice qué
    línea es y, opcionalmente, el proveedor: el spec (4.4) dice que no se exige
    proveedor, y que si solo hay una referencia textual se conserva sin crear el
    proveedor automáticamente.
    """

    id_linea: int
    precio_unitario_rmb: Decimal
    proveedor_id: Optional[int] = None
    proveedor_texto: Optional[str] = None


@dataclass
class ResultadoPasoGestionDTO:
    """
    Resultado del paso a gestión con el agente.

    Devuelve los conteos para que la interfaz pueda confirmar qué pasó sin tener que
    volver a consultar: cuántas líneas quedaron como armado original y cuántas
    cotizaciones de registro directo se crearon.
    """

    pedido: "PedidoDTO"
    lineas_armado_original: int
    items_registro_directo: int
    url_pdf: Optional[str] = None


# ─── Salida ───────────────────────────────────────────────────────────────────

@dataclass
class AgenteCompraDTO:
    id_agente: int
    nombre: str
    empresa: Optional[str] = None
    telefono_wechat: Optional[str] = None
    email: Optional[str] = None


@dataclass
class ProveedorDTO:
    id_proveedor: int
    codigo_tienda: str
    nombre: Optional[str] = None
    telefono: Optional[str] = None
    linea_producto: Optional[str] = None
    agente_compra_id: Optional[int] = None


@dataclass
class LineaDTO:
    id_linea: int
    descripcion: str
    producto_id: Optional[int] = None
    proveedor_id: Optional[int] = None
    proveedor_texto: Optional[str] = None
    indicaciones_compra: Optional[str] = None
    foto_planificacion: Optional[str] = None
    cantidad: Decimal = Decimal("0")
    cantidad_pedida: Optional[Decimal] = None
    precio_unitario_rmb: Optional[Decimal] = None
    precio_fob_usd: Optional[Decimal] = None
    codigo_item_excel: Optional[str] = None
    cartones: Optional[Decimal] = None
    cbm_total: Optional[Decimal] = None
    estado_linea: str = "activa"
    estado_planificacion: str = "por_revisar"
    estado_cumplimiento: Optional[str] = None
    es_detalle_excel: bool = False
    estado_conciliacion: Optional[str] = None
    grupo_carton_id: Optional[int] = None
    unidad_texto: Optional[str] = None
    origenes_excel: List[Dict] = field(default_factory=list)
    agregada_post_gestion: bool = False
    requiere_revision: bool = False
    motivo_revision: Optional[str] = None
    estado_incorporacion: str = "aprobada"
    precio_referencia_rmb: Optional[Decimal] = None
    fecha_creacion: Optional[str] = None


@dataclass
class PedidoDTO:
    id_pedido: int
    numero_pedido: str
    estado: str
    agente_compra_id: int
    origen: str = "manual"
    nota_destino: Optional[str] = None
    etiqueta_avance: Optional[str] = None
    fecha_creacion: Optional[datetime] = None
    fecha_paso_gestion: Optional[datetime] = None
    fecha_excel_confirmado: Optional[datetime] = None
    total_productos: int = 0


@dataclass
class PedidoDetalleDTO:
    """
    Pedido con sus líneas y los datos que la pantalla de detalle necesita.

    Las agrupaciones separan el armado original de las incorporaciones posteriores.
    """

    pedido: PedidoDTO
    lineas: List[LineaDTO] = field(default_factory=list)
    armado_original: List[LineaDTO] = field(default_factory=list)
    agregadas_post_gestion: List[LineaDTO] = field(default_factory=list)
    detalles_excel: List[LineaDTO] = field(default_factory=list)
    detalles_embarcados: List[LineaDTO] = field(default_factory=list)
    detalles_en_bodega: List[LineaDTO] = field(default_factory=list)
    detalles_no_entregados: List[LineaDTO] = field(default_factory=list)
    hay_lineas_en_revision: bool = False
    total_rondas_pendientes: int = 0
