from apps.security.domain.constants import NombreRol
from apps.security.presentation.permissions import (
    EsAdministrador,
    EstaAutenticado,
    MENSAJE_PERMISO_DENEGADO,
)


class InventarioAutenticado(EstaAutenticado):
    """Acceso directo al inventario para Administradora y Encargado."""

    message = MENSAJE_PERMISO_DENEGADO

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        return request.usuario_payload.get("nombre_rol") in {
            NombreRol.ADMINISTRADOR.value,
            NombreRol.ENCARGADO.value,
        }


class InventarioReportar(InventarioAutenticado):
    """Permite reportar una observación, pero no confirmar su impacto."""

    pass


class InventarioAdministrador(EsAdministrador):
    pass
