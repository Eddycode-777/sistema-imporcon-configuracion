"""DTOs de roles y permisos (RBAC)."""

from dataclasses import dataclass
from typing import List
from apps.security.domain.constants import NombreRol, TipoPermiso


@dataclass(frozen=True)
class PermisoDTO:
    """Representación de un permiso para respuestas de la API."""
    id_permiso: int
    nombre_permiso: str
    recurso: str
    tipo_permiso: str


@dataclass(frozen=True)
class RolDTO:
    """Representación de un rol con sus permisos asignados."""
    id_rol: int
    nombre_rol: str
    descripcion: str
    permisos: List[PermisoDTO]


@dataclass(frozen=True)
class AsignarPermisoDTO:
    """Datos para asignar un permiso a un rol."""
    id_rol: int
    id_permiso: int
    asignado_por_id: int


@dataclass(frozen=True)
class RevocarPermisoDTO:
    """Datos para revocar un permiso de un rol."""
    id_rol: int
    id_permiso: int
    revocado_por_id: int
