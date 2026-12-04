from dataclasses import dataclass
from decimal import Decimal
from typing import Optional


@dataclass
class ClienteDTO:
    nombre_completo: str
    nombre_negocio: str = ""
    ci: str = ""
    telefono: str = ""
    correo: str = ""
    referencia_nombre: str = ""
    referencia_telefono: str = ""
    referencia_relacion: str = ""
    clasificacion: str = "nuevo"
    observaciones: str = ""


@dataclass
class ActualizarClienteDTO:
    nombre_completo: Optional[str] = None
    nombre_negocio: Optional[str] = None
    ci: Optional[str] = None
    telefono: Optional[str] = None
    correo: Optional[str] = None
    referencia_nombre: Optional[str] = None
    referencia_telefono: Optional[str] = None
    referencia_relacion: Optional[str] = None
    clasificacion: Optional[str] = None
    observaciones: Optional[str] = None


@dataclass
class FiltroClientesDTO:
    texto: str = ""
    clasificacion: str = ""
    estado_credito: str = ""
    activo: Optional[bool] = True
    pagina: int = 1
    tamano: int = 12


@dataclass
class ActualizarDescuentosDTO:
    nuevo: Decimal
    fijo: Decimal
    version: str
