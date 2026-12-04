"""
Middleware de verificación de sesión.

En cada request autenticado, verifica que el usuario siga con
estado_usuario = ACTIVO en la base de datos.
Esto asegura que un token técnicamente válido no pueda seguir funcionando
si el usuario fue desactivado o bloqueado después de emitirlo.
"""

import hashlib
from django.http import JsonResponse
from apps.security.domain.exceptions import CuentaInactivaError, SesionRevocadaError
from core.audit_context import (
    crear_contexto_solicitud,
    establecer_contexto,
    restaurar_contexto,
)


def _obtener_token_de_cookie(request) -> str:
    """Extrae el refresh token de la cookie HttpOnly."""
    return request.COOKIES.get("refresh_token", "")


def _obtener_access_token(request) -> str:
    """Extrae el access token del header Authorization."""
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header.split(" ", 1)[1]
    return ""


class MiddlewareVerificacionSesion:
    """
    Middleware que verifica el estado del usuario en cada request.
    Solo aplica a rutas de la API que requieren autenticación.
    Las rutas públicas (login, activación, recuperación) se omiten.
    """

    # Rutas que no requieren verificación de sesión
    RUTAS_PUBLICAS = (
        "/api/security/auth/login/",
        "/api/security/auth/verificar-otp/",
        "/api/security/auth/refresh/",
        "/api/security/auth/recuperar-password/",
        "/api/security/auth/cambiar-password-recuperacion/",
        "/api/security/usuarios/activar-cuenta/",
        "/admin/",
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        token_contexto = establecer_contexto(crear_contexto_solicitud(request))
        try:
            # Solo verificar si hay un access token y no es ruta pública
            if not self._es_ruta_publica(request.path):
                access_token = _obtener_access_token(request)
                if access_token:
                    try:
                        self._verificar_usuario_activo(access_token)
                    except (CuentaInactivaError, SesionRevocadaError) as e:
                        return JsonResponse(
                            {"error": e.mensaje, "codigo": type(e).__name__},
                            status=e.codigo_http,
                        )
                    except Exception:
                        pass  # Si no se puede verificar, deja pasar (DRF lo manejará)

            return self.get_response(request)
        finally:
            restaurar_contexto(token_contexto)

    def _es_ruta_publica(self, path: str) -> bool:
        return any(path.startswith(ruta) for ruta in self.RUTAS_PUBLICAS)

    def _verificar_usuario_activo(self, access_token: str) -> None:
        """Decodifica el token y verifica que el usuario siga activo en BD."""
        try:
            import jwt
            from django.conf import settings
            from apps.security.domain.constants import EstadoUsuario
            from apps.security.infrastructure.models import ModeloUsuario

            payload = jwt.decode(
                access_token,
                settings.JWT_SECRET_KEY,
                algorithms=["HS256"],
            )
            id_usuario = payload.get("id_usuario")
            if id_usuario:
                usuario = ModeloUsuario.objects.filter(id_usuario=id_usuario).values(
                    "estado_usuario"
                ).first()
                if usuario and usuario["estado_usuario"] != EstadoUsuario.ACTIVO.value:
                    raise CuentaInactivaError()
        except (jwt.ExpiredSignatureError, jwt.InvalidTokenError):
            pass  # Token expirado/inválido → DRF lo manejará en la vista
