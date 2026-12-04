"""Generación y validación de tokens JWT personalizados."""

import jwt
from datetime import datetime, timezone, timedelta
from django.conf import settings
from apps.security.application.interfaces import IGeneradorJWT
from apps.security.domain.exceptions import TokenInvalidoError


class ManejadorJWT(IGeneradorJWT):
    """
    Genera y valida tokens JWT para access y refresh tokens.
    Usa PyJWT con algoritmo HS256 y clave secreta propia (JWT_SECRET_KEY).
    """

    ALGORITMO = "HS256"

    def __init__(self):
        self._clave = settings.JWT_SECRET_KEY
        self._expiracion_access_min = settings.JWT_ACCESS_TOKEN_EXPIRY_MINUTES
        self._expiracion_refresh_dias = settings.JWT_REFRESH_TOKEN_EXPIRY_DAYS
        self._expiracion_refresh_recordarme_dias = settings.JWT_REFRESH_TOKEN_EXPIRY_DAYS_RECORDARME

    def generar_access_token(self, payload: dict, expiracion_min: int = None) -> str:
        """Genera un access token de corta duración."""
        ahora = datetime.now(timezone.utc)
        datos = {
            **payload,
            "tipo": "access",
            "iat": ahora,
            "exp": ahora + timedelta(
                minutes=expiracion_min or self._expiracion_access_min
            ),
        }
        return jwt.encode(datos, self._clave, algorithm=self.ALGORITMO)

    def generar_refresh_token(
        self, payload: dict, recordarme: bool = False, expiracion_dias: int = None
    ) -> str:
        """
        Genera un refresh token de mayor duración.
        Si recordarme=True, extiende la duración según la política de seguridad.
        """
        ahora = datetime.now(timezone.utc)
        dias = expiracion_dias or (
            self._expiracion_refresh_recordarme_dias
            if recordarme
            else self._expiracion_refresh_dias
        )
        datos = {
            **payload,
            "tipo": "refresh",
            "iat": ahora,
            "exp": ahora + timedelta(days=dias),
        }
        return jwt.encode(datos, self._clave, algorithm=self.ALGORITMO)

    def validar_token(self, token: str) -> dict:
        """
        Valida la firma y expiración del token.
        Retorna el payload si es válido.
        Lanza TokenInvalidoError si no lo es.
        """
        try:
            return jwt.decode(token, self._clave, algorithms=[self.ALGORITMO])
        except jwt.ExpiredSignatureError:
            raise TokenInvalidoError("El token ha expirado.")
        except jwt.InvalidTokenError:
            raise TokenInvalidoError()

    def obtener_expiracion_access(self, expiracion_min: int = None) -> int:
        """Retorna la duración del access token en segundos."""
        return (expiracion_min or self._expiracion_access_min) * 60

    def obtener_expiracion_refresh(
        self, recordarme: bool = False, expiracion_dias: int = None
    ) -> int:
        """Retorna la duración del refresh token en segundos."""
        dias = expiracion_dias or (
            self._expiracion_refresh_recordarme_dias
            if recordarme
            else self._expiracion_refresh_dias
        )
        return dias * 24 * 3600
