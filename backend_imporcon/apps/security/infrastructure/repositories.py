"""
Implementaciones de las interfaces de repositorio.

Cada clase implementa el contrato definido en application/interfaces.py
usando Django ORM. Esta es la única capa que accede directamente a la BD.

Principio SOLID aplicado:
    - Liskov Substitution: cada repositorio puede reemplazarse por otro
      (ej. para tests) sin que los servicios lo noten.
    - Single Responsibility: un repositorio por tabla/entidad.
"""

from datetime import datetime, timezone
from typing import List, Optional

from apps.security.application.interfaces import (
    IRepositorioUsuario, IRepositorioCredencial, IRepositorioHistorialPassword,
    IRepositorioOTP, IRepositorioTokenSesion, IRepositorioRol,
    IRepositorioPermiso, IRepositorioPolitica, IRepositorioAuditoria,
)
from apps.security.domain.entities import (
    UsuarioEntidad, CredencialEntidad, HistorialPasswordEntidad,
    OTPEntidad, TokenSesionEntidad, RolEntidad, PermisoEntidad,
    PoliticaSeguridadEntidad, AuditoriaEventoEntidad,
)
from apps.security.domain.constants import (
    EstadoUsuario, NombreRol, TipoOTP, EstadoToken,
    TipoPermiso, TipoEvento, SeveridadEvento, ResultadoEvento, AlgoritmoHash,
)
from apps.security.domain.secret_hash import hashear_secreto
from apps.security.infrastructure.models import (
    ModeloUsuario, ModeloCredencial, ModeloHistorialPassword,
    ModeloOTPCodigo, ModeloTokenSesion, ModeloRol, ModeloPermiso,
    ModeloRolPermiso, ModeloPoliticaSeguridad, ModeloAuditoriaAcceso,
)


# ─── Mappers: Modelo ORM → Entidad de dominio ─────────────────────────────────

def _modelo_a_usuario(m: ModeloUsuario) -> UsuarioEntidad:
    return UsuarioEntidad(
        id_usuario=m.id_usuario,
        username=m.username,
        nombre_completo=m.nombre_completo,
        email=m.email,
        email_verificado=m.email_verificado,
        id_rol=m.id_rol_id,
        estado_usuario=EstadoUsuario(m.estado_usuario),
        usa_2fa=m.usa_2fa,
        avatar=m.avatar.name if m.avatar else None,
        fecha_creacion=m.fecha_creacion,
        ultimo_acceso=m.ultimo_acceso,
        motivo_estado=m.motivo_estado,
        nombre_rol=NombreRol(m.id_rol.nombre_rol) if m.id_rol else None,
    )


def _modelo_a_credencial(m: ModeloCredencial) -> CredencialEntidad:
    return CredencialEntidad(
        id_credencial=m.id_credencial,
        id_usuario=m.id_usuario_id,
        password_hash=m.password_hash,
        algoritmo_hash=AlgoritmoHash(m.algoritmo_hash),
        fecha_ultima_actualizacion=m.fecha_ultima_actualizacion,
        intentos_fallidos=m.intentos_fallidos,
        bloqueado_hasta=m.bloqueado_hasta,
        requiere_cambio_password=m.requiere_cambio_password,
    )


def _modelo_a_otp(m: ModeloOTPCodigo) -> OTPEntidad:
    return OTPEntidad(
        id_otp=m.id_otp,
        id_usuario=m.id_usuario_id,
        codigo=m.codigo,
        tipo=TipoOTP(m.tipo),
        fecha_creacion=m.fecha_creacion,
        fecha_expiracion=m.fecha_expiracion,
        usado=m.usado,
        intentos_fallidos=m.intentos_fallidos,
        contexto_hash=m.contexto_hash,
    )


def _modelo_a_token(m: ModeloTokenSesion) -> TokenSesionEntidad:
    return TokenSesionEntidad(
        id_token=m.id_token,
        id_usuario=m.id_usuario_id,
        token_hash=m.token_hash,
        ip_origen=m.ip_origen,
        user_agent=m.user_agent,
        fecha_creacion=m.fecha_creacion,
        fecha_expiracion=m.fecha_expiracion,
        ultimo_uso=m.ultimo_uso,
        estado_token=EstadoToken(m.estado_token),
        fecha_revocacion=m.fecha_revocacion,
        motivo_revocacion=m.motivo_revocacion,
        revocada_por_id=m.revocada_por_id,
    )


def _modelo_a_rol(m: ModeloRol) -> RolEntidad:
    return RolEntidad(
        id_rol=m.id_rol,
        nombre_rol=NombreRol(m.nombre_rol),
        descripcion=m.descripcion,
    )


def _modelo_a_permiso(m: ModeloPermiso) -> PermisoEntidad:
    return PermisoEntidad(
        id_permiso=m.id_permiso,
        nombre_permiso=m.nombre_permiso,
        recurso=m.recurso,
        tipo_permiso=TipoPermiso(m.tipo_permiso),
    )


def _modelo_a_politica(m: ModeloPoliticaSeguridad) -> PoliticaSeguridadEntidad:
    return PoliticaSeguridadEntidad(
        id_politica=m.id_politica,
        max_intentos_login=m.max_intentos_login,
        duracion_bloqueo_min=m.duracion_bloqueo_min,
        longitud_min_password=m.longitud_min_password,
        vigencia_otp_min=m.vigencia_otp_min,
        max_intentos_otp=m.max_intentos_otp,
        max_sesiones_activas=m.max_sesiones_activas,
        tiempo_inactividad_min=m.tiempo_inactividad_min,
        tiempo_expiracion_access_token=m.tiempo_expiracion_access_token,
        tiempo_expiracion_refresh_token=m.tiempo_expiracion_refresh_token,
        tiempo_expiracion_refresh_token_recordarme=m.tiempo_expiracion_refresh_token_recordarme,
    )


def _modelo_a_auditoria(m: ModeloAuditoriaAcceso) -> AuditoriaEventoEntidad:
    username = m.actor_username
    try:
        if m.id_usuario_id and m.id_usuario:
            username = m.id_usuario.username
    except Exception:
        pass

    return AuditoriaEventoEntidad(
        id_evento=m.id_evento,
        id_usuario=m.id_usuario_id,
        tipo_evento=TipoEvento(m.tipo_evento),
        severidad=SeveridadEvento(m.severidad),
        fecha_hora=m.fecha_hora,
        ip_origen=m.ip_origen or "",
        resultado=ResultadoEvento(m.resultado),
        detalle=m.detalle,
        username=username,
        modulo=m.modulo,
        tipo_objeto=m.tipo_objeto,
        objeto_id=m.objeto_id,
        motivo=m.motivo,
        cambios=m.cambios,
        contexto=m.contexto,
        id_correlacion=m.id_correlacion,
        actor_username=m.actor_username,
    )


# ─── Repositorios ─────────────────────────────────────────────────────────────

class RepositorioUsuario(IRepositorioUsuario):

    def obtener_por_id(self, id_usuario: int) -> Optional[UsuarioEntidad]:
        try:
            m = ModeloUsuario.objects.select_related("id_rol").get(id_usuario=id_usuario)
            return _modelo_a_usuario(m)
        except ModeloUsuario.DoesNotExist:
            return None

    def obtener_por_username(self, username: str) -> Optional[UsuarioEntidad]:
        try:
            m = ModeloUsuario.objects.select_related("id_rol").get(username=username)
            return _modelo_a_usuario(m)
        except ModeloUsuario.DoesNotExist:
            return None

    def obtener_por_email(self, email: str) -> Optional[UsuarioEntidad]:
        try:
            m = ModeloUsuario.objects.select_related("id_rol").get(email=email)
            return _modelo_a_usuario(m)
        except ModeloUsuario.DoesNotExist:
            return None

    def listar(self) -> List[UsuarioEntidad]:
        return [
            _modelo_a_usuario(m)
            for m in ModeloUsuario.objects.select_related("id_rol").all().order_by("username")
        ]

    def crear(self, usuario: UsuarioEntidad) -> UsuarioEntidad:
        m = ModeloUsuario.objects.create(
            username=usuario.username,
            nombre_completo=usuario.nombre_completo,
            email=usuario.email,
            email_verificado=usuario.email_verificado,
            id_rol_id=usuario.id_rol,
            estado_usuario=usuario.estado_usuario.value,
            motivo_estado=usuario.motivo_estado,
            usa_2fa=usuario.usa_2fa,
        )
        return _modelo_a_usuario(ModeloUsuario.objects.select_related("id_rol").get(id_usuario=m.id_usuario))

    def actualizar(self, usuario: UsuarioEntidad) -> UsuarioEntidad:
        ModeloUsuario.objects.filter(id_usuario=usuario.id_usuario).update(
            nombre_completo=usuario.nombre_completo,
            email=usuario.email,
            email_verificado=usuario.email_verificado,
            id_rol_id=usuario.id_rol,
            estado_usuario=usuario.estado_usuario.value,
            motivo_estado=usuario.motivo_estado,
            ultimo_acceso=usuario.ultimo_acceso,
            usa_2fa=usuario.usa_2fa,
            avatar=usuario.avatar,
            # En caso de subir, se usará el modelo directamente o se extenderá.
        )
        return self.obtener_por_id(usuario.id_usuario)

    def existe_username(self, username: str) -> bool:
        return ModeloUsuario.objects.filter(username=username).exists()

    def existe_email(self, email: str) -> bool:
        return ModeloUsuario.objects.filter(email=email).exists()

    def actualizar_ultimo_acceso(self, id_usuario: int, fecha: datetime) -> None:
        ModeloUsuario.objects.filter(id_usuario=id_usuario).update(ultimo_acceso=fecha)


class RepositorioCredencial(IRepositorioCredencial):

    def obtener_por_usuario(self, id_usuario: int) -> Optional[CredencialEntidad]:
        try:
            m = ModeloCredencial.objects.get(id_usuario_id=id_usuario)
            return _modelo_a_credencial(m)
        except ModeloCredencial.DoesNotExist:
            return None

    def crear(self, credencial: CredencialEntidad) -> CredencialEntidad:
        m = ModeloCredencial.objects.create(
            id_usuario_id=credencial.id_usuario,
            password_hash=credencial.password_hash,
            algoritmo_hash=credencial.algoritmo_hash.value,
            intentos_fallidos=credencial.intentos_fallidos,
            bloqueado_hasta=credencial.bloqueado_hasta,
            requiere_cambio_password=credencial.requiere_cambio_password,
        )
        return _modelo_a_credencial(m)

    def actualizar(self, credencial: CredencialEntidad) -> CredencialEntidad:
        ModeloCredencial.objects.filter(id_credencial=credencial.id_credencial).update(
            password_hash=credencial.password_hash,
            algoritmo_hash=credencial.algoritmo_hash.value,
            intentos_fallidos=credencial.intentos_fallidos,
            bloqueado_hasta=credencial.bloqueado_hasta,
            requiere_cambio_password=credencial.requiere_cambio_password,
        )
        return self.obtener_por_usuario(credencial.id_usuario)

    def incrementar_intentos_fallidos(self, id_usuario: int) -> int:
        from django.db.models import F
        ModeloCredencial.objects.filter(id_usuario_id=id_usuario).update(
            intentos_fallidos=F("intentos_fallidos") + 1
        )
        return ModeloCredencial.objects.get(id_usuario_id=id_usuario).intentos_fallidos

    def resetear_intentos_fallidos(self, id_usuario: int) -> None:
        ModeloCredencial.objects.filter(id_usuario_id=id_usuario).update(
            intentos_fallidos=0, bloqueado_hasta=None
        )

    def establecer_bloqueo(self, id_usuario: int, bloqueado_hasta: datetime) -> None:
        ModeloCredencial.objects.filter(id_usuario_id=id_usuario).update(
            bloqueado_hasta=bloqueado_hasta
        )


class RepositorioHistorialPassword(IRepositorioHistorialPassword):

    def obtener_ultimos(self, id_usuario: int, cantidad: int) -> List[HistorialPasswordEntidad]:
        modelos = ModeloHistorialPassword.objects.filter(
            id_usuario_id=id_usuario
        ).order_by("-fecha_cambio")[:cantidad]
        return [
            HistorialPasswordEntidad(
                id_historial=m.id_historial,
                id_usuario=m.id_usuario_id,
                password_hash=m.password_hash,
                fecha_cambio=m.fecha_cambio,
            )
            for m in modelos
        ]

    def registrar(self, id_usuario: int, password_hash: str) -> None:
        ModeloHistorialPassword.objects.create(
            id_usuario_id=id_usuario,
            password_hash=password_hash,
        )


class RepositorioOTP(IRepositorioOTP):

    def obtener_activo(self, id_usuario: int, tipo: TipoOTP) -> Optional[OTPEntidad]:
        ahora = datetime.now(timezone.utc)
        try:
            m = ModeloOTPCodigo.objects.filter(
                id_usuario_id=id_usuario,
                tipo=tipo.value,
                usado=False,
                fecha_expiracion__gt=ahora,
            ).latest("fecha_creacion")
            return _modelo_a_otp(m)
        except ModeloOTPCodigo.DoesNotExist:
            return None

    def obtener_por_token_activacion(self, token: str) -> Optional[OTPEntidad]:
        """Busca un token de activación por su valor exacto."""
        try:
            m = ModeloOTPCodigo.objects.get(
                codigo=hashear_secreto(token),
                tipo=TipoOTP.ACTIVACION.value,
                usado=False,
            )
            return _modelo_a_otp(m)
        except ModeloOTPCodigo.DoesNotExist:
            return None

    def crear(self, otp: OTPEntidad) -> OTPEntidad:
        m = ModeloOTPCodigo.objects.create(
            id_usuario_id=otp.id_usuario,
            codigo=otp.codigo,
            tipo=otp.tipo.value,
            fecha_expiracion=otp.fecha_expiracion,
            usado=False,
            intentos_fallidos=0,
            contexto_hash=otp.contexto_hash,
        )
        return _modelo_a_otp(m)

    def invalidar_anteriores(self, id_usuario: int, tipo: TipoOTP) -> None:
        ModeloOTPCodigo.objects.filter(
            id_usuario_id=id_usuario,
            tipo=tipo.value,
            usado=False,
        ).update(usado=True)

    def marcar_usado(self, id_otp: int) -> None:
        ModeloOTPCodigo.objects.filter(id_otp=id_otp).update(usado=True)

    def incrementar_intentos(self, id_otp: int) -> int:
        from django.db.models import F
        ModeloOTPCodigo.objects.filter(id_otp=id_otp).update(
            intentos_fallidos=F("intentos_fallidos") + 1
        )
        return ModeloOTPCodigo.objects.get(id_otp=id_otp).intentos_fallidos


class RepositorioTokenSesion(IRepositorioTokenSesion):

    def obtener_por_hash(self, token_hash: str) -> Optional[TokenSesionEntidad]:
        try:
            m = ModeloTokenSesion.objects.get(token_hash=token_hash)
            return _modelo_a_token(m)
        except ModeloTokenSesion.DoesNotExist:
            return None

    def obtener_por_id(self, id_token: int) -> Optional[TokenSesionEntidad]:
        try:
            return _modelo_a_token(ModeloTokenSesion.objects.get(id_token=id_token))
        except ModeloTokenSesion.DoesNotExist:
            return None

    def listar_activos_por_usuario(self, id_usuario: int) -> List[TokenSesionEntidad]:
        return [
            _modelo_a_token(m)
            for m in ModeloTokenSesion.objects.filter(
                id_usuario_id=id_usuario,
                estado_token=EstadoToken.ACTIVO.value,
                fecha_expiracion__gt=datetime.now(timezone.utc),
            ).order_by("-ultimo_uso")
        ]

    def crear(self, token_sesion: TokenSesionEntidad) -> TokenSesionEntidad:
        m = ModeloTokenSesion.objects.create(
            id_usuario_id=token_sesion.id_usuario,
            token_hash=token_sesion.token_hash,
            ip_origen=token_sesion.ip_origen,
            user_agent=token_sesion.user_agent,
            fecha_expiracion=token_sesion.fecha_expiracion,
            ultimo_uso=token_sesion.ultimo_uso,
            estado_token=EstadoToken.ACTIVO.value,
        )
        return _modelo_a_token(m)

    def revocar(
        self, id_token: int, motivo: str = "REVOCACION", revocada_por_id: int = None
    ) -> None:
        ModeloTokenSesion.objects.filter(id_token=id_token).update(
            estado_token=EstadoToken.REVOCADO.value,
            fecha_revocacion=datetime.now(timezone.utc),
            motivo_revocacion=motivo,
            revocada_por_id=revocada_por_id,
        )

    def revocar_todos_por_usuario(
        self, id_usuario: int, motivo: str = "REVOCACION_MASIVA",
        revocada_por_id: int = None,
    ) -> int:
        resultado = ModeloTokenSesion.objects.filter(
            id_usuario_id=id_usuario,
            estado_token=EstadoToken.ACTIVO.value,
        ).update(
            estado_token=EstadoToken.REVOCADO.value,
            fecha_revocacion=datetime.now(timezone.utc),
            motivo_revocacion=motivo,
            revocada_por_id=revocada_por_id,
        )
        return resultado

    def revocar_otros_por_usuario(
        self, id_usuario: int, id_sesion_actual: int,
        motivo: str = "REVOCACION_OTRAS", revocada_por_id: int = None,
    ) -> int:
        return ModeloTokenSesion.objects.filter(
            id_usuario_id=id_usuario,
            estado_token=EstadoToken.ACTIVO.value,
        ).exclude(id_token=id_sesion_actual).update(
            estado_token=EstadoToken.REVOCADO.value,
            fecha_revocacion=datetime.now(timezone.utc),
            motivo_revocacion=motivo,
            revocada_por_id=revocada_por_id,
        )

    def revocar_todas(
        self, motivo: str = "REVOCACION_GLOBAL", revocada_por_id: int = None
    ) -> int:
        resultado = ModeloTokenSesion.objects.filter(
            estado_token=EstadoToken.ACTIVO.value,
        ).update(
            estado_token=EstadoToken.REVOCADO.value,
            fecha_revocacion=datetime.now(timezone.utc),
            motivo_revocacion=motivo,
            revocada_por_id=revocada_por_id,
        )
        return resultado

    def obtener_sesion_mas_antigua(self, id_usuario: int) -> Optional[TokenSesionEntidad]:
        try:
            m = ModeloTokenSesion.objects.filter(
                id_usuario_id=id_usuario,
                estado_token=EstadoToken.ACTIVO.value,
                fecha_expiracion__gt=datetime.now(timezone.utc),
            ).earliest("ultimo_uso")
            return _modelo_a_token(m)
        except ModeloTokenSesion.DoesNotExist:
            return None

    def actualizar_ultimo_uso(self, id_token: int, fecha: datetime) -> None:
        ModeloTokenSesion.objects.filter(id_token=id_token).update(ultimo_uso=fecha)

    def contar_activas_por_usuario(self, id_usuario: int) -> int:
        return ModeloTokenSesion.objects.filter(
            id_usuario_id=id_usuario,
            estado_token=EstadoToken.ACTIVO.value,
            fecha_expiracion__gt=datetime.now(timezone.utc),
        ).count()


class RepositorioRol(IRepositorioRol):

    def obtener_por_id(self, id_rol: int) -> Optional[RolEntidad]:
        try:
            return _modelo_a_rol(ModeloRol.objects.get(id_rol=id_rol))
        except ModeloRol.DoesNotExist:
            return None

    def obtener_por_nombre(self, nombre_rol: str) -> Optional[RolEntidad]:
        try:
            return _modelo_a_rol(ModeloRol.objects.get(nombre_rol=nombre_rol))
        except ModeloRol.DoesNotExist:
            return None

    def listar(self) -> List[RolEntidad]:
        return [_modelo_a_rol(m) for m in ModeloRol.objects.all()]


class RepositorioPermiso(IRepositorioPermiso):

    def listar_por_rol(self, id_rol: int) -> List[PermisoEntidad]:
        ids = ModeloRolPermiso.objects.filter(
            id_rol_id=id_rol
        ).values_list("id_permiso_id", flat=True)
        return [
            _modelo_a_permiso(m)
            for m in ModeloPermiso.objects.filter(id_permiso__in=ids)
        ]

    def asignar_a_rol(self, id_rol: int, id_permiso: int) -> None:
        ModeloRolPermiso.objects.get_or_create(id_rol_id=id_rol, id_permiso_id=id_permiso)

    def revocar_de_rol(self, id_rol: int, id_permiso: int) -> None:
        ModeloRolPermiso.objects.filter(id_rol_id=id_rol, id_permiso_id=id_permiso).delete()

    def listar_todos(self) -> List[PermisoEntidad]:
        return [_modelo_a_permiso(m) for m in ModeloPermiso.objects.all()]


class RepositorioPolitica(IRepositorioPolitica):

    def obtener(self) -> Optional[PoliticaSeguridadEntidad]:
        try:
            m = ModeloPoliticaSeguridad.objects.get(id_politica=1)
        except ModeloPoliticaSeguridad.DoesNotExist:
            return None
        return _modelo_a_politica(m)

    def actualizar(self, politica: PoliticaSeguridadEntidad) -> PoliticaSeguridadEntidad:
        ModeloPoliticaSeguridad.objects.filter(id_politica=politica.id_politica).update(
            max_intentos_login=politica.max_intentos_login,
            duracion_bloqueo_min=politica.duracion_bloqueo_min,
            longitud_min_password=politica.longitud_min_password,
            vigencia_otp_min=politica.vigencia_otp_min,
            max_intentos_otp=politica.max_intentos_otp,
            max_sesiones_activas=politica.max_sesiones_activas,
            tiempo_inactividad_min=politica.tiempo_inactividad_min,
            tiempo_expiracion_access_token=politica.tiempo_expiracion_access_token,
            tiempo_expiracion_refresh_token=politica.tiempo_expiracion_refresh_token,
            tiempo_expiracion_refresh_token_recordarme=politica.tiempo_expiracion_refresh_token_recordarme,
        )
        return self.obtener()


class RepositorioAuditoria(IRepositorioAuditoria):

    def listar(self, filtros: dict):
        qs = ModeloAuditoriaAcceso.objects.select_related("id_usuario").all()
        if "id_usuario" in filtros:
            qs = qs.filter(id_usuario_id=filtros["id_usuario"])
        if "tipo_evento" in filtros:
            qs = qs.filter(tipo_evento=filtros["tipo_evento"])
        if "severidad" in filtros:
            qs = qs.filter(severidad=filtros["severidad"])
        if "resultado" in filtros:
            qs = qs.filter(resultado=filtros["resultado"])
        if "fecha_desde" in filtros:
            qs = qs.filter(fecha_hora__gte=filtros["fecha_desde"])
        if "fecha_hasta" in filtros:
            qs = qs.filter(fecha_hora__lte=filtros["fecha_hasta"])
        if "ip_origen" in filtros:
            qs = qs.filter(ip_origen=filtros["ip_origen"])
        if "modulo" in filtros:
            qs = qs.filter(modulo=filtros["modulo"])
        if "tipo_objeto" in filtros:
            qs = qs.filter(tipo_objeto=filtros["tipo_objeto"])
        if "objeto_id" in filtros:
            qs = qs.filter(objeto_id=filtros["objeto_id"])

        total = qs.count()
        pagina = filtros.get("pagina", 1)
        por_pagina = filtros.get("por_pagina", 50)
        offset = (pagina - 1) * por_pagina
        qs = qs.order_by("-fecha_hora")[offset: offset + por_pagina]

        return [_modelo_a_auditoria(m) for m in qs], total

    def obtener_por_id(self, id_evento: int) -> Optional[AuditoriaEventoEntidad]:
        try:
            return _modelo_a_auditoria(ModeloAuditoriaAcceso.objects.get(id_evento=id_evento))
        except ModeloAuditoriaAcceso.DoesNotExist:
            return None
