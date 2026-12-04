"""
DTOs de autenticación.

Objetos de transferencia de datos para los flujos de:
- Login (usuario + contraseña + captcha)
- Verificación de OTP de login
- Solicitud y confirmación de recuperación de contraseña
- Cambio de contraseña (autenticado y por recuperación)

Los DTOs son dataclasses inmutables que viajan entre capas
sin exponer modelos de Django ORM.
"""

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class LoginRequestDTO:
    """Datos de entrada para iniciar sesión."""
    username: str
    contrasena: str
    captcha_token: str           # Token de Cloudflare Turnstile
    recordarme: bool = False     # Extiende duración del refresh token


@dataclass(frozen=True)
class VerificarOTPLoginDTO:
    """Datos para validar el OTP del segundo factor en el login."""
    id_usuario: int
    codigo_otp: str
    recordarme: bool = False


@dataclass(frozen=True)
class IniciarSesionFase1ResponseDTO:
    """Respuesta del primer paso del login. Indica si se requiere OTP o no."""
    requiere_otp: bool
    # Campos si requiere OTP
    id_usuario: Optional[int] = None
    email_enmascarado: Optional[str] = None
    expira_en_minutos: Optional[int] = None
    # Campos si NO requiere OTP (login directo)
    username: Optional[str] = None
    nombre_completo: Optional[str] = None
    nombre_rol: Optional[str] = None
    access_token: Optional[str] = None
    refresh_token: Optional[str] = None
    access_token_expiry_segundos: Optional[int] = None
    refresh_token_expiry_segundos: Optional[int] = None
    requiere_cambio_password: Optional[bool] = None


@dataclass(frozen=True)
class LoginResponseDTO:
    """
    Respuesta tras un login exitoso completo (2FA validado o desactivado).
    Este DTO transporta los datos necesarios para configurar las cookies y la respuesta JSON.
    """
    id_usuario: int
    username: str
    nombre_completo: str
    nombre_rol: str
    access_token: str
    refresh_token: str
    access_token_expiry_segundos: int
    refresh_token_expiry_segundos: int
    requiere_cambio_password: bool


@dataclass(frozen=True)
class SolicitudRecuperacionDTO:
    """Datos para solicitar recuperación de contraseña."""
    email: str
    captcha_token: str


@dataclass(frozen=True)
class VerificarOTPRecuperacionDTO:
    """Datos para validar el OTP de recuperación de contraseña."""
    email: str
    codigo_otp: str


@dataclass(frozen=True)
class CambiarContrasenaRecuperacionDTO:
    """Datos para establecer nueva contraseña tras recuperación exitosa."""
    email: str
    codigo_otp: str             # Se valida nuevamente para confirmar el flujo
    nueva_contrasena: str
    confirmar_contrasena: str


@dataclass(frozen=True)
class CambiarContrasenaDTO:
    """Datos para cambio de contraseña estando autenticado."""
    id_usuario: int
    contrasena_actual: str
    nueva_contrasena: str
    confirmar_contrasena: str
    id_sesion_actual: Optional[int] = None


@dataclass(frozen=True)
class RefrescarTokenDTO:
    """Datos para renovar el access token usando el refresh token."""
    refresh_token: str


@dataclass(frozen=True)
class RefrescarTokenResponseDTO:
    """Nuevo access token generado."""
    access_token: str
    access_token_expiry_segundos: int
