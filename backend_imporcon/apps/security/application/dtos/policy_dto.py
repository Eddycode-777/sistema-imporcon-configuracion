"""DTOs de política de seguridad."""

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class PoliticaSeguridadDTO:
    """Representación completa de la política de seguridad activa."""
    id_politica: int
    max_intentos_login: int
    duracion_bloqueo_min: int
    longitud_min_password: int
    vigencia_otp_min: int
    max_intentos_otp: int
    max_sesiones_activas: int
    tiempo_inactividad_min: int
    tiempo_expiracion_access_token: int
    tiempo_expiracion_refresh_token: int
    tiempo_expiracion_refresh_token_recordarme: int


@dataclass(frozen=True)
class ActualizarPoliticaDTO:
    """Datos para actualizar la política de seguridad. Todos los campos son opcionales."""
    actualizado_por_id: int
    max_intentos_login: Optional[int] = None
    duracion_bloqueo_min: Optional[int] = None
    longitud_min_password: Optional[int] = None
    vigencia_otp_min: Optional[int] = None
    max_intentos_otp: Optional[int] = None
    max_sesiones_activas: Optional[int] = None
    tiempo_inactividad_min: Optional[int] = None
    tiempo_expiracion_access_token: Optional[int] = None
    tiempo_expiracion_refresh_token: Optional[int] = None
    tiempo_expiracion_refresh_token_recordarme: Optional[int] = None
