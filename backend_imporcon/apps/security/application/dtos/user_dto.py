"""
DTOs de gestión de usuarios.

Objetos de transferencia de datos para los flujos de:
- Creación de usuario (por el Administrador)
- Activación de cuenta (por el propio usuario)
- Edición de perfil
- Cambio de correo electrónico
- Cambio de estado de usuario
- Consulta y listado
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
from apps.security.domain.constants import EstadoUsuario, NombreRol


@dataclass(frozen=True)
class CrearUsuarioDTO:
    """
    Datos para crear un nuevo usuario.
    El Administrador ingresa: nombre, username y correo.
    La contraseña NO se define aquí; el usuario la define al activar su cuenta.
    """
    username: str
    nombre_completo: str
    email: str
    id_rol: int
    creado_por_id: int          # ID del Administrador que crea la cuenta


@dataclass(frozen=True)
class ActivarCuentaDTO:
    """
    Datos para que el usuario active su cuenta.
    El token de activación llega por correo (enlace de un solo uso).
    """
    token_activacion: str
    nueva_contrasena: str
    confirmar_contrasena: str


@dataclass(frozen=True)
class ReenviarInvitacionDTO:
    """Datos para reenviar el enlace de activación de cuenta."""
    username: str
    solicitado_por_id: int      # ID del Administrador que reenvía


@dataclass(frozen=True)
class ActualizarUsuarioDTO:
    """
    Datos para editar un usuario.
    - El Administrador puede cambiar el rol y el estado.
    - El propio usuario puede editar solo su nombre_completo.
    """
    id_usuario: int
    nombre_completo: Optional[str] = None
    id_rol: Optional[int] = None
    editado_por_id: int = 0     # ID del usuario que hace la edición


@dataclass(frozen=True)
class CambiarEstadoUsuarioDTO:
    """
    Datos para cambiar el estado de una cuenta (activar/desactivar/bloquear).
    El cambio de estado puede disparar la revocación de sesiones activas.
    """
    id_usuario: int
    nuevo_estado: EstadoUsuario
    motivo: str
    cambiado_por_id: int        # ID del Administrador


@dataclass(frozen=True)
class SolicitudCambioEmailDTO:
    """
    Datos para solicitar cambio de correo electrónico.
    Se envía un OTP al nuevo correo (no al actual).
    """
    id_usuario: int
    nuevo_email: str


@dataclass(frozen=True)
class ConfirmarCambioEmailDTO:
    """
    Datos para confirmar el cambio de correo con el OTP recibido.
    El correo solo se actualiza tras validar el código.
    """
    id_usuario: int
    nuevo_email: str
    codigo_otp: str


@dataclass(frozen=True)
class Actualizar2FADTO:
    """Datos para activar o desactivar la autenticación de dos factores."""
    id_usuario: int
    contrasena_actual: str
    usa_2fa: bool


@dataclass(frozen=True)
class ActualizarAvatarDTO:
    """Datos para actualizar la foto de perfil."""
    id_usuario: int
    avatar: str  # URL o path relativo del archivo guardado


@dataclass(frozen=True)
class UsuarioResponseDTO:
    """
    Representación de un usuario para devolver en respuestas de la API.
    Nunca incluye datos sensibles (hash de contraseña, tokens, etc.).
    """
    id_usuario: int
    username: str
    nombre_completo: str
    email: str
    email_verificado: bool
    id_rol: int
    nombre_rol: str
    estado_usuario: str
    usa_2fa: bool
    avatar: Optional[str]
    fecha_creacion: str         # ISO 8601
    ultimo_acceso: Optional[str]
    motivo_estado: Optional[str]


@dataclass(frozen=True)
class ListaUsuariosResponseDTO:
    """Respuesta paginada de listado de usuarios."""
    total: int
    usuarios: list              # Lista de UsuarioResponseDTO
