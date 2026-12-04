"""
Entidades del dominio de seguridad.

Representan los objetos principales del negocio como estructuras de datos puras.
No contienen lógica de persistencia (sin Django ORM).
Se usan para comunicar datos entre las capas Application e Infrastructure.

Principio SOLID aplicado:
    - Single Responsibility: cada dataclass representa una sola entidad del negocio.
    - Dependency Inversion: la capa Application trabaja con estas entidades,
      no con modelos de Django ORM.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
from .constants import (
    EstadoUsuario, NombreRol, TipoOTP, EstadoToken,
    TipoPermiso, TipoEvento, SeveridadEvento, ResultadoEvento, AlgoritmoHash
)


@dataclass
class RolEntidad:
    """Representa uno de los roles fijos del sistema."""
    id_rol: int
    nombre_rol: NombreRol
    descripcion: str


@dataclass
class PermisoEntidad:
    """Representa un permiso sobre un recurso/módulo del sistema."""
    id_permiso: int
    nombre_permiso: str
    recurso: str
    tipo_permiso: TipoPermiso


@dataclass
class UsuarioEntidad:
    """
    Entidad principal del sistema: representa a un usuario registrado.
    El username es asignado por el Administrador y no es editable.
    El nombre_completo es editable por el propio usuario (nombre de pantalla).
    """
    id_usuario: int
    username: str
    nombre_completo: str
    email: str
    email_verificado: bool
    id_rol: int
    estado_usuario: EstadoUsuario
    usa_2fa: bool
    avatar: Optional[str]
    fecha_creacion: datetime
    ultimo_acceso: Optional[datetime]
    motivo_estado: Optional[str]
    # Nombre del rol (desnormalizado para uso en lógica de negocio)
    nombre_rol: Optional[NombreRol] = None


@dataclass
class CredencialEntidad:
    """
    Credenciales de autenticación de un usuario.
    Separadas de la entidad Usuario para mayor cohesión y seguridad.
    """
    id_credencial: int
    id_usuario: int
    password_hash: str
    algoritmo_hash: AlgoritmoHash
    fecha_ultima_actualizacion: datetime
    intentos_fallidos: int
    bloqueado_hasta: Optional[datetime]
    requiere_cambio_password: bool


@dataclass
class HistorialPasswordEntidad:
    """Registro histórico de contraseñas usadas por un usuario."""
    id_historial: int
    id_usuario: int
    password_hash: str
    fecha_cambio: datetime


@dataclass
class OTPEntidad:
    """
    Código OTP de 6 dígitos generado para distintos flujos de seguridad.
    El mismo mecanismo aplica para LOGIN, RECUPERACION, ACTIVACION y CAMBIO_EMAIL.
    """
    id_otp: int
    id_usuario: int
    codigo: str          # Solo se almacena para validación; nunca se loguea en texto plano
    tipo: TipoOTP
    fecha_creacion: datetime
    fecha_expiracion: datetime
    usado: bool
    intentos_fallidos: int
    contexto_hash: Optional[str] = None


@dataclass
class TokenSesionEntidad:
    """
    Registro de una sesión activa del usuario.
    Contiene el hash del refresh token (nunca el token en texto plano).
    """
    id_token: int
    id_usuario: int
    token_hash: str      # Hash del refresh token, no el token en texto plano
    ip_origen: str
    user_agent: str
    fecha_creacion: datetime
    fecha_expiracion: datetime
    ultimo_uso: datetime
    estado_token: EstadoToken
    fecha_revocacion: Optional[datetime] = None
    motivo_revocacion: Optional[str] = None
    revocada_por_id: Optional[int] = None


@dataclass
class PoliticaSeguridadEntidad:
    """
    Fila única de configuración de políticas de seguridad del sistema.
    Todos los valores son ajustables sin modificar código.
    """
    id_politica: int
    max_intentos_login: int
    duracion_bloqueo_min: int
    longitud_min_password: int
    vigencia_otp_min: int
    max_intentos_otp: int
    max_sesiones_activas: int
    tiempo_inactividad_min: int
    tiempo_expiracion_access_token: int   # en minutos
    tiempo_expiracion_refresh_token: int  # en días
    tiempo_expiracion_refresh_token_recordarme: int  # en días


@dataclass
class AuditoriaEventoEntidad:
    """
    Registro de un evento de auditoría de seguridad.
    El campo detalle nunca contiene valores sensibles (contraseñas, OTPs, tokens).
    """
    id_evento: int
    id_usuario: Optional[int]   # Nullable: ej. login fallido con usuario inexistente
    tipo_evento: TipoEvento
    severidad: SeveridadEvento
    fecha_hora: datetime
    ip_origen: str
    resultado: ResultadoEvento
    detalle: Optional[str]      # Información adicional, nunca valores sensibles
    username: Optional[str] = None
    modulo: str = "SEGURIDAD"
    tipo_objeto: Optional[str] = None
    objeto_id: Optional[str] = None
    motivo: Optional[str] = None
    cambios: Optional[dict] = None
    contexto: Optional[dict] = None
    id_correlacion: Optional[str] = None
    actor_username: Optional[str] = None
