from dataclasses import dataclass
from datetime import date
from typing import Optional


@dataclass(frozen=True)
class FiltroVentasDTO:
    fecha_desde: Optional[date] = None
    fecha_hasta: Optional[date] = None
    q: str = ""
    condicion_pago: str = ""
    cliente_id: Optional[int] = None
    categoria_id: Optional[int] = None
    pagina: int = 1
    tamano: int = 20


@dataclass(frozen=True)
class FiltroInventarioDTO:
    vista: str = "existencias"
    fecha_desde: Optional[date] = None
    fecha_hasta: Optional[date] = None
    q: str = ""
    categoria_id: Optional[int] = None
    estado_stock: str = "todos"
    tipo_movimiento: str = ""
    direccion: str = ""
    pagina: int = 1
    tamano: int = 20


@dataclass(frozen=True)
class FiltroCobranzaDTO:
    q: str = ""
    estado: str = "todos"
    pagina: int = 1
    tamano: int = 20


@dataclass(frozen=True)
class FiltroAbastecimientoDTO:
    fecha_desde: Optional[date] = None
    fecha_hasta: Optional[date] = None
    q: str = ""
    estado: str = ""
    pagina: int = 1
    tamano: int = 20
