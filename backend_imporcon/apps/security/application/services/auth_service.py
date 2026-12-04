"""
Servicio de autenticación.

Orquesta todos los flujos relacionados con el acceso al sistema:
- Login con usuario y contraseña
- Verificación del segundo factor (OTP)
- Cierre de sesión
- Recuperación y cambio de contraseña

Principio SOLID aplicado:
    - Single Responsibility: este servicio solo maneja autenticación.
    - Dependency Inversion: depende de interfaces, nunca de implementaciones concretas.
"""

from datetime import datetime, timezone

from apps.security.application.interfaces import (
    IRepositorioUsuario, IRepositorioCredencial, IRepositorioOTP,
    IRepositorioTokenSesion, IRepositorioHistorialPassword,
    IRepositorioPolitica, IHasheadorContrasena, IGeneradorJWT,
    IGeneradorOTP, IEnviadorEmail, IRegistradorAuditoria,
    IValidadorCaptcha, ILimitadorTasa,
)
from apps.security.application.dtos.auth_dto import (
    LoginRequestDTO, VerificarOTPLoginDTO, LoginResponseDTO,
    SolicitudRecuperacionDTO, VerificarOTPRecuperacionDTO,
    CambiarContrasenaRecuperacionDTO, CambiarContrasenaDTO,
    RefrescarTokenDTO, RefrescarTokenResponseDTO,
)
from apps.security.application.dtos.session_dto import RegistrarSesionDTO
from apps.security.application.dtos.audit_dto import RegistrarEventoDTO
from apps.security.domain.constants import (
    TipoOTP, EstadoUsuario, TipoEvento, SeveridadEvento, ResultadoEvento, AlgoritmoHash
)
from apps.security.domain.exceptions import (
    CredencialesInvalidasError, CuentaBloqueadaError, CuentaInactivaError,
    OTPInvalidoError, OTPExpiradoError, OTPYaUsadoError, OTPMaxIntentosError,
    TokenInvalidoError, SesionRevocadaError, SesionExpiradaError,
    ContrasenaReutilizadaError, CambioPasswordRequeridoError,
    CaptchaInvalidoError, RateLimitExcedidoError, UsuarioNoEncontradoError,
)
from apps.security.domain.validators import ValidadorContrasena, ValidadorEmail
from apps.security.domain.entities import OTPEntidad, TokenSesionEntidad
from apps.security.domain.secret_hash import hashear_secreto, secreto_coincide


import hashlib
import secrets


def _hashear_token(token: str) -> str:
    """Genera un hash SHA-256 del token para almacenamiento seguro."""
    return hashlib.sha256(token.encode()).hexdigest()


def _enmascarar_email(email: str) -> str:
    """Enmascara el email para mostrar en respuestas. Ej: em***@gmail.com"""
    partes = email.split("@")
    if len(partes) != 2:
        return "***"
    local = partes[0]
    dominio = partes[1]
    if len(local) <= 2:
        return f"{'*' * len(local)}@{dominio}"
    return f"{local[:2]}{'*' * (len(local) - 2)}@{dominio}"


class AutenticacionService:
    """
    Servicio de autenticación del sistema IMPORCON.
    Recibe todas sus dependencias por inyección en el constructor.
    """

    def __init__(
        self,
        repo_usuario: IRepositorioUsuario,
        repo_credencial: IRepositorioCredencial,
        repo_otp: IRepositorioOTP,
        repo_token: IRepositorioTokenSesion,
        repo_historial: IRepositorioHistorialPassword,
        repo_politica: IRepositorioPolitica,
        hasheador: IHasheadorContrasena,
        generador_jwt: IGeneradorJWT,
        generador_otp: IGeneradorOTP,
        enviador_email: IEnviadorEmail,
        registrador_auditoria: IRegistradorAuditoria,
        validador_captcha: IValidadorCaptcha,
        limitador_tasa: ILimitadorTasa,
    ):
        self._repo_usuario = repo_usuario
        self._repo_credencial = repo_credencial
        self._repo_otp = repo_otp
        self._repo_token = repo_token
        self._repo_historial = repo_historial
        self._repo_politica = repo_politica
        self._hasheador = hasheador
        self._generador_jwt = generador_jwt
        self._generador_otp = generador_otp
        self._enviador_email = enviador_email
        self._auditoria = registrador_auditoria
        self._captcha = validador_captcha
        self._rate_limiter = limitador_tasa

    def iniciar_sesion(self, dto: LoginRequestDTO, ip_origen: str, user_agent: str = "") -> 'IniciarSesionFase1ResponseDTO':
        """
        Fase 1 del login: valida CAPTCHA, credenciales y estado de cuenta.
        Si requiere 2FA, genera y envía un OTP al correo del usuario.
        Si no requiere 2FA, inicia la sesión directamente.
        """
        politica = self._repo_politica.obtener()

        # 1. Validar CAPTCHA (Cloudflare Turnstile)
        if not self._captcha.validar(dto.captcha_token, ip_origen):
            raise CaptchaInvalidoError()

        # 2. Rate limiting por username (previene fuerza bruta antes del bloqueo de cuenta)
        clave_rate = f"login:{dto.username}"
        self._rate_limiter.verificar_y_registrar(
            clave=clave_rate,
            limite=politica.max_intentos_login * 2,
            ventana_segundos=politica.duracion_bloqueo_min * 60,
        )

        # 3. Buscar usuario por username
        usuario = self._repo_usuario.obtener_por_username(dto.username)
        if not usuario:
            self._auditoria.registrar(RegistrarEventoDTO(
                tipo_evento=TipoEvento.LOGIN,
                severidad=SeveridadEvento.MEDIA,
                resultado=ResultadoEvento.FALLA,
                ip_origen=ip_origen,
                detalle=f"Intento de login con username inexistente: {dto.username}",
            ))
            raise CredencialesInvalidasError()

        # 4. Verificar estado de la cuenta
        if usuario.estado_usuario == EstadoUsuario.BLOQUEADO:
            raise CuentaBloqueadaError("La cuenta fue bloqueada administrativamente.")
        if usuario.estado_usuario != EstadoUsuario.ACTIVO:
            raise CuentaInactivaError()

        # 5. Verificar bloqueo temporal de credenciales
        credencial = self._repo_credencial.obtener_por_usuario(usuario.id_usuario)
        if not credencial:
            raise CredencialesInvalidasError()

        ahora = datetime.now(timezone.utc)
        if credencial.bloqueado_hasta and credencial.bloqueado_hasta > ahora:
            raise CuentaBloqueadaError(
                bloqueado_hasta=credencial.bloqueado_hasta
            )

        # 6. Verificar contraseña
        if not self._hasheador.verificar(dto.contrasena, credencial.password_hash):
            nuevos_intentos = self._repo_credencial.incrementar_intentos_fallidos(usuario.id_usuario)
            if nuevos_intentos >= politica.max_intentos_login:
                from datetime import timedelta
                desbloqueo = ahora + timedelta(minutes=politica.duracion_bloqueo_min)
                self._repo_credencial.establecer_bloqueo(usuario.id_usuario, desbloqueo)
                self._auditoria.registrar(RegistrarEventoDTO(
                    tipo_evento=TipoEvento.BLOQUEO,
                    severidad=SeveridadEvento.ALTA,
                    resultado=ResultadoEvento.FALLA,
                    ip_origen=ip_origen,
                    id_usuario=usuario.id_usuario,
                    detalle=f"Cuenta bloqueada por {politica.duracion_bloqueo_min} minutos tras {nuevos_intentos} intentos fallidos.",
                ))
                raise CuentaBloqueadaError(bloqueado_hasta=desbloqueo)

            self._auditoria.registrar(RegistrarEventoDTO(
                tipo_evento=TipoEvento.LOGIN,
                severidad=SeveridadEvento.MEDIA,
                resultado=ResultadoEvento.FALLA,
                ip_origen=ip_origen,
                id_usuario=usuario.id_usuario,
                detalle=f"Contraseña incorrecta. Intento {nuevos_intentos}/{politica.max_intentos_login}.",
            ))
            raise CredencialesInvalidasError()

        # 7. Resetear contador de intentos tras contraseña correcta
        self._repo_credencial.resetear_intentos_fallidos(usuario.id_usuario)
        self._rate_limiter.resetear(clave_rate)

        # 8. Verificar si usa 2FA
        if usuario.usa_2fa:
            # Rate limiting para generación de OTP de login.
            # Previene que un atacante con credenciales válidas inunde el
            # correo del usuario con códigos OTP (OTP flooding).
            # Límite: 3 solicitudes de OTP por usuario cada 10 minutos.
            clave_rate_otp = f"otp_login:{usuario.id_usuario}"
            self._rate_limiter.verificar_y_registrar(
                clave=clave_rate_otp,
                limite=3,
                ventana_segundos=600,  # 10 minutos
            )

            # Generar y enviar OTP de login
            self._repo_otp.invalidar_anteriores(usuario.id_usuario, TipoOTP.LOGIN)
            from datetime import timedelta
            codigo = self._generador_otp.generar()
            ahora = datetime.now(timezone.utc)
            otp_entidad = OTPEntidad(
                id_otp=0,
                id_usuario=usuario.id_usuario,
                codigo=hashear_secreto(codigo),
                tipo=TipoOTP.LOGIN,
                fecha_creacion=ahora,
                fecha_expiracion=ahora + timedelta(minutes=politica.vigencia_otp_min),
                usado=False,
                intentos_fallidos=0,
            )
            self._repo_otp.crear(otp_entidad)
            self._enviador_email.enviar_otp(
                email_destino=usuario.email,
                codigo=codigo,
                tipo="LOGIN",
                expira_min=politica.vigencia_otp_min,
            )

            self._auditoria.registrar(RegistrarEventoDTO(
                tipo_evento=TipoEvento.OTP_GENERADO,
                severidad=SeveridadEvento.BAJA,
                resultado=ResultadoEvento.EXITO,
                ip_origen=ip_origen,
                id_usuario=usuario.id_usuario,
                detalle="OTP de login generado y enviado por correo.",
            ))

            from apps.security.application.dtos.auth_dto import IniciarSesionFase1ResponseDTO
            return IniciarSesionFase1ResponseDTO(
                requiere_otp=True,
                id_usuario=usuario.id_usuario,
                email_enmascarado=_enmascarar_email(usuario.email),
                expira_en_minutos=politica.vigencia_otp_min,
            )
        else:
            # Flujo de login directo (sin OTP)
            self._asegurar_cupo_sesion(usuario.id_usuario, politica.max_sesiones_activas)
            payload = {
                "id_usuario": usuario.id_usuario,
                "username": usuario.username,
                "id_rol": usuario.id_rol,
                "nombre_rol": usuario.nombre_rol.value if usuario.nombre_rol else "",
            }
            duracion_refresh_dias = (
                politica.tiempo_expiracion_refresh_token_recordarme
                if dto.recordarme
                else politica.tiempo_expiracion_refresh_token
            )
            refresh_token = self._generador_jwt.generar_refresh_token(
                payload, dto.recordarme, duracion_refresh_dias
            )

            # Registrar sesión
            token_hash = _hashear_token(refresh_token)
            from datetime import timedelta
            ahora = datetime.now(timezone.utc)
            expiracion_refresh = (
                ahora + timedelta(days=politica.tiempo_expiracion_refresh_token_recordarme)
                if dto.recordarme
                else ahora + timedelta(days=politica.tiempo_expiracion_refresh_token)
            )
            from apps.security.domain.entities import TokenSesionEntidad
            from apps.security.domain.constants import EstadoToken
            token_sesion = TokenSesionEntidad(
                id_token=0,
                id_usuario=usuario.id_usuario,
                token_hash=token_hash,
                ip_origen=ip_origen,
                user_agent=user_agent,
                fecha_creacion=ahora,
                fecha_expiracion=expiracion_refresh,
                ultimo_uso=ahora,
                estado_token=EstadoToken.ACTIVO,
            )
            sesion_guardada = self._repo_token.crear(token_sesion)
            access_token = self._generador_jwt.generar_access_token(
                {**payload, "sid": sesion_guardada.id_token},
                politica.tiempo_expiracion_access_token,
            )

            # Actualizar último acceso
            self._repo_usuario.actualizar_ultimo_acceso(usuario.id_usuario, ahora)

            self._auditoria.registrar(RegistrarEventoDTO(
                tipo_evento=TipoEvento.LOGIN,
                severidad=SeveridadEvento.BAJA,
                resultado=ResultadoEvento.EXITO,
                ip_origen=ip_origen,
                id_usuario=usuario.id_usuario,
                detalle="Login exitoso directo (sin 2FA).",
            ))

            from apps.security.application.dtos.auth_dto import IniciarSesionFase1ResponseDTO
            return IniciarSesionFase1ResponseDTO(
                requiere_otp=False,
                id_usuario=usuario.id_usuario,
                username=usuario.username,
                nombre_completo=usuario.nombre_completo,
                nombre_rol=usuario.nombre_rol.value if usuario.nombre_rol else "",
                access_token=access_token,
                refresh_token=refresh_token,
                access_token_expiry_segundos=self._generador_jwt.obtener_expiracion_access(
                    politica.tiempo_expiracion_access_token
                ),
                refresh_token_expiry_segundos=self._generador_jwt.obtener_expiracion_refresh(
                    dto.recordarme, duracion_refresh_dias
                ),
                requiere_cambio_password=credencial.requiere_cambio_password,
            )

    def verificar_otp_login(
        self, dto: VerificarOTPLoginDTO, ip_origen: str, user_agent: str
    ) -> LoginResponseDTO:
        """
        Fase 2 del login: valida el OTP y emite access + refresh token.
        Controla sesiones simultáneas y registra la nueva sesión.
        """
        politica = self._repo_politica.obtener()
        usuario = self._repo_usuario.obtener_por_id(dto.id_usuario)
        if not usuario:
            raise UsuarioNoEncontradoError()
        if usuario.estado_usuario == EstadoUsuario.BLOQUEADO:
            raise CuentaBloqueadaError("La cuenta fue bloqueada administrativamente.")
        if usuario.estado_usuario != EstadoUsuario.ACTIVO:
            raise CuentaInactivaError()

        # 1. Validar OTP
        otp = self._repo_otp.obtener_activo(dto.id_usuario, TipoOTP.LOGIN)
        if not otp:
            raise OTPInvalidoError()

        ahora = datetime.now(timezone.utc)
        if otp.fecha_expiracion < ahora:
            raise OTPExpiradoError()

        if otp.usado:
            raise OTPYaUsadoError()

        if not secreto_coincide(dto.codigo_otp, otp.codigo):
            nuevos_intentos = self._repo_otp.incrementar_intentos(otp.id_otp)
            if nuevos_intentos >= politica.max_intentos_otp:
                self._repo_otp.marcar_usado(otp.id_otp)
                self._auditoria.registrar(RegistrarEventoDTO(
                    tipo_evento=TipoEvento.OTP_FALLIDO,
                    severidad=SeveridadEvento.ALTA,
                    resultado=ResultadoEvento.FALLA,
                    ip_origen=ip_origen,
                    id_usuario=dto.id_usuario,
                    detalle=f"OTP de login invalidado por superar {politica.max_intentos_otp} intentos.",
                ))
                raise OTPMaxIntentosError()
            raise OTPInvalidoError()

        # 2. Marcar OTP como usado
        self._repo_otp.marcar_usado(otp.id_otp)

        # 3. Control de sesiones simultáneas
        self._asegurar_cupo_sesion(dto.id_usuario, politica.max_sesiones_activas)

        # 4. Generar tokens JWT
        payload = {
            "id_usuario": usuario.id_usuario,
            "username": usuario.username,
            "id_rol": usuario.id_rol,
            "nombre_rol": usuario.nombre_rol.value if usuario.nombre_rol else "",
        }
        duracion_refresh_dias = (
            politica.tiempo_expiracion_refresh_token_recordarme
            if dto.recordarme
            else politica.tiempo_expiracion_refresh_token
        )
        refresh_token = self._generador_jwt.generar_refresh_token(
            payload, dto.recordarme, duracion_refresh_dias
        )

        # 5. Registrar sesión
        token_hash = _hashear_token(refresh_token)
        from datetime import timedelta
        expiracion_refresh = (
            ahora + timedelta(days=politica.tiempo_expiracion_refresh_token_recordarme)
            if dto.recordarme
            else ahora + timedelta(days=politica.tiempo_expiracion_refresh_token)
        )
        token_sesion = TokenSesionEntidad(
            id_token=0,
            id_usuario=dto.id_usuario,
            token_hash=token_hash,
            ip_origen=ip_origen,
            user_agent=user_agent,
            fecha_creacion=ahora,
            fecha_expiracion=expiracion_refresh,
            ultimo_uso=ahora,
            estado_token=__import__(
                'apps.security.domain.constants', fromlist=['EstadoToken']
            ).EstadoToken.ACTIVO,
        )
        sesion_guardada = self._repo_token.crear(token_sesion)
        access_token = self._generador_jwt.generar_access_token(
            {**payload, "sid": sesion_guardada.id_token},
            politica.tiempo_expiracion_access_token,
        )

        # 6. Actualizar último acceso
        self._repo_usuario.actualizar_ultimo_acceso(dto.id_usuario, ahora)

        self._auditoria.registrar(RegistrarEventoDTO(
            tipo_evento=TipoEvento.LOGIN,
            severidad=SeveridadEvento.BAJA,
            resultado=ResultadoEvento.EXITO,
            ip_origen=ip_origen,
            id_usuario=dto.id_usuario,
            detalle="Login exitoso con 2FA.",
        ))

        credencial = self._repo_credencial.obtener_por_usuario(dto.id_usuario)

        return LoginResponseDTO(
            id_usuario=usuario.id_usuario,
            username=usuario.username,
            nombre_completo=usuario.nombre_completo,
            nombre_rol=usuario.nombre_rol.value if usuario.nombre_rol else "",
            access_token=access_token,
            refresh_token=refresh_token,
            access_token_expiry_segundos=self._generador_jwt.obtener_expiracion_access(
                politica.tiempo_expiracion_access_token
            ),
            refresh_token_expiry_segundos=self._generador_jwt.obtener_expiracion_refresh(
                dto.recordarme, duracion_refresh_dias
            ),
            requiere_cambio_password=credencial.requiere_cambio_password,
        )

    def _asegurar_cupo_sesion(self, id_usuario: int, max_sesiones: int) -> None:
        """Revoca las sesiones mÃ¡s antiguas hasta dejar espacio para una nueva."""
        while self._repo_token.contar_activas_por_usuario(id_usuario) >= max_sesiones:
            sesion_antigua = self._repo_token.obtener_sesion_mas_antigua(id_usuario)
            if not sesion_antigua:
                break
            self._repo_token.revocar(
                sesion_antigua.id_token,
                motivo="LIMITE_SESIONES",
            )

    def cerrar_sesion(self, token_hash: str, id_usuario: int, ip_origen: str) -> None:
        """Revoca el refresh token de la sesión actual."""
        token = self._repo_token.obtener_por_hash(token_hash)
        if token and token.id_usuario == id_usuario:
            self._repo_token.revocar(
                token.id_token,
                motivo="CIERRE_USUARIO",
                revocada_por_id=id_usuario,
            )
        self._auditoria.registrar(RegistrarEventoDTO(
            tipo_evento=TipoEvento.LOGOUT,
            severidad=SeveridadEvento.BAJA,
            resultado=ResultadoEvento.EXITO,
            ip_origen=ip_origen,
            id_usuario=id_usuario,
            detalle="Cierre de sesión exitoso.",
        ))

    def solicitar_recuperacion(self, dto: SolicitudRecuperacionDTO, ip_origen: str) -> dict:
        """
        Solicita recuperación de contraseña.
        Valida CAPTCHA, aplica rate limiting, y envía OTP al correo.
        Si el email no existe, no se revela (respuesta genérica por seguridad).
        """
        politica = self._repo_politica.obtener()

        # Validar CAPTCHA
        if not self._captcha.validar(dto.captcha_token, ip_origen):
            raise CaptchaInvalidoError()

        # Rate limiting por email
        email_normalizado = ValidadorEmail.normalizar(dto.email)
        clave_rate = f"recuperacion:{email_normalizado}"
        self._rate_limiter.verificar_y_registrar(
            clave=clave_rate,
            limite=3,
            ventana_segundos=3600,  # 3 intentos por hora
        )

        usuario = self._repo_usuario.obtener_por_email(email_normalizado)
        # Por seguridad, se responde igual si el email existe o no
        if not usuario:
            return {
                "email_enmascarado": _enmascarar_email(email_normalizado),
                "expira_en_minutos": politica.vigencia_otp_min,
            }

        from datetime import timedelta
        ahora = datetime.now(timezone.utc)
        self._repo_otp.invalidar_anteriores(usuario.id_usuario, TipoOTP.RECUPERACION)
        codigo = self._generador_otp.generar()
        otp_entidad = OTPEntidad(
            id_otp=0,
            id_usuario=usuario.id_usuario,
            codigo=hashear_secreto(codigo),
            tipo=TipoOTP.RECUPERACION,
            fecha_creacion=ahora,
            fecha_expiracion=ahora + timedelta(minutes=politica.vigencia_otp_min),
            usado=False,
            intentos_fallidos=0,
        )
        self._repo_otp.crear(otp_entidad)
        self._enviador_email.enviar_recuperacion(
            email_destino=usuario.email,
            nombre=usuario.nombre_completo,
            codigo=codigo,
            expira_min=politica.vigencia_otp_min,
        )

        self._auditoria.registrar(RegistrarEventoDTO(
            tipo_evento=TipoEvento.RECUPERACION_PASSWORD,
            severidad=SeveridadEvento.MEDIA,
            resultado=ResultadoEvento.EXITO,
            ip_origen=ip_origen,
            id_usuario=usuario.id_usuario,
            detalle="OTP de recuperación de contraseña enviado.",
        ))

        return {
            "email_enmascarado": _enmascarar_email(usuario.email),
            "expira_en_minutos": politica.vigencia_otp_min,
        }

    def cambiar_contrasena_recuperacion(
        self, dto: CambiarContrasenaRecuperacionDTO, ip_origen: str
    ) -> None:
        """Establece nueva contraseña tras el flujo de recuperación."""
        politica = self._repo_politica.obtener()
        email_normalizado = ValidadorEmail.normalizar(dto.email)
        usuario = self._repo_usuario.obtener_por_email(email_normalizado)
        if not usuario:
            raise CredencialesInvalidasError()

        # Validar OTP de recuperación
        otp = self._repo_otp.obtener_activo(usuario.id_usuario, TipoOTP.RECUPERACION)
        if not otp or otp.usado:
            raise OTPInvalidoError()
        ahora = datetime.now(timezone.utc)
        if otp.fecha_expiracion < ahora:
            raise OTPExpiradoError()
        if not secreto_coincide(dto.codigo_otp, otp.codigo):
            nuevos_intentos = self._repo_otp.incrementar_intentos(otp.id_otp)
            if nuevos_intentos >= politica.max_intentos_otp:
                self._repo_otp.marcar_usado(otp.id_otp)
                raise OTPMaxIntentosError()
            raise OTPInvalidoError()

        # Validar que las contraseñas coincidan
        if dto.nueva_contrasena != dto.confirmar_contrasena:
            from apps.security.domain.exceptions import ContrasenaDebilError
            raise ContrasenaDebilError("Las contraseñas no coinciden.")

        # Validar complejidad de la nueva contraseña
        historial = self._repo_historial.obtener_ultimos(usuario.id_usuario, 5)
        ValidadorContrasena.validar(
            contrasena=dto.nueva_contrasena,
            username=usuario.username,
            email=usuario.email,
            longitud_min=politica.longitud_min_password,
            historial_hashes=[h.password_hash for h in historial],
            verificador_hash=self._hasheador.verificar,
        )

        # Actualizar contraseña
        nuevo_hash = self._hasheador.hashear(dto.nueva_contrasena)
        credencial = self._repo_credencial.obtener_por_usuario(usuario.id_usuario)
        from apps.security.domain.entities import CredencialEntidad
        credencial_actualizada = CredencialEntidad(
            id_credencial=credencial.id_credencial,
            id_usuario=credencial.id_usuario,
            password_hash=nuevo_hash,
            algoritmo_hash=AlgoritmoHash.ARGON2,
            fecha_ultima_actualizacion=ahora,
            intentos_fallidos=0,
            bloqueado_hasta=None,
            requiere_cambio_password=False,
        )
        self._repo_credencial.actualizar(credencial_actualizada)
        self._repo_historial.registrar(usuario.id_usuario, nuevo_hash)
        self._repo_otp.marcar_usado(otp.id_otp)
        self._repo_token.revocar_todos_por_usuario(
            usuario.id_usuario,
            motivo="RECUPERACION_PASSWORD",
            revocada_por_id=usuario.id_usuario,
        )

        self._auditoria.registrar(RegistrarEventoDTO(
            tipo_evento=TipoEvento.CAMBIO_PASSWORD,
            severidad=SeveridadEvento.MEDIA,
            resultado=ResultadoEvento.EXITO,
            ip_origen=ip_origen,
            id_usuario=usuario.id_usuario,
            detalle="Contraseña cambiada exitosamente por flujo de recuperación.",
        ))

    def cambiar_contrasena(self, dto: CambiarContrasenaDTO, ip_origen: str) -> None:
        """Cambio de contraseña estando autenticado."""
        politica = self._repo_politica.obtener()
        credencial = self._repo_credencial.obtener_por_usuario(dto.id_usuario)
        usuario = self._repo_usuario.obtener_por_id(dto.id_usuario)

        # Verificar contraseña actual
        if not self._hasheador.verificar(dto.contrasena_actual, credencial.password_hash):
            raise CredencialesInvalidasError("La contraseña actual es incorrecta.")

        # Validar que las contraseñas coincidan
        if dto.nueva_contrasena != dto.confirmar_contrasena:
            from apps.security.domain.exceptions import ContrasenaDebilError
            raise ContrasenaDebilError("Las contraseñas no coinciden.")

        # Validar complejidad
        historial = self._repo_historial.obtener_ultimos(dto.id_usuario, 5)
        ValidadorContrasena.validar(
            contrasena=dto.nueva_contrasena,
            username=usuario.username,
            email=usuario.email,
            longitud_min=politica.longitud_min_password,
            historial_hashes=[h.password_hash for h in historial],
            verificador_hash=self._hasheador.verificar,
        )

        # Actualizar
        ahora = datetime.now(timezone.utc)
        nuevo_hash = self._hasheador.hashear(dto.nueva_contrasena)
        from apps.security.domain.entities import CredencialEntidad
        credencial_actualizada = CredencialEntidad(
            id_credencial=credencial.id_credencial,
            id_usuario=dto.id_usuario,
            password_hash=nuevo_hash,
            algoritmo_hash=AlgoritmoHash.ARGON2,
            fecha_ultima_actualizacion=ahora,
            intentos_fallidos=0,
            bloqueado_hasta=None,
            requiere_cambio_password=False,
        )
        self._repo_credencial.actualizar(credencial_actualizada)
        self._repo_historial.registrar(dto.id_usuario, nuevo_hash)
        if dto.id_sesion_actual is None:
            self._repo_token.revocar_todos_por_usuario(
                dto.id_usuario,
                motivo="CAMBIO_PASSWORD",
                revocada_por_id=dto.id_usuario,
            )
        else:
            self._repo_token.revocar_otros_por_usuario(
                dto.id_usuario,
                dto.id_sesion_actual,
                motivo="CAMBIO_PASSWORD",
                revocada_por_id=dto.id_usuario,
            )

        self._auditoria.registrar(RegistrarEventoDTO(
            tipo_evento=TipoEvento.CAMBIO_PASSWORD,
            severidad=SeveridadEvento.MEDIA,
            resultado=ResultadoEvento.EXITO,
            ip_origen=ip_origen,
            id_usuario=dto.id_usuario,
            detalle="Contraseña cambiada exitosamente por el usuario autenticado.",
        ))

    def refrescar_token(self, dto: RefrescarTokenDTO, ip_origen: str) -> RefrescarTokenResponseDTO:
        """Renueva el access token usando el refresh token."""
        politica = self._repo_politica.obtener()
        try:
            payload = self._generador_jwt.validar_token(dto.refresh_token)
        except Exception:
            raise TokenInvalidoError()
        if payload.get("tipo") != "refresh":
            raise TokenInvalidoError("El token proporcionado no es un refresh token.")

        token_hash = _hashear_token(dto.refresh_token)
        token_sesion = self._repo_token.obtener_por_hash(token_hash)
        if not token_sesion:
            raise SesionRevocadaError()
        if token_sesion.id_usuario != payload.get("id_usuario"):
            raise TokenInvalidoError()

        from apps.security.domain.constants import EstadoToken
        if token_sesion.estado_token != EstadoToken.ACTIVO:
            raise SesionRevocadaError()

        ahora = datetime.now(timezone.utc)
        if token_sesion.fecha_expiracion < ahora:
            raise SesionExpiradaError()

        # Verificar que el usuario siga activo
        usuario = self._repo_usuario.obtener_por_id(payload["id_usuario"])
        if not usuario or usuario.estado_usuario != EstadoUsuario.ACTIVO:
            raise CuentaInactivaError()

        # Verificar cierre por inactividad.
        # Si el tiempo transcurrido desde el último uso supera el límite
        # configurado en la política, la sesión se considera expirada por
        # inactividad, independientemente de la expiración absoluta del token.
        from datetime import timedelta
        limite_inactividad = timedelta(minutes=politica.tiempo_inactividad_min)
        if (ahora - token_sesion.ultimo_uso) > limite_inactividad:
            # Revocar el token para que no pueda usarse de nuevo
            self._repo_token.revocar(
                token_sesion.id_token,
                motivo="INACTIVIDAD",
            )
            raise SesionExpiradaError("Sesión cerrada por inactividad.")

        # Actualizar último uso de la sesión
        self._repo_token.actualizar_ultimo_uso(token_sesion.id_token, ahora)

        payload_actual = {
            "id_usuario": usuario.id_usuario,
            "username": usuario.username,
            "id_rol": usuario.id_rol,
            "nombre_rol": usuario.nombre_rol.value if usuario.nombre_rol else "",
            "sid": token_sesion.id_token,
        }
        nuevo_access = self._generador_jwt.generar_access_token(
            payload_actual, politica.tiempo_expiracion_access_token
        )
        return RefrescarTokenResponseDTO(
            access_token=nuevo_access,
            access_token_expiry_segundos=self._generador_jwt.obtener_expiracion_access(
                politica.tiempo_expiracion_access_token
            ),
        )
