from apps.security.domain.constants import NombreRol
from apps.security.presentation.permissions import (
    EsAdministrador,
    EstaAutenticado,
    MENSAJE_PERMISO_DENEGADO,
)


class PedidosAutenticado(EstaAutenticado):
    """Acceso temporal para cualquier sesión válida durante las pruebas del módulo."""

    message = MENSAJE_PERMISO_DENEGADO

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        return request.usuario_payload.get("nombre_rol") in {
            NombreRol.ADMINISTRADOR.value,
            NombreRol.ENCARGADO.value,
            NombreRol.AUXILIAR.value,
        }


class VentasConsulta(EstaAutenticado):
    """Información económica para Administrador y Encargado."""

    message = MENSAJE_PERMISO_DENEGADO

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        return request.usuario_payload.get("nombre_rol") in {
            NombreRol.ADMINISTRADOR.value,
            NombreRol.ENCARGADO.value,
        }


class VentasAdministrador(EsAdministrador):
    """Restringe la configuracion financiera de ventas al administrador."""

    pass

