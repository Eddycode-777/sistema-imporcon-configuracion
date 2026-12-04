from apps.security.presentation.permissions import (
    EsAdministrador,
    EstaAutenticado,
    MENSAJE_PERMISO_DENEGADO,
)
from apps.security.domain.constants import NombreRol


class CatalogoAutenticado(EstaAutenticado):
    """Consulta directa del catálogo para Administradora y Encargado."""

    message = MENSAJE_PERMISO_DENEGADO

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        return request.usuario_payload.get("nombre_rol") in {
            NombreRol.ADMINISTRADOR.value,
            NombreRol.ENCARGADO.value,
        }


class CatalogoAdministrador(EsAdministrador):
    pass
