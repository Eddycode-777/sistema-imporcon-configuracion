"""Generador de tokens de activación de cuenta (URL-safe, un solo uso)."""

import secrets
from apps.security.application.interfaces import IGeneradorTokenActivacion


class GeneradorTokenActivacion(IGeneradorTokenActivacion):
    """
    Genera tokens seguros para el enlace de activación de cuenta.
    Usa secrets.token_urlsafe para garantizar aleatoriedad criptográfica
    y compatibilidad con URLs (sin caracteres especiales problemáticos).
    """

    LONGITUD_BYTES = 32  # 32 bytes → 43 caracteres URL-safe base64

    def generar(self) -> str:
        """Genera y retorna un token URL-safe de un solo uso."""
        return secrets.token_urlsafe(self.LONGITUD_BYTES)
