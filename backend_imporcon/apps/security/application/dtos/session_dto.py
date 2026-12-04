"""DTOs de sesiones de usuario."""

from dataclasses import dataclass
from typing import Optional
from apps.security.domain.constants import EstadoToken


@dataclass(frozen=True)
class SesionActivaDTO:
    """Representa una sesión activa del usuario para mostrar en la interfaz."""
    id_token: int
    ip_origen: str
    user_agent: str
    fecha_creacion: str         # ISO 8601
    fecha_expiracion: str
    ultimo_uso: str
    estado_token: str
    es_sesion_actual: bool      # True si corresponde al token de la request actual


@dataclass(frozen=True)
class RevocarSesionDTO:
    """Datos para revocar una sesión específica."""
    id_token: int
    revocado_por_id: int        # ID del usuario que solicita la revocación
    id_sesion_actual: Optional[int] = None


@dataclass(frozen=True)
class BotonPanicoDTO:
    """
    Datos para ejecutar el botón de pánico.
    Revoca TODAS las sesiones activas del sistema de forma masiva.
    Acción exclusiva del Administrador.
    """
    administrador_id: int
    motivo: str                 # Obligatorio, queda registrado en auditoría
    forzar_cambio_password: bool = False  # Si True, todos deben cambiar contraseña al volver a ingresar


@dataclass(frozen=True)
class RegistrarSesionDTO:
    """Datos para registrar una nueva sesión al iniciar sesión exitosamente."""
    id_usuario: int
    token_hash: str
    ip_origen: str
    user_agent: str
    fecha_expiracion_refresh: object  # datetime
    recordarme: bool = False
