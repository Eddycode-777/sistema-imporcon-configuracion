from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Optional


@dataclass
class ClienteEntidad:
    id_cliente: Optional[int]
    nombre_completo: str
    nombre_negocio: str = ""
    ci: str = ""
    ci_normalizada: Optional[str] = None
    telefono: str = ""
    correo: str = ""
    referencia_nombre: str = ""
    referencia_telefono: str = ""
    referencia_relacion: str = ""
    clasificacion: str = "nuevo"
    estado_credito: str = "suspendido"
    limite_creditos_activos: int = 2
    limite_credito_bs: Decimal = Decimal("5000.00")
    observaciones: str = ""
    activo: bool = True
    creado_por_id: Optional[int] = None
    actualizado_por_id: Optional[int] = None
    fecha_creacion: Optional[datetime] = None
    fecha_actualizacion: Optional[datetime] = None


@dataclass
class DescuentoClasificacionEntidad:
    clasificacion: str
    porcentaje: Decimal
    actualizado_por_id: Optional[int] = None
    fecha_actualizacion: Optional[datetime] = None
