from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass(frozen=True)
class LineaPedidoDTO:
    producto_id: int
    presentacion_id: int
    cantidad: int


@dataclass(frozen=True)
class GuardarPedidoDTO:
    cliente_id: Optional[int]
    fecha_hora_entrega: Optional[datetime]
    observaciones: str = ""
    lineas: list[LineaPedidoDTO] = field(default_factory=list)
    preparador_ids: list[int] = field(default_factory=list)
    clave_idempotencia: str = ""


@dataclass(frozen=True)
class RegistrarPreparacionDTO:
    pedido_id: int
    usuario_id: int
    clave_idempotencia: str
    codigo: str = ""
    producto_id: Optional[int] = None
    presentacion_id: Optional[int] = None
    cantidad: int = 1


@dataclass(frozen=True)
class ReportarFaltanteDTO:
    pedido_id: int
    producto_id: int
    cantidad_base_faltante: int
    descripcion: str
    usuario_id: int


@dataclass(frozen=True)
class ResolverFaltanteDTO:
    incidencia_id: int
    detalle_id: Optional[int]
    nueva_cantidad_vigente: Optional[int]
    resolucion: str
    usuario_id: int

