"""
Interfaces (contratos) de la capa Application.

Define los contratos abstractos que la capa Infrastructure debe implementar.
La capa Application (servicios) solo depende de estas interfaces, nunca
de las implementaciones concretas — esto es la Inyección de Dependencias.

Principio SOLID aplicado:
    - Dependency Inversion: los servicios dependen de abstracciones (estas interfaces),
      no de implementaciones concretas (repositorios, jwt_handler, etc.).
    - Interface Segregation: cada interfaz es específica y pequeña,
      no un contrato gigante con métodos que no todos necesitan.
"""

from abc import ABC, abstractmethod
from typing import List, Optional
from datetime import datetime

from apps.security.domain.entities import (
    UsuarioEntidad, CredencialEntidad, HistorialPasswordEntidad,
    OTPEntidad, TokenSesionEntidad, RolEntidad, PermisoEntidad,
    PoliticaSeguridadEntidad, AuditoriaEventoEntidad,
)
from apps.security.domain.constants import TipoOTP, EstadoToken, EstadoUsuario
from apps.security.application.dtos.audit_dto import RegistrarEventoDTO


class IUnidadTrabajo(ABC):
    """Delimita una operacion atomica sin acoplar Application a Django."""

    @abstractmethod
    def __enter__(self):
        pass

    @abstractmethod
    def __exit__(self, exc_type, exc_value, traceback):
        pass


# ─── Repositorios ─────────────────────────────────────────────────────────────

class IRepositorioUsuario(ABC):
    """Contrato para operaciones de persistencia de usuarios."""

    @abstractmethod
    def obtener_por_id(self, id_usuario: int) -> Optional[UsuarioEntidad]:
        pass

    @abstractmethod
    def obtener_por_username(self, username: str) -> Optional[UsuarioEntidad]:
        pass

    @abstractmethod
    def obtener_por_email(self, email: str) -> Optional[UsuarioEntidad]:
        pass

    @abstractmethod
    def listar(self) -> List[UsuarioEntidad]:
        pass

    @abstractmethod
    def crear(self, usuario: UsuarioEntidad) -> UsuarioEntidad:
        pass

    @abstractmethod
    def actualizar(self, usuario: UsuarioEntidad) -> UsuarioEntidad:
        pass

    @abstractmethod
    def existe_username(self, username: str) -> bool:
        pass

    @abstractmethod
    def existe_email(self, email: str) -> bool:
        pass

    @abstractmethod
    def actualizar_ultimo_acceso(self, id_usuario: int, fecha: datetime) -> None:
        pass


class IRepositorioCredencial(ABC):
    """Contrato para operaciones de credenciales de autenticación."""

    @abstractmethod
    def obtener_por_usuario(self, id_usuario: int) -> Optional[CredencialEntidad]:
        pass

    @abstractmethod
    def crear(self, credencial: CredencialEntidad) -> CredencialEntidad:
        pass

    @abstractmethod
    def actualizar(self, credencial: CredencialEntidad) -> CredencialEntidad:
        pass

    @abstractmethod
    def incrementar_intentos_fallidos(self, id_usuario: int) -> int:
        """Incrementa el contador y retorna el nuevo valor."""
        pass

    @abstractmethod
    def resetear_intentos_fallidos(self, id_usuario: int) -> None:
        pass

    @abstractmethod
    def establecer_bloqueo(self, id_usuario: int, bloqueado_hasta: datetime) -> None:
        pass


class IRepositorioHistorialPassword(ABC):
    """Contrato para el historial de contraseñas usadas."""

    @abstractmethod
    def obtener_ultimos(self, id_usuario: int, cantidad: int) -> List[HistorialPasswordEntidad]:
        """Retorna los últimos N hashes de contraseña del usuario."""
        pass

    @abstractmethod
    def registrar(self, id_usuario: int, password_hash: str) -> None:
        pass


class IRepositorioOTP(ABC):
    """Contrato para operaciones sobre códigos OTP."""

    @abstractmethod
    def obtener_activo(self, id_usuario: int, tipo: TipoOTP) -> Optional[OTPEntidad]:
        """Retorna el OTP activo (no usado, no expirado) del tipo dado."""
        pass

    @abstractmethod
    def crear(self, otp: OTPEntidad) -> OTPEntidad:
        pass

    @abstractmethod
    def invalidar_anteriores(self, id_usuario: int, tipo: TipoOTP) -> None:
        """Marca como usados todos los OTPs anteriores del mismo tipo."""
        pass

    @abstractmethod
    def marcar_usado(self, id_otp: int) -> None:
        pass

    @abstractmethod
    def incrementar_intentos(self, id_otp: int) -> int:
        """Incrementa intentos fallidos y retorna el nuevo valor."""
        pass


class IRepositorioTokenSesion(ABC):
    """Contrato para operaciones sobre tokens de sesión."""

    @abstractmethod
    def obtener_por_hash(self, token_hash: str) -> Optional[TokenSesionEntidad]:
        pass

    @abstractmethod
    def obtener_por_id(self, id_token: int) -> Optional[TokenSesionEntidad]:
        pass

    @abstractmethod
    def listar_activos_por_usuario(self, id_usuario: int) -> List[TokenSesionEntidad]:
        pass

    @abstractmethod
    def crear(self, token_sesion: TokenSesionEntidad) -> TokenSesionEntidad:
        pass

    @abstractmethod
    def revocar(
        self, id_token: int, motivo: str = "REVOCACION",
        revocada_por_id: Optional[int] = None,
    ) -> None:
        pass

    @abstractmethod
    def revocar_todos_por_usuario(
        self, id_usuario: int, motivo: str = "REVOCACION_MASIVA",
        revocada_por_id: Optional[int] = None,
    ) -> int:
        """Revoca todas las sesiones activas del usuario. Retorna cantidad revocada."""
        pass

    @abstractmethod
    def revocar_otros_por_usuario(
        self, id_usuario: int, id_sesion_actual: int,
        motivo: str = "REVOCACION_OTRAS",
        revocada_por_id: Optional[int] = None,
    ) -> int:
        """Revoca las sesiones del usuario excepto la que realiza la solicitud."""
        pass

    @abstractmethod
    def revocar_todas(
        self, motivo: str = "REVOCACION_GLOBAL",
        revocada_por_id: Optional[int] = None,
    ) -> int:
        """Revoca TODAS las sesiones activas del sistema (botón de pánico)."""
        pass

    @abstractmethod
    def obtener_sesion_mas_antigua(self, id_usuario: int) -> Optional[TokenSesionEntidad]:
        """Retorna la sesión con el ultimo_uso más antiguo (para control de concurrencia)."""
        pass

    @abstractmethod
    def actualizar_ultimo_uso(self, id_token: int, fecha: datetime) -> None:
        pass

    @abstractmethod
    def contar_activas_por_usuario(self, id_usuario: int) -> int:
        pass


class IRepositorioRol(ABC):
    """Contrato para operaciones sobre roles."""

    @abstractmethod
    def obtener_por_id(self, id_rol: int) -> Optional[RolEntidad]:
        pass

    @abstractmethod
    def obtener_por_nombre(self, nombre_rol: str) -> Optional[RolEntidad]:
        pass

    @abstractmethod
    def listar(self) -> List[RolEntidad]:
        pass


class IRepositorioPermiso(ABC):
    """Contrato para operaciones sobre permisos y su asignación a roles."""

    @abstractmethod
    def listar_por_rol(self, id_rol: int) -> List[PermisoEntidad]:
        pass

    @abstractmethod
    def asignar_a_rol(self, id_rol: int, id_permiso: int) -> None:
        pass

    @abstractmethod
    def revocar_de_rol(self, id_rol: int, id_permiso: int) -> None:
        pass

    @abstractmethod
    def listar_todos(self) -> List[PermisoEntidad]:
        pass


class IRepositorioPolitica(ABC):
    """Contrato para la política de seguridad (fila única de configuración)."""

    @abstractmethod
    def obtener(self) -> Optional[PoliticaSeguridadEntidad]:
        pass

    @abstractmethod
    def actualizar(self, politica: PoliticaSeguridadEntidad) -> PoliticaSeguridadEntidad:
        pass


class IRepositorioAuditoria(ABC):
    """Contrato para operaciones de consulta de auditoría."""

    @abstractmethod
    def listar(self, filtros: dict) -> List[AuditoriaEventoEntidad]:
        pass

    @abstractmethod
    def obtener_por_id(self, id_evento: int) -> Optional[AuditoriaEventoEntidad]:
        pass


# ─── Utilidades ───────────────────────────────────────────────────────────────

class IHasheadorContrasena(ABC):
    """Contrato para el hashing y verificación de contraseñas."""

    @abstractmethod
    def hashear(self, contrasena_plana: str) -> str:
        """Retorna el hash de la contraseña en formato almacenable."""
        pass

    @abstractmethod
    def verificar(self, contrasena_plana: str, hash_almacenado: str) -> bool:
        """Retorna True si la contraseña coincide con el hash."""
        pass

    @abstractmethod
    def obtener_algoritmo(self) -> str:
        """Retorna el nombre del algoritmo usado (ej. 'argon2')."""
        pass


class IGeneradorJWT(ABC):
    """Contrato para la generación y validación de tokens JWT."""

    @abstractmethod
    def generar_access_token(self, payload: dict, expiracion_min: int = None) -> str:
        pass

    @abstractmethod
    def generar_refresh_token(
        self, payload: dict, recordarme: bool = False, expiracion_dias: int = None
    ) -> str:
        pass

    @abstractmethod
    def validar_token(self, token: str) -> dict:
        """Valida el token y retorna el payload. Lanza TokenInvalidoError si no es válido."""
        pass

    @abstractmethod
    def obtener_expiracion_access(self, expiracion_min: int = None) -> int:
        """Retorna la duración del access token en segundos."""
        pass

    @abstractmethod
    def obtener_expiracion_refresh(
        self, recordarme: bool = False, expiracion_dias: int = None
    ) -> int:
        """Retorna la duración del refresh token en segundos."""
        pass


class IGeneradorOTP(ABC):
    """Contrato para la generación de códigos OTP."""

    @abstractmethod
    def generar(self) -> str:
        """Genera y retorna un código OTP de 6 dígitos."""
        pass


class IGeneradorTokenActivacion(ABC):
    """Contrato para la generación de tokens de activación de cuenta."""

    @abstractmethod
    def generar(self) -> str:
        """Genera un token URL-safe de un solo uso."""
        pass


class IEnviadorEmail(ABC):
    """Contrato para el envío de correos electrónicos del sistema."""

    @abstractmethod
    def enviar_otp(self, email_destino: str, codigo: str, tipo: str, expira_min: int) -> None:
        pass

    @abstractmethod
    def enviar_activacion(self, email_destino: str, nombre: str, token: str) -> None:
        pass

    @abstractmethod
    def enviar_recuperacion(self, email_destino: str, nombre: str, codigo: str, expira_min: int) -> None:
        pass


class IRegistradorAuditoria(ABC):
    """
    Contrato para el registro dual de eventos de auditoría.
    Escribe tanto en archivo (append-only) como en base de datos.
    """

    @abstractmethod
    def registrar(self, dto: RegistrarEventoDTO) -> None:
        pass


class IValidadorCaptcha(ABC):
    """Contrato para la validación de tokens CAPTCHA (Cloudflare Turnstile)."""

    @abstractmethod
    def validar(self, token: str, ip_cliente: str = None) -> bool:
        """Retorna True si el token CAPTCHA es válido."""
        pass


class ILimitadorTasa(ABC):
    """Contrato para el control de rate limiting en puntos críticos."""

    @abstractmethod
    def verificar_y_registrar(self, clave: str, limite: int, ventana_segundos: int) -> None:
        """
        Verifica si se superó el límite de solicitudes.
        Lanza RateLimitExcedidoError si se excedió el límite.
        """
        pass

    @abstractmethod
    def resetear(self, clave: str) -> None:
        """Resetea el contador de una clave (ej. tras un login exitoso)."""
        pass
