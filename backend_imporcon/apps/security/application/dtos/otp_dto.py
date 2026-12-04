"""DTOs de OTP (One-Time Password)."""

from dataclasses import dataclass
from datetime import datetime
from apps.security.domain.constants import TipoOTP


@dataclass(frozen=True)
class GenerarOTPDTO:
    """Datos para solicitar la generación de un nuevo OTP."""
    id_usuario: int
    tipo: TipoOTP
    email_destino: str          # Correo al que se enviará el código


@dataclass(frozen=True)
class ValidarOTPDTO:
    """Datos para validar un código OTP ingresado por el usuario."""
    id_usuario: int
    codigo: str
    tipo: TipoOTP


@dataclass(frozen=True)
class OTPResponseDTO:
    """Respuesta tras generar un OTP (sin exponer el código)."""
    tipo: str
    email_enmascarado: str      # Ej: "em***@gmail.com"
    expira_en_minutos: int
