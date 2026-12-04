"""Caso de uso para aprovisionar administradores fuera de la API web."""

from datetime import datetime, timezone

from apps.security.application.dtos.audit_dto import RegistrarEventoDTO
from apps.security.application.interfaces import (
    IHasheadorContrasena, IRegistradorAuditoria, IRepositorioCredencial,
    IRepositorioHistorialPassword, IRepositorioRol, IRepositorioUsuario,
    IUnidadTrabajo,
)
from apps.security.domain.constants import (
    AlgoritmoHash, EstadoUsuario, NombreRol, ResultadoEvento,
    SeveridadEvento, TipoEvento,
)
from apps.security.domain.entities import CredencialEntidad, UsuarioEntidad
from apps.security.domain.exceptions import (
    EmailYaRegistradoError, PermisoDenegadoError, UsernameYaExisteError,
)
from apps.security.domain.validators import ValidadorContrasena, ValidadorEmail, ValidadorUsername


class AprovisionarAdministradorService:
    """Crea una cuenta Administrador activa mediante una unidad de trabajo."""

    def __init__(self, repo_usuario: IRepositorioUsuario,
                 repo_credencial: IRepositorioCredencial,
                 repo_historial: IRepositorioHistorialPassword,
                 repo_rol: IRepositorioRol,
                 hasheador: IHasheadorContrasena,
                 auditoria: IRegistradorAuditoria,
                 unidad_trabajo: IUnidadTrabajo):
        self._repo_usuario = repo_usuario
        self._repo_credencial = repo_credencial
        self._repo_historial = repo_historial
        self._repo_rol = repo_rol
        self._hasheador = hasheador
        self._auditoria = auditoria
        self._uow = unidad_trabajo

    def ejecutar(self, username: str, nombre_completo: str, email: str,
                 contrasena: str) -> UsuarioEntidad:
        username = ValidadorUsername.validar(username)
        email = ValidadorEmail.validar(email)
        nombre_completo = nombre_completo.strip()
        rol = self._repo_rol.obtener_por_nombre(NombreRol.ADMINISTRADOR.value)
        if rol is None:
            raise PermisoDenegadoError(
                "El rol ADMINISTRADOR no existe. Ejecute primero los datos iniciales."
            )
        if self._repo_usuario.existe_username(username):
            raise UsernameYaExisteError()
        if self._repo_usuario.existe_email(email):
            raise EmailYaRegistradoError()
        ValidadorContrasena.validar(
            contrasena=contrasena, username=username, email=email, longitud_min=8,
        )

        ahora = datetime.now(timezone.utc)
        password_hash = self._hasheador.hashear(contrasena)
        with self._uow:
            usuario = self._repo_usuario.crear(UsuarioEntidad(
                id_usuario=0, username=username, nombre_completo=nombre_completo,
                email=email, email_verificado=True, id_rol=rol.id_rol,
                estado_usuario=EstadoUsuario.ACTIVO, usa_2fa=True, avatar=None,
                fecha_creacion=ahora, ultimo_acceso=None, motivo_estado=None,
                nombre_rol=NombreRol.ADMINISTRADOR,
            ))
            self._repo_credencial.crear(CredencialEntidad(
                id_credencial=0, id_usuario=usuario.id_usuario,
                password_hash=password_hash, algoritmo_hash=AlgoritmoHash.ARGON2,
                fecha_ultima_actualizacion=ahora, intentos_fallidos=0,
                bloqueado_hasta=None, requiere_cambio_password=False,
            ))
            self._repo_historial.registrar(usuario.id_usuario, password_hash)

        self._auditoria.registrar(RegistrarEventoDTO(
            tipo_evento=TipoEvento.CREACION_USUARIO,
            severidad=SeveridadEvento.ALTA,
            resultado=ResultadoEvento.EXITO,
            ip_origen="127.0.0.1",
            id_usuario=usuario.id_usuario,
            detalle=f"Administrador '{username}' aprovisionado mediante comando del servidor.",
        ))
        return usuario
