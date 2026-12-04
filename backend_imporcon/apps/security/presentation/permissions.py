"""
Clases de permisos personalizadas para el módulo de seguridad.

Se usan en las vistas para controlar el acceso según el rol del usuario.
"""

import jwt
from rest_framework.permissions import BasePermission
from django.conf import settings
from apps.security.domain.constants import NombreRol


MENSAJE_PERMISO_DENEGADO = "No tiene permisos para realizar esta acción."


def _obtener_payload(request) -> dict:
    """Decodifica el access token del header Authorization."""
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return {}
    token = auth.split(" ", 1)[1]
    try:
        payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=["HS256"])
        if payload.get("tipo") != "access":
            return {}
        return payload
    except jwt.InvalidTokenError:
        return {}


class EstaAutenticado(BasePermission):
    """El usuario debe tener un access token válido."""

    message = "Se requiere autenticación."

    def has_permission(self, request, view):
        payload = _obtener_payload(request)
        if not payload:
            return False
        request.usuario_payload = payload
        return True


class EsAdministrador(BasePermission):
    """Solo usuarios con rol ADMINISTRADOR pueden acceder."""

    message = MENSAJE_PERMISO_DENEGADO

    def has_permission(self, request, view):
        payload = _obtener_payload(request)
        if not payload:
            return False
        request.usuario_payload = payload
        return payload.get("nombre_rol") == NombreRol.ADMINISTRADOR.value


class EsEncargado(BasePermission):
    """Permite el acceso a los roles operativos de la empresa."""

    message = MENSAJE_PERMISO_DENEGADO

    def has_permission(self, request, view):
        payload = _obtener_payload(request)
        if not payload:
            return False
        request.usuario_payload = payload
        return payload.get("nombre_rol") in {
            NombreRol.ENCARGADO.value,
            NombreRol.AUXILIAR.value,
        }


class EsAdministradorOPropietario(BasePermission):
    """
    El Administrador puede acceder a cualquier recurso.
    El usuario autenticado puede acceder solo a su propio recurso.
    """

    message = MENSAJE_PERMISO_DENEGADO

    def has_permission(self, request, view):
        payload = _obtener_payload(request)
        if not payload:
            return False
        request.usuario_payload = payload
        return True

    def has_object_permission(self, request, view, obj):
        payload = getattr(request, "usuario_payload", {})
        if payload.get("nombre_rol") == NombreRol.ADMINISTRADOR.value:
            return True
        # El usuario solo puede acceder a su propio objeto
        id_usuario = payload.get("id_usuario")
        obj_id = getattr(obj, "id_usuario", None) or getattr(obj, "pk", None)
        return id_usuario and id_usuario == obj_id
