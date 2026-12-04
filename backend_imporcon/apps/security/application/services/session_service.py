"""
Servicio de gestión de sesiones.

Orquesta los flujos de:
- Listado de sesiones activas
- Revocación individual de sesiones
- Verificación de validez de sesión en cada request
- Botón de pánico (revocación masiva de todas las sesiones)
"""

from datetime import datetime, timezone

from apps.security.application.interfaces import (
    IRepositorioTokenSesion, IRepositorioUsuario,
    IRepositorioPolitica, IRegistradorAuditoria,
)
from apps.security.application.dtos.session_dto import (
    SesionActivaDTO, RevocarSesionDTO, BotonPanicoDTO,
)
from apps.security.application.dtos.audit_dto import RegistrarEventoDTO
from apps.security.domain.constants import (
    EstadoUsuario, EstadoToken, TipoEvento, SeveridadEvento, ResultadoEvento,
)
from apps.security.domain.exceptions import (
    UsuarioNoEncontradoError, SesionRevocadaError, SesionExpiradaError,
    PermisoDenegadoError,
)

import hashlib


def _hashear_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class SesionService:
    """Servicio de gestión de sesiones activas del sistema IMPORCON."""

    def __init__(
        self,
        repo_token: IRepositorioTokenSesion,
        repo_usuario: IRepositorioUsuario,
        repo_politica: IRepositorioPolitica,
        registrador_auditoria: IRegistradorAuditoria,
    ):
        self._repo_token = repo_token
        self._repo_usuario = repo_usuario
        self._repo_politica = repo_politica
        self._auditoria = registrador_auditoria

    def listar_sesiones_activas(
        self, id_usuario: int, id_sesion_actual: int | None = None
    ) -> list:
        """Retorna todas las sesiones activas del usuario."""
        sesiones = self._repo_token.listar_activos_por_usuario(id_usuario)
        return [
            SesionActivaDTO(
                id_token=s.id_token,
                ip_origen=s.ip_origen,
                user_agent=s.user_agent,
                fecha_creacion=s.fecha_creacion.isoformat(),
                fecha_expiracion=s.fecha_expiracion.isoformat(),
                ultimo_uso=s.ultimo_uso.isoformat(),
                estado_token=s.estado_token.value,
                es_sesion_actual=s.id_token == id_sesion_actual,
            )
            for s in sesiones
        ]

    def revocar_sesion(self, dto: RevocarSesionDTO, ip_origen: str) -> None:
        """
        Revoca una sesión específica.
        El usuario solo puede revocar sus propias sesiones.
        """
        sesion = self._repo_token.obtener_por_id(dto.id_token)
        if not sesion or sesion.id_usuario != dto.revocado_por_id:
            raise PermisoDenegadoError()

        if dto.id_sesion_actual is not None and sesion.id_token == dto.id_sesion_actual:
            raise PermisoDenegadoError()

        self._repo_token.revocar(
            dto.id_token,
            motivo="REVOCACION_USUARIO",
            revocada_por_id=dto.revocado_por_id,
        )
        self._auditoria.registrar(RegistrarEventoDTO(
            tipo_evento=TipoEvento.REVOCACION_SESION,
            severidad=SeveridadEvento.MEDIA,
            resultado=ResultadoEvento.EXITO,
            ip_origen=ip_origen,
            id_usuario=dto.revocado_por_id,
            detalle=f"Sesión {dto.id_token} revocada por el usuario.",
        ))

    def ejecutar_boton_panico(self, dto: BotonPanicoDTO, ip_origen: str) -> int:
        """
        Acción exclusiva del Administrador.
        Revoca TODAS las sesiones activas del sistema de forma masiva.
        Requiere motivo obligatorio para el registro de auditoría.
        Retorna la cantidad de sesiones revocadas.
        """
        cantidad = self._repo_token.revocar_todas(
            motivo="BOTON_PANICO",
            revocada_por_id=dto.administrador_id,
        )

        self._auditoria.registrar(RegistrarEventoDTO(
            tipo_evento=TipoEvento.BOTON_PANICO,
            severidad=SeveridadEvento.ALTA,
            resultado=ResultadoEvento.EXITO,
            ip_origen=ip_origen,
            id_usuario=dto.administrador_id,
            detalle=f"BOTÓN DE PÁNICO activado. {cantidad} sesiones revocadas. Motivo: {dto.motivo}",
        ))

        return cantidad

    def verificar_sesion_activa(self, token_hash: str) -> dict:
        """
        Verifica que el refresh token siga siendo válido.
        Comprueba: estado ACTIVO, no expirado, usuario sigue ACTIVO en BD.
        Retorna el payload del token si todo es válido.
        Lanza excepción si alguna condición falla.
        """
        token = self._repo_token.obtener_por_hash(token_hash)
        if not token:
            raise SesionRevocadaError()

        if token.estado_token != EstadoToken.ACTIVO:
            raise SesionRevocadaError()

        ahora = datetime.now(timezone.utc)
        if token.fecha_expiracion < ahora:
            raise SesionExpiradaError()

        # Verificar estado del usuario en cada request
        usuario = self._repo_usuario.obtener_por_id(token.id_usuario)
        if not usuario or usuario.estado_usuario != EstadoUsuario.ACTIVO:
            raise SesionRevocadaError("El usuario ya no está activo.")

        # Actualizar último uso
        self._repo_token.actualizar_ultimo_uso(token.id_token, ahora)

        return {
            "id_usuario": token.id_usuario,
            "id_token": token.id_token,
        }
