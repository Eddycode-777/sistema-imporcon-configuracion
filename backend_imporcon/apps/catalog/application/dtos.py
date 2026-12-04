from dataclasses import dataclass
from decimal import Decimal
from typing import List, Optional


@dataclass
class CategoriaDTO:
    nombre: str
    categoria_padre_id: Optional[int] = None
    activa: bool = True


@dataclass
class ActualizarCategoriaDTO:
    nombre: Optional[str] = None
    categoria_padre_id: Optional[int] = None
    cambiar_padre: bool = False
    activa: Optional[bool] = None


@dataclass
class ProductoDTO:
    nombre: str
    categoria_id: int
    presentacion_base: str = "pieza"
    descripcion: str = ""
    foto_principal_url: str = ""
    foto_principal_archivo: object = None
    precio_base_bs: Optional[Decimal] = None
    etiquetas: List[str] = None
    fotos_galeria: List[str] = None
    fotos_galeria_archivos: List[object] = None
    activo: bool = True
    cantidad_actual: Optional[int] = None
    usuario_id: Optional[int] = None
    familia_predictiva_id: Optional[int] = None


@dataclass
class ActualizarProductoDTO:
    nombre: Optional[str] = None
    categoria_id: Optional[int] = None
    descripcion: Optional[str] = None
    etiquetas: Optional[List[str]] = None
    activo: Optional[bool] = None
    foto_principal_archivo: object = None
    familia_predictiva_id: Optional[int] = None
    cambiar_familia_predictiva: bool = False
    usuario_id: Optional[int] = None


@dataclass
class PresentacionDTO:
    nombre: str
    presentacion_contenida_id: Optional[int] = None
    cantidad_contenida: Optional[int] = None
    precio_lista_bs: Optional[Decimal] = None
    activa: bool = True


@dataclass
class ActualizarPresentacionDTO:
    nombre: Optional[str] = None
    presentacion_contenida_id: Optional[int] = None
    cambiar_contenida: bool = False
    cantidad_contenida: Optional[int] = None
    precio_lista_bs: Optional[Decimal] = None
    cambiar_precio: bool = False
    activa: Optional[bool] = None


@dataclass
class CrearFotoProductoDTO:
    archivo_url: str
    es_principal: bool = False
    orden: int = 0


@dataclass
class AsignarEAN13DTO:
    presentacion_id: int
    gtin_id: int
    usuario_id: int


@dataclass
class RegistrarGtinsDTO:
    valores: List[str]
    referencia: str
    usuario_id: int


@dataclass
class CorregirCodigoDTO:
    codigo_id: int
    motivo: str
    usuario_id: int
    gtin_id: Optional[int] = None


@dataclass
class ItemEmisionDTO:
    codigo_id: int
    copias: int = 1


@dataclass
class EmitirEtiquetasDTO:
    items: List[ItemEmisionDTO]
    accion: str
    formato: str
    usuario_id: int
