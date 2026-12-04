"""
Servicio de gestión de usuarios.

Orquesta los flujos de:
- Creación de usuarios (por el Administrador)
- Activación de cuenta (por el propio usuario)
- Edición de perfil
- Cambio de correo electrónico
- Cambio de estado (activar / inactivar / bloquear)
"""

from datetime import datetime, timezone, timedelta

from apps.security.application.interfaces import (
    IRepositorioUsuario, IRepositorioCredencial, IRepositorioOTP,
    IRepositorioTokenSesion, IRepositorioHistorialPassword,
    IRepositorioPolitica, IRepositorioRol, IHasheadorContrasena, IGeneradorTokenActivacion,
    IGeneradorOTP, IEnviadorEmail, IRegistradorAuditoria, ILimitadorTasa,
    IUnidadTrabajo,
)
from apps.security.application.dtos.user_dto import (
    CrearUsuarioDTO, ActivarCuentaDTO, ActualizarUsuarioDTO,
    CambiarEstadoUsuarioDTO, SolicitudCambioEmailDTO,
    ConfirmarCambioEmailDTO, UsuarioResponseDTO, ReenviarInvitacionDTO,
)
from apps.security.application.dtos.audit_dto import RegistrarEventoDTO
from apps.security.domain.constants import (
    EstadoUsuario, TipoOTP, TipoEvento, SeveridadEvento, ResultadoEvento, AlgoritmoHash, NombreRol
)
from apps.security.domain.exceptions import (
    UsuarioNoEncontradoError, UsernameYaExisteError, EmailYaRegistradoError,
    TokenActivacionInvalidoError, ContrasenaDebilError, OTPInvalidoError,
    OTPExpiradoError, OTPMaxIntentosError, OTPYaUsadoError,
    AdminAutoDesactivacionError, PermisoDenegadoError,
)
from apps.security.domain.validators import ValidadorEmail, ValidadorUsername, ValidadorContrasena
from apps.security.domain.entities import UsuarioEntidad, CredencialEntidad, OTPEntidad
from apps.security.domain.secret_hash import hashear_secreto, secreto_coincide

import hashlib


def _enmascarar_email(email: str) -> str:
    partes = email.split("@")
    if len(partes) != 2:
        return "***"
    local, dominio = partes
    return f"{local[:2]}{'*' * max(len(local) - 2, 3)}@{dominio}"


def _hashear_contexto(valor: str) -> str:
    """Vincula un desafÃ­o OTP con su dato objetivo sin guardarlo en claro."""
    return hashlib.sha256(valor.encode("utf-8")).hexdigest()


class UsuarioService:
    """Servicio de gestión de usuarios del sistema IMPORCON."""

    def __init__(
        self,
        repo_usuario: IRepositorioUsuario,
        repo_credencial: IRepositorioCredencial,
        repo_otp: IRepositorioOTP,
        repo_token: IRepositorioTokenSesion,
        repo_historial: IRepositorioHistorialPassword,
        repo_politica: IRepositorioPolitica,
        repo_rol: IRepositorioRol,
        hasheador: IHasheadorContrasena,
        generador_token: IGeneradorTokenActivacion,
        generador_otp: IGeneradorOTP,
        enviador_email: IEnviadorEmail,
        registrador_auditoria: IRegistradorAuditoria,
        limitador_tasa: ILimitadorTasa,
        unidad_trabajo: IUnidadTrabajo,
        media_base_url: str = "/media/",
    ):
        self._repo_usuario = repo_usuario
        self._repo_credencial = repo_credencial
        self._repo_otp = repo_otp
        self._repo_token = repo_token
        self._repo_historial = repo_historial
        self._repo_politica = repo_politica
        self._repo_rol = repo_rol
        self._hasheador = hasheador
        self._generador_token = generador_token
        self._generador_otp = generador_otp
        self._enviador_email = enviador_email
        self._auditoria = registrador_auditoria
        self._rate_limiter = limitador_tasa
        self._uow = unidad_trabajo
        self._media_base_url = media_base_url.rstrip("/") + "/"

    def crear_usuario(self, dto: CrearUsuarioDTO, ip_origen: str) -> UsuarioResponseDTO:
        """
        Crea un nuevo usuario y envía el enlace de activación por correo.
        Solo el Administrador puede crear usuarios.
        """
        # Validar y normalizar datos
        username = ValidadorUsername.validar(dto.username)
        email = ValidadorEmail.validar(dto.email)

        creador = self._repo_usuario.obtener_por_id(dto.creado_por_id)
        if (
            not creador
            or creador.nombre_rol != NombreRol.ADMINISTRADOR
            or creador.estado_usuario != EstadoUsuario.ACTIVO
        ):
            raise PermisoDenegadoError()

        # Validación de seguridad: No se pueden crear administradores por web
        rol_solicitado = self._repo_rol.obtener_por_id(dto.id_rol)
        if rol_solicitado and rol_solicitado.nombre_rol == NombreRol.ADMINISTRADOR.value:
            raise PermisoDenegadoError()

        # Verificar unicidad
        if self._repo_usuario.existe_username(username):
            raise UsernameYaExisteError()
        if self._repo_usuario.existe_email(email):
            raise EmailYaRegistradoError()

        # Crear entidad de usuario
        ahora = datetime.now(timezone.utc)
        nuevo_usuario = UsuarioEntidad(
            id_usuario=0,
            username=username,
            nombre_completo=dto.nombre_completo.strip(),
            email=email,
            email_verificado=False,
            id_rol=dto.id_rol,
            estado_usuario=EstadoUsuario.INACTIVO,
            usa_2fa=True,
            avatar=None,
            fecha_creacion=ahora,
            ultimo_acceso=None,
            motivo_estado="Cuenta pendiente de activación.",
        )
        token = self._generador_token.generar()
        with self._uow:
            usuario_guardado = self._repo_usuario.crear(nuevo_usuario)
            self._repo_credencial.crear(CredencialEntidad(
                id_credencial=0,
                id_usuario=usuario_guardado.id_usuario,
                password_hash="",
                algoritmo_hash=AlgoritmoHash.ARGON2,
                fecha_ultima_actualizacion=ahora,
                intentos_fallidos=0,
                bloqueado_hasta=None,
                requiere_cambio_password=False,
            ))
            self._repo_otp.crear(OTPEntidad(
                id_otp=0,
                id_usuario=usuario_guardado.id_usuario,
                codigo=hashear_secreto(token),
                tipo=TipoOTP.ACTIVACION,
                fecha_creacion=ahora,
                fecha_expiracion=ahora + timedelta(hours=72),
                usado=False,
                intentos_fallidos=0,
            ))

        # El correo se envía tras confirmar la transacción. Si el proveedor falla,
        # la cuenta queda inactiva y la invitación se puede reenviar.
        self._enviador_email.enviar_activacion(
            email_destino=email,
            nombre=dto.nombre_completo,
            token=token,
        )

        self._auditoria.registrar(RegistrarEventoDTO(
            tipo_evento=TipoEvento.CREACION_USUARIO,
            severidad=SeveridadEvento.MEDIA,
            resultado=ResultadoEvento.EXITO,
            ip_origen=ip_origen,
            id_usuario=dto.creado_por_id,
            detalle=f"Usuario '{username}' creado. Invitación enviada a {email}.",
        ))

        return self._mapear_usuario_response(usuario_guardado)

    def activar_cuenta(self, dto: ActivarCuentaDTO, ip_origen: str) -> None:
        """
        Activa la cuenta del usuario usando el token recibido por correo.
        El usuario define su propia contraseña en este paso.
        """
        politica = self._repo_politica.obtener()

        # Buscar el token de activación
        # Se busca en la tabla OTP por tipo ACTIVACION
        from apps.security.application.interfaces import IRepositorioOTP
        # El token se almacena como código OTP de tipo ACTIVACION
        # Lo buscamos por código directamente en el repositorio
        # (el repositorio tiene un método especial para esto)
        otp = self._repo_otp.obtener_por_token_activacion(dto.token_activacion)
        if not otp or otp.usado:
            raise TokenActivacionInvalidoError()

        ahora = datetime.now(timezone.utc)
        if otp.fecha_expiracion < ahora:
            raise TokenActivacionInvalidoError("El enlace de activación ha expirado.")

        # Validar contraseñas
        if dto.nueva_contrasena != dto.confirmar_contrasena:
            raise ContrasenaDebilError("Las contraseñas no coinciden.")

        usuario = self._repo_usuario.obtener_por_id(otp.id_usuario)
        ValidadorContrasena.validar(
            contrasena=dto.nueva_contrasena,
            username=usuario.username,
            email=usuario.email,
            longitud_min=politica.longitud_min_password,
        )

        # Hashear contraseña y actualizar credencial
        nuevo_hash = self._hasheador.hashear(dto.nueva_contrasena)
        credencial = self._repo_credencial.obtener_por_usuario(otp.id_usuario)
        credencial_actualizada = CredencialEntidad(
            id_credencial=credencial.id_credencial,
            id_usuario=otp.id_usuario,
            password_hash=nuevo_hash,
            algoritmo_hash=AlgoritmoHash.ARGON2,
            fecha_ultima_actualizacion=ahora,
            intentos_fallidos=0,
            bloqueado_hasta=None,
            requiere_cambio_password=False,
        )
        self._repo_credencial.actualizar(credencial_actualizada)
        self._repo_historial.registrar(otp.id_usuario, nuevo_hash)

        # Activar usuario y verificar email
        usuario_actualizado = UsuarioEntidad(
            id_usuario=usuario.id_usuario,
            username=usuario.username,
            nombre_completo=usuario.nombre_completo,
            email=usuario.email,
            email_verificado=True,
            id_rol=usuario.id_rol,
            estado_usuario=EstadoUsuario.ACTIVO,
            usa_2fa=usuario.usa_2fa,
            avatar=usuario.avatar,
            fecha_creacion=usuario.fecha_creacion,
            ultimo_acceso=None,
            motivo_estado=None,
        )
        self._repo_usuario.actualizar(usuario_actualizado)
        self._repo_otp.marcar_usado(otp.id_otp)

        self._auditoria.registrar(RegistrarEventoDTO(
            tipo_evento=TipoEvento.ACTIVACION_CUENTA,
            severidad=SeveridadEvento.MEDIA,
            resultado=ResultadoEvento.EXITO,
            ip_origen=ip_origen,
            id_usuario=otp.id_usuario,
            detalle="Cuenta activada exitosamente.",
        ))

    def reenviar_invitacion(self, dto: ReenviarInvitacionDTO, ip_origen: str) -> dict:
        """
        Reenvía el enlace de activación.
        Invalida el token anterior y genera uno nuevo.
        """
        usuario = self._repo_usuario.obtener_por_username(dto.username)
        if not usuario:
            raise UsuarioNoEncontradoError()

        # Rate limiting para reenvíos
        clave_rate = f"reenvio_activacion:{usuario.id_usuario}"
        self._rate_limiter.verificar_y_registrar(
            clave=clave_rate, limite=3, ventana_segundos=3600
        )

        ahora = datetime.now(timezone.utc)
        # Invalidar token anterior
        self._repo_otp.invalidar_anteriores(usuario.id_usuario, TipoOTP.ACTIVACION)

        # Generar nuevo token
        token = self._generador_token.generar()
        otp_entidad = OTPEntidad(
            id_otp=0,
            id_usuario=usuario.id_usuario,
            codigo=hashear_secreto(token),
            tipo=TipoOTP.ACTIVACION,
            fecha_creacion=ahora,
            fecha_expiracion=ahora + timedelta(hours=72),
            usado=False,
            intentos_fallidos=0,
        )
        self._repo_otp.crear(otp_entidad)
        self._enviador_email.enviar_activacion(
            email_destino=usuario.email,
            nombre=usuario.nombre_completo,
            token=token,
        )

        self._auditoria.registrar(RegistrarEventoDTO(
            tipo_evento=TipoEvento.REENVIO_INVITACION,
            severidad=SeveridadEvento.BAJA,
            resultado=ResultadoEvento.EXITO,
            ip_origen=ip_origen,
            id_usuario=dto.solicitado_por_id,
            detalle=f"Invitación reenviada al usuario '{dto.username}'.",
        ))

        return {"email_enmascarado": _enmascarar_email(usuario.email)}

    def obtener_usuario(self, id_usuario: int) -> UsuarioResponseDTO:
        """Obtiene un usuario por su ID."""
        usuario = self._repo_usuario.obtener_por_id(id_usuario)
        if not usuario:
            raise UsuarioNoEncontradoError()
        return self._mapear_usuario_response(usuario)

    def listar_usuarios(self) -> list:
        """Lista todos los usuarios del sistema."""
        usuarios = self._repo_usuario.listar()
        return [self._mapear_usuario_response(u) for u in usuarios]

    def actualizar_usuario(self, dto: ActualizarUsuarioDTO, ip_origen: str) -> UsuarioResponseDTO:
        """Edita datos del usuario. El usuario solo puede editar su nombre_completo."""
        usuario = self._repo_usuario.obtener_por_id(dto.id_usuario)
        if not usuario:
            raise UsuarioNoEncontradoError()

        editor = self._repo_usuario.obtener_por_id(dto.editado_por_id)
        if not editor:
            raise PermisoDenegadoError()
        if editor.estado_usuario != EstadoUsuario.ACTIVO:
            raise PermisoDenegadoError()
        es_administrador = editor.nombre_rol == NombreRol.ADMINISTRADOR
        if not es_administrador and editor.id_usuario != usuario.id_usuario:
            raise PermisoDenegadoError()
        if not es_administrador and dto.id_rol is not None:
            raise PermisoDenegadoError()

        # El rol Administrador es de aprovisionamiento: no se asigna ni se
        # retira mediante la API, aunque el frontend sea manipulado.
        if dto.id_rol is not None and dto.id_rol != usuario.id_rol:
            rol_destino = self._repo_rol.obtener_por_id(dto.id_rol)
            involucra_administrador = (
                usuario.nombre_rol == NombreRol.ADMINISTRADOR
                or (
                    rol_destino is not None
                    and rol_destino.nombre_rol == NombreRol.ADMINISTRADOR
                )
            )
            if involucra_administrador:
                raise PermisoDenegadoError()

        usuario_actualizado = UsuarioEntidad(
            id_usuario=usuario.id_usuario,
            username=usuario.username,
            nombre_completo=dto.nombre_completo.strip() if dto.nombre_completo else usuario.nombre_completo,
            email=usuario.email,
            email_verificado=usuario.email_verificado,
            id_rol=dto.id_rol if dto.id_rol else usuario.id_rol,
            estado_usuario=usuario.estado_usuario,
            usa_2fa=usuario.usa_2fa,
            avatar=usuario.avatar,
            fecha_creacion=usuario.fecha_creacion,
            ultimo_acceso=usuario.ultimo_acceso,
            motivo_estado=usuario.motivo_estado,
        )
        cambio_rol = dto.id_rol is not None and dto.id_rol != usuario.id_rol
        with self._uow:
            guardado = self._repo_usuario.actualizar(usuario_actualizado)
            self._auditoria.registrar(RegistrarEventoDTO(
                tipo_evento=TipoEvento.CAMBIO_ROL if cambio_rol else TipoEvento.ACTUALIZACION_USUARIO,
                severidad=SeveridadEvento.MEDIA,
                resultado=ResultadoEvento.EXITO,
                ip_origen=ip_origen,
                id_usuario=dto.editado_por_id,
                detalle=(
                    f"Usuario '{usuario.username}' actualizado por el usuario "
                    f"{dto.editado_por_id}."
                ),
                modulo="SEGURIDAD",
                tipo_objeto="USUARIO",
                objeto_id=str(usuario.id_usuario),
                cambios={
                    "antes": {
                        "nombre_completo": usuario.nombre_completo,
                        "id_rol": usuario.id_rol,
                    },
                    "despues": {
                        "nombre_completo": guardado.nombre_completo,
                        "id_rol": guardado.id_rol,
                    },
                },
                exigir_persistencia=True,
            ))
        return self._mapear_usuario_response(guardado)

    def cambiar_estado_usuario(self, dto: CambiarEstadoUsuarioDTO, ip_origen: str) -> None:
        """
        Cambia el estado de una cuenta. Al desactivar o bloquear,
        revoca automáticamente todas las sesiones activas del usuario.
        """
        usuario = self._repo_usuario.obtener_por_id(dto.id_usuario)
        if not usuario:
            raise UsuarioNoEncontradoError()

        actor = self._repo_usuario.obtener_por_id(dto.cambiado_por_id)
        if (
            not actor
            or actor.nombre_rol != NombreRol.ADMINISTRADOR
            or actor.estado_usuario != EstadoUsuario.ACTIVO
        ):
            raise PermisoDenegadoError()

        # Un Admin no puede desactivar su propia cuenta
        if dto.id_usuario == dto.cambiado_por_id and dto.nuevo_estado != EstadoUsuario.ACTIVO:
            raise AdminAutoDesactivacionError()

        usuario_actualizado = UsuarioEntidad(
            id_usuario=usuario.id_usuario,
            username=usuario.username,
            nombre_completo=usuario.nombre_completo,
            email=usuario.email,
            email_verificado=usuario.email_verificado,
            id_rol=usuario.id_rol,
            estado_usuario=dto.nuevo_estado,
            usa_2fa=usuario.usa_2fa,
            avatar=usuario.avatar,
            fecha_creacion=usuario.fecha_creacion,
            ultimo_acceso=usuario.ultimo_acceso,
            motivo_estado=dto.motivo,
        )
        self._repo_usuario.actualizar(usuario_actualizado)

        # Revocar sesiones si se inactiva o bloquea
        if dto.nuevo_estado in (EstadoUsuario.INACTIVO, EstadoUsuario.BLOQUEADO):
            self._repo_token.revocar_todos_por_usuario(
                dto.id_usuario,
                motivo="ESTADO_USUARIO",
                revocada_por_id=dto.cambiado_por_id,
            )
            # Si se reactiva una cuenta, forzar cambio de contraseña
        elif dto.nuevo_estado == EstadoUsuario.ACTIVO and usuario.estado_usuario == EstadoUsuario.INACTIVO:
            credencial = self._repo_credencial.obtener_por_usuario(dto.id_usuario)
            ahora = datetime.now(timezone.utc)
            credencial_actualizada = CredencialEntidad(
                id_credencial=credencial.id_credencial,
                id_usuario=credencial.id_usuario,
                password_hash=credencial.password_hash,
                algoritmo_hash=credencial.algoritmo_hash,
                fecha_ultima_actualizacion=ahora,
                intentos_fallidos=0,
                bloqueado_hasta=None,
                requiere_cambio_password=True,  # Fuerza cambio de contraseña al reactivar
            )
            self._repo_credencial.actualizar(credencial_actualizada)

        self._auditoria.registrar(RegistrarEventoDTO(
            tipo_evento=TipoEvento.CAMBIO_ESTADO,
            severidad=SeveridadEvento.ALTA,
            resultado=ResultadoEvento.EXITO,
            ip_origen=ip_origen,
            id_usuario=dto.cambiado_por_id,
            detalle=f"Estado cambiado a {dto.nuevo_estado.value}. Motivo: {dto.motivo}",
            modulo="SEGURIDAD",
            tipo_objeto="USUARIO",
            objeto_id=str(dto.id_usuario),
            motivo=dto.motivo,
            cambios={
                "antes": {"estado_usuario": usuario.estado_usuario.value},
                "despues": {"estado_usuario": dto.nuevo_estado.value},
            },
        ))

    def solicitar_cambio_email(self, dto: SolicitudCambioEmailDTO, ip_origen: str) -> dict:
        """
        Solicita cambio de correo. Envía OTP al nuevo correo (no al actual).
        """
        politica = self._repo_politica.obtener()
        nuevo_email = ValidadorEmail.validar(dto.nuevo_email)

        if self._repo_usuario.existe_email(nuevo_email):
            raise EmailYaRegistradoError()

        usuario = self._repo_usuario.obtener_por_id(dto.id_usuario)
        if not usuario:
            raise UsuarioNoEncontradoError()

        # Validación de seguridad: Admins no pueden cambiar su correo por web
        rol_usuario = self._repo_rol.obtener_por_id(usuario.id_rol)
        if rol_usuario and rol_usuario.nombre_rol == NombreRol.ADMINISTRADOR.value:
            raise PermisoDenegadoError()

        # Rate limiting
        clave_rate = f"cambio_email:{dto.id_usuario}"
        self._rate_limiter.verificar_y_registrar(
            clave=clave_rate, limite=3, ventana_segundos=3600
        )

        ahora = datetime.now(timezone.utc)
        self._repo_otp.invalidar_anteriores(dto.id_usuario, TipoOTP.CAMBIO_EMAIL)
        
        codigo = self._generador_otp.generar()
        
        # Usar generador OTP correcto
        otp_entidad = OTPEntidad(
            id_otp=0,
            id_usuario=dto.id_usuario,
            codigo=hashear_secreto(codigo),
            tipo=TipoOTP.CAMBIO_EMAIL,
            fecha_creacion=ahora,
            fecha_expiracion=ahora + timedelta(minutes=politica.vigencia_otp_min),
            usado=False,
            intentos_fallidos=0,
            contexto_hash=_hashear_contexto(nuevo_email),
        )
        self._repo_otp.crear(otp_entidad)
        self._enviador_email.enviar_otp(
            email_destino=nuevo_email,
            codigo=codigo,
            tipo="CAMBIO_EMAIL",
            expira_min=politica.vigencia_otp_min,
        )

        return {"email_enmascarado": _enmascarar_email(nuevo_email)}

    def confirmar_cambio_email(self, dto: ConfirmarCambioEmailDTO, ip_origen: str) -> None:
        """Confirma el cambio de correo validando el OTP enviado al nuevo correo."""
        politica = self._repo_politica.obtener()
        nuevo_email = ValidadorEmail.validar(dto.nuevo_email)

        otp = self._repo_otp.obtener_activo(dto.id_usuario, TipoOTP.CAMBIO_EMAIL)
        if not otp or otp.usado:
            raise OTPInvalidoError()
        if otp.contexto_hash != _hashear_contexto(nuevo_email):
            raise OTPInvalidoError("El cÃ³digo no corresponde al correo que desea confirmar.")

        ahora = datetime.now(timezone.utc)
        if otp.fecha_expiracion < ahora:
            raise OTPExpiradoError()

        if not secreto_coincide(dto.codigo_otp, otp.codigo):
            nuevos_intentos = self._repo_otp.incrementar_intentos(otp.id_otp)
            if nuevos_intentos >= politica.max_intentos_otp:
                self._repo_otp.marcar_usado(otp.id_otp)
                raise OTPMaxIntentosError()
            raise OTPInvalidoError()

        usuario = self._repo_usuario.obtener_por_id(dto.id_usuario)
        usuario_actualizado = UsuarioEntidad(
            id_usuario=usuario.id_usuario,
            username=usuario.username,
            nombre_completo=usuario.nombre_completo,
            email=nuevo_email,
            email_verificado=True,
            id_rol=usuario.id_rol,
            estado_usuario=usuario.estado_usuario,
            usa_2fa=usuario.usa_2fa,
            avatar=usuario.avatar,
            fecha_creacion=usuario.fecha_creacion,
            ultimo_acceso=usuario.ultimo_acceso,
            motivo_estado=usuario.motivo_estado,
        )
        self._repo_usuario.actualizar(usuario_actualizado)
        self._repo_otp.marcar_usado(otp.id_otp)

        self._auditoria.registrar(RegistrarEventoDTO(
            tipo_evento=TipoEvento.CAMBIO_EMAIL,
            severidad=SeveridadEvento.MEDIA,
            resultado=ResultadoEvento.EXITO,
            ip_origen=ip_origen,
            id_usuario=dto.id_usuario,
            detalle=f"Correo actualizado a {_enmascarar_email(nuevo_email)}.",
        ))

    def actualizar_2fa(self, dto: 'Actualizar2FADTO', ip_origen: str) -> UsuarioResponseDTO:
        """Activa o desactiva la autenticación de dos factores tras validar la contraseña."""
        usuario = self._repo_usuario.obtener_por_id(dto.id_usuario)
        if not usuario:
            raise UsuarioNoEncontradoError()

        credencial = self._repo_credencial.obtener_por_usuario(dto.id_usuario)
        from apps.security.domain.exceptions import CredencialesInvalidasError
        if not self._hasheador.verificar(dto.contrasena_actual, credencial.password_hash):
            raise CredencialesInvalidasError("La contraseña actual es incorrecta.")

        usuario_actualizado = UsuarioEntidad(
            id_usuario=usuario.id_usuario,
            username=usuario.username,
            nombre_completo=usuario.nombre_completo,
            email=usuario.email,
            email_verificado=usuario.email_verificado,
            id_rol=usuario.id_rol,
            estado_usuario=usuario.estado_usuario,
            usa_2fa=dto.usa_2fa,
            avatar=usuario.avatar,
            fecha_creacion=usuario.fecha_creacion,
            ultimo_acceso=usuario.ultimo_acceso,
            motivo_estado=usuario.motivo_estado,
        )
        guardado = self._repo_usuario.actualizar(usuario_actualizado)

        self._auditoria.registrar(RegistrarEventoDTO(
            tipo_evento=TipoEvento.CAMBIO_ESTADO, # o evento específico si lo hubiera
            severidad=SeveridadEvento.BAJA,
            resultado=ResultadoEvento.EXITO,
            ip_origen=ip_origen,
            id_usuario=dto.id_usuario,
            detalle=f"Preferencia 2FA actualizada a: {dto.usa_2fa}",
        ))

        return self._mapear_usuario_response(guardado)

    def actualizar_avatar(self, dto: 'ActualizarAvatarDTO', ip_origen: str) -> UsuarioResponseDTO:
        """Actualiza la ruta del avatar del usuario."""
        usuario = self._repo_usuario.obtener_por_id(dto.id_usuario)
        if not usuario:
            raise UsuarioNoEncontradoError()

        usuario_actualizado = UsuarioEntidad(
            id_usuario=usuario.id_usuario,
            username=usuario.username,
            nombre_completo=usuario.nombre_completo,
            email=usuario.email,
            email_verificado=usuario.email_verificado,
            id_rol=usuario.id_rol,
            estado_usuario=usuario.estado_usuario,
            usa_2fa=usuario.usa_2fa,
            avatar=dto.avatar,
            fecha_creacion=usuario.fecha_creacion,
            ultimo_acceso=usuario.ultimo_acceso,
            motivo_estado=usuario.motivo_estado,
        )
        guardado = self._repo_usuario.actualizar(usuario_actualizado)

        self._auditoria.registrar(RegistrarEventoDTO(
            tipo_evento=TipoEvento.CAMBIO_ESTADO,
            severidad=SeveridadEvento.BAJA,
            resultado=ResultadoEvento.EXITO,
            ip_origen=ip_origen,
            id_usuario=dto.id_usuario,
            detalle="Avatar de usuario actualizado.",
        ))

        return self._mapear_usuario_response(guardado)

    def _mapear_usuario_response(self, usuario: UsuarioEntidad) -> UsuarioResponseDTO:
        """Convierte una entidad de usuario en el DTO de respuesta."""
        return UsuarioResponseDTO(
            id_usuario=usuario.id_usuario,
            username=usuario.username,
            nombre_completo=usuario.nombre_completo,
            email=usuario.email,
            email_verificado=usuario.email_verificado,
            id_rol=usuario.id_rol,
            nombre_rol=usuario.nombre_rol.value if usuario.nombre_rol else "",
            estado_usuario=usuario.estado_usuario.value,
            usa_2fa=usuario.usa_2fa,
            avatar=f"{self._media_base_url}{usuario.avatar}" if usuario.avatar else None,
            fecha_creacion=usuario.fecha_creacion.isoformat() if usuario.fecha_creacion else None,
            ultimo_acceso=usuario.ultimo_acceso.isoformat() if usuario.ultimo_acceso else None,
            motivo_estado=usuario.motivo_estado,
        )
