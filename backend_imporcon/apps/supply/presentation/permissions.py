"""
Permisos del módulo de Abastecimiento e Importaciones.

La autenticación y los permisos por rol se validan en backend, nunca solo ocultando
opciones en Angular. El dominio valida por separado si el estado actual del pedido
permite la operación solicitada.

La distinción importa: un 403 significa "no tenés permisos" y un 409 del dominio
significa "no podés hacer esto AHORA". Son mensajes distintos para problemas distintos,
y confundirlos hace que la dueña busque permisos que ya tiene.
"""

from rest_framework.permissions import BasePermission

from apps.security.presentation.permissions import (
    EsAdministrador,
    EsAdministradorOPropietario,
    EsEncargado,
    EstaAutenticado,
    MENSAJE_PERMISO_DENEGADO,
)
from apps.security.domain.constants import NombreRol


def obtener_id_usuario(request) -> int:
    """
    Devuelve el id del usuario autenticado, o `None` si no hay sesión.

    Se usa para el historial de cambios del pedido. No se inventa un id "para no
    fallar": `historial_cambio_pedido.usuario_id` es obligatorio y el registro de un
    cambio sin autor no serviría para nada, así que las vistas que lo llaman exigen
    sesión.
    """
    payload = getattr(request, "usuario_payload", None) or {}
    return payload.get("id_usuario")


class SupplyAdministrador(EsAdministrador):
    """Solo el Administrador del sistema."""


class SupplyAutenticado(SupplyAdministrador):
    """Alias legado: las funciones de compra son exclusivas del Administrador.

    Se conserva el nombre para no alterar de golpe todas las vistas existentes. Ya
    no significa "cualquier usuario autenticado". La recepción operativa utiliza
    una clase explícita diferente.
    """


class SupplyRecepcionOperativa(EstaAutenticado):
    """Administrador o Encargado: conteo e incidencias antes de finalizar."""

    message = MENSAJE_PERMISO_DENEGADO

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        return request.usuario_payload.get("nombre_rol") in {
            NombreRol.ADMINISTRADOR.value,
            NombreRol.ENCARGADO.value,
        }


class SupplyEncargado(EsEncargado):
    """Solo el Encargado."""


class SupplyAdministradorOPropietario(EsAdministradorOPropietario):
    """Administrador o dueño del recurso."""


class EsAgenteExterno(BasePermission):
    """
    Marca las vistas públicas del formulario de cotización.

    Existe como permiso explícito y no como `AllowAny` suelto para que quede
    documentado en la vista que el endpoint NO requiere sesión a propósito. El agente
    no tiene usuario y no va a tener uno: su única autorización es el token de un solo
    uso, que valida el servicio.

    No se pone `IsAuthenticated` por defecto porque
    `DEFAULT_PERMISSION_CLASSES` lo exige; hay que sobreescribirlo.
    """

    message = "Este enlace no requiere autenticación: se accede con el token."

    def has_permission(self, request, view):
        return True
