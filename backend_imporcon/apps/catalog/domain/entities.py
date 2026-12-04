"""Entidades puras del dominio de Catálogo (P1 y P2)."""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Optional


@dataclass
class CategoriaEntidad:
    id_categoria: Optional[int]
    nombre: str
    categoria_padre_id: Optional[int] = None
    categoria_padre_nombre: Optional[str] = None
    activa: bool = True
    fecha_creacion: Optional[datetime] = None


@dataclass
class PresentacionEntidad:
    id_presentacion: Optional[int]
    producto_id: int
    nombre: str
    presentacion_contenida_id: Optional[int] = None
    presentacion_contenida_nombre: Optional[str] = None
    cantidad_contenida: int = 1
    precio_lista_bs: Optional[Decimal] = None
    activa: bool = True
    fecha_creacion: Optional[datetime] = None
    fecha_actualizacion: Optional[datetime] = None
    codigo_vigente: Optional["CodigoPresentacionEntidad"] = None

    @property
    def es_base(self) -> bool:
        return self.presentacion_contenida_id is None


@dataclass
class GtinAutorizadoEntidad:
    id_gtin: Optional[int]
    valor: str
    estado: str
    procedencia: str
    referencia: str
    usuario_id: int
    codigo_asignado_id: Optional[int] = None
    presentacion_id: Optional[int] = None
    producto_nombre: str = ""
    presentacion_nombre: str = ""
    fecha_registro: Optional[datetime] = None
    fecha_asignacion: Optional[datetime] = None


@dataclass
class FotoProductoEntidad:
    id_foto: Optional[int]
    producto_id: int
    archivo_url: str
    es_principal: bool = False
    orden: int = 0


@dataclass
class ProductoEntidad:
    id_producto: Optional[int]
    codigo_interno: str
    nombre: str
    categoria_id: int
    categoria_nombre: Optional[str] = None
    categoria_padre_id: Optional[int] = None
    categoria_padre_nombre: Optional[str] = None
    familia_predictiva_id: Optional[int] = None
    familia_predictiva_codigo: Optional[str] = None
    familia_predictiva_nombre: Optional[str] = None
    descripcion: str = ""
    activo: bool = True
    fecha_creacion: Optional[datetime] = None
    fecha_actualizacion: Optional[datetime] = None
    etiquetas: list[str] = field(default_factory=list)
    presentaciones: list[PresentacionEntidad] = field(default_factory=list)
    fotos: list[FotoProductoEntidad] = field(default_factory=list)


@dataclass
class CodigoPresentacionEntidad:
    id_codigo: Optional[int]
    presentacion_id: int
    valor: str
    simbologia: str
    origen: str
    estado: str
    usuario_id: int
    fecha_creacion: Optional[datetime] = None
    fecha_primera_emision: Optional[datetime] = None
    fecha_retiro: Optional[datetime] = None
    usuario_retiro_id: Optional[int] = None
    motivo_retiro: str = ""
    producto_id: Optional[int] = None
    producto_codigo_interno: str = ""
    producto_nombre: str = ""
    producto_activo: bool = True
    presentacion_nombre: str = ""
    presentacion_activa: bool = True

    @property
    def emitido(self) -> bool:
        return self.fecha_primera_emision is not None


@dataclass
class EmisionEtiquetaEntidad:
    id_emision: Optional[int]
    codigo_id: int
    accion: str
    formato: str
    copias: int
    usuario_id: int
    fecha: Optional[datetime] = None


@dataclass
class IdentificacionCatalogoEntidad:
    producto_id: int
    producto_codigo_interno: str
    producto_nombre: str
    producto_activo: bool
    categoria_nombre: str
    presentacion: PresentacionEntidad
