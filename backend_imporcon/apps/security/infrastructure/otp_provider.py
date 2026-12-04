"""Generador de códigos OTP de 6 dígitos."""

import secrets
from apps.security.application.interfaces import IGeneradorOTP


class ProveedorOTP(IGeneradorOTP):
    """
    Genera códigos OTP de 6 dígitos usando secrets.randbelow
    para garantizar aleatoriedad criptográficamente segura.
    """

    def generar(self) -> str:
        """Retorna un código de exactamente 6 dígitos con ceros a la izquierda."""
        return str(secrets.randbelow(1_000_000)).zfill(6)
