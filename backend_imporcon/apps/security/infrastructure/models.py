"""
Modelos Django ORM del módulo de seguridad — IMPORCON S.R.L.

Define las 10 tablas del módulo según el spec v3.
Los nombres de tabla (Meta.db_table) coinciden exactamente con el spec.

IMPORTANTE: Esta capa es la única que puede usar Django ORM.
Los servicios de Application nunca importan desde este archivo.
"""

from django.db import models
from django.core.serializers.json import DjangoJSONEncoder
from apps.security.domain.constants import (
    EstadoUsuario, NombreRol, TipoOTP, EstadoToken,
    TipoPermiso, TipoEvento, SeveridadEvento, ResultadoEvento, AlgoritmoHash,
)


class ModeloRol(models.Model):
    """Tabla: rol — Roles fijos del sistema."""
    id_rol = models.AutoField(primary_key=True)
    nombre_rol = models.CharField(
        max_length=20,
        unique=True,
        choices=[(r.value, r.value) for r in NombreRol],
    )
    descripcion = models.TextField(blank=True)

    class Meta:
        db_table = "rol"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(nombre_rol__in=[r.value for r in NombreRol]),
                name="ck_rol_nombre_valido",
            ),
        ]
        verbose_name = "Rol"
        verbose_name_plural = "Roles"

    def __str__(self):
        return self.nombre_rol


class ModeloUsuario(models.Model):
    """
    Tabla: usuario — Usuarios del sistema.
    El username es asignado por el Administrador y no es editable por el usuario.
    El nombre_completo es editable por el propio usuario (nombre de pantalla).
    """
    id_usuario = models.AutoField(primary_key=True)
    username = models.CharField(max_length=50, unique=True)
    nombre_completo = models.CharField(max_length=150)
    email = models.EmailField(max_length=254, unique=True)
    email_verificado = models.BooleanField(default=False)
    id_rol = models.ForeignKey(
        ModeloRol,
        on_delete=models.PROTECT,
        db_column="id_rol",
        related_name="usuarios",
    )
    estado_usuario = models.CharField(
        max_length=10,
        choices=[(e.value, e.value) for e in EstadoUsuario],
        default=EstadoUsuario.INACTIVO.value,
    )
    usa_2fa = models.BooleanField(default=True)
    avatar = models.ImageField(upload_to='avatars/', null=True, blank=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    ultimo_acceso = models.DateTimeField(null=True, blank=True)
    motivo_estado = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "usuario"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(estado_usuario__in=[e.value for e in EstadoUsuario]),
                name="ck_usuario_estado_valido",
            ),
        ]
        verbose_name = "Usuario"
        verbose_name_plural = "Usuarios"

    def __str__(self):
        return f"{self.username} ({self.estado_usuario})"


class ModeloCredencial(models.Model):
    """
    Tabla: credencial — Credenciales de autenticación del usuario.
    Separadas de la tabla usuario para mayor cohesión y seguridad.
    """
    id_credencial = models.AutoField(primary_key=True)
    id_usuario = models.OneToOneField(
        ModeloUsuario,
        on_delete=models.CASCADE,
        db_column="id_usuario",
        related_name="credencial",
    )
    password_hash = models.TextField(blank=True)
    algoritmo_hash = models.CharField(
        max_length=20,
        choices=[(a.value, a.value) for a in AlgoritmoHash],
        default=AlgoritmoHash.ARGON2.value,
    )
    fecha_ultima_actualizacion = models.DateTimeField(auto_now=True)
    intentos_fallidos = models.PositiveSmallIntegerField(default=0)
    bloqueado_hasta = models.DateTimeField(null=True, blank=True)
    requiere_cambio_password = models.BooleanField(default=False)

    class Meta:
        db_table = "credencial"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(algoritmo_hash__in=[a.value for a in AlgoritmoHash]),
                name="ck_credencial_algoritmo_valido",
            ),
        ]
        verbose_name = "Credencial"
        verbose_name_plural = "Credenciales"


class ModeloHistorialPassword(models.Model):
    """Tabla: historial_password — Historial de contraseñas para evitar reutilización."""
    id_historial = models.AutoField(primary_key=True)
    id_usuario = models.ForeignKey(
        ModeloUsuario,
        on_delete=models.CASCADE,
        db_column="id_usuario",
        related_name="historial_passwords",
    )
    password_hash = models.TextField()
    fecha_cambio = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "historial_password"
        verbose_name = "Historial de contraseña"
        verbose_name_plural = "Historial de contraseñas"
        ordering = ["-fecha_cambio"]


class ModeloOTPCodigo(models.Model):
    """
    Tabla: otp_codigo — Códigos OTP de 6 dígitos para distintos flujos.
    El mismo mecanismo (expiración, intentos, invalidación) aplica a todos los tipos.
    """
    id_otp = models.AutoField(primary_key=True)
    id_usuario = models.ForeignKey(
        ModeloUsuario,
        on_delete=models.CASCADE,
        db_column="id_usuario",
        related_name="otps",
    )
    codigo = models.CharField(max_length=100)   # SHA-256 del OTP o token de activación
    tipo = models.CharField(
        max_length=15,
        choices=[(t.value, t.value) for t in TipoOTP],
    )
    contexto_hash = models.CharField(max_length=64, null=True, blank=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_expiracion = models.DateTimeField()
    usado = models.BooleanField(default=False)
    intentos_fallidos = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "otp_codigo"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(tipo__in=[t.value for t in TipoOTP]),
                name="ck_otp_tipo_valido",
            ),
            models.UniqueConstraint(
                fields=["id_usuario", "tipo"],
                condition=models.Q(usado=False),
                name="uq_otp_activo_usuario_tipo",
            ),
        ]
        indexes = [
            models.Index(
                fields=["id_usuario", "tipo", "usado", "fecha_expiracion"],
                name="idx_otp_usuario_tipo_vigencia",
            ),
        ]
        verbose_name = "Código OTP"
        verbose_name_plural = "Códigos OTP"
        ordering = ["-fecha_creacion"]


class ModeloTokenSesion(models.Model):
    """
    Tabla: token_sesion — Registro de sesiones activas del usuario.
    Almacena el hash del refresh token, nunca el token en texto plano.
    """
    id_token = models.AutoField(primary_key=True)
    id_usuario = models.ForeignKey(
        ModeloUsuario,
        on_delete=models.CASCADE,
        db_column="id_usuario",
        related_name="sesiones",
    )
    token_hash = models.CharField(max_length=64, unique=True)   # SHA-256 del refresh token
    ip_origen = models.GenericIPAddressField()
    user_agent = models.TextField(blank=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_expiracion = models.DateTimeField()
    ultimo_uso = models.DateTimeField()
    estado_token = models.CharField(
        max_length=10,
        choices=[(e.value, e.value) for e in EstadoToken],
        default=EstadoToken.ACTIVO.value,
    )
    fecha_revocacion = models.DateTimeField(null=True, blank=True)
    motivo_revocacion = models.CharField(max_length=100, null=True, blank=True)
    revocada_por = models.ForeignKey(
        ModeloUsuario,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sesiones_revocadas",
    )

    class Meta:
        db_table = "token_sesion"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(estado_token__in=[e.value for e in EstadoToken]),
                name="ck_sesion_estado_valido",
            ),
        ]
        indexes = [
            models.Index(
                fields=["id_usuario", "estado_token", "ultimo_uso"],
                name="idx_sesion_usuario_estado_uso",
            ),
        ]
        verbose_name = "Token de sesión"
        verbose_name_plural = "Tokens de sesión"
        ordering = ["-ultimo_uso"]


class ModeloPermiso(models.Model):
    """Tabla: permiso — Permisos disponibles sobre los módulos del sistema."""
    id_permiso = models.AutoField(primary_key=True)
    nombre_permiso = models.CharField(max_length=100, unique=True)
    recurso = models.CharField(max_length=100)   # Módulo al que pertenece
    tipo_permiso = models.CharField(
        max_length=10,
        choices=[(t.value, t.value) for t in TipoPermiso],
    )

    class Meta:
        db_table = "permiso"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(tipo_permiso__in=[t.value for t in TipoPermiso]),
                name="ck_permiso_tipo_valido",
            ),
        ]
        verbose_name = "Permiso"
        verbose_name_plural = "Permisos"

    def __str__(self):
        return f"{self.nombre_permiso} ({self.recurso})"


class ModeloRolPermiso(models.Model):
    """Tabla: rol_permiso — Relación muchos a muchos entre roles y permisos."""
    id_rol = models.ForeignKey(
        ModeloRol,
        on_delete=models.CASCADE,
        db_column="id_rol",
        related_name="rol_permisos",
    )
    id_permiso = models.ForeignKey(
        ModeloPermiso,
        on_delete=models.CASCADE,
        db_column="id_permiso",
        related_name="rol_permisos",
    )

    class Meta:
        db_table = "rol_permiso"
        verbose_name = "Permiso de rol"
        verbose_name_plural = "Permisos de roles"
        unique_together = [("id_rol", "id_permiso")]


class ModeloPoliticaSeguridad(models.Model):
    """
    Tabla: politica_seguridad — Fila única de configuración de políticas.
    Todos los parámetros de seguridad son ajustables sin modificar código.
    """
    id_politica = models.AutoField(primary_key=True)
    max_intentos_login = models.PositiveSmallIntegerField(default=5)
    duracion_bloqueo_min = models.PositiveSmallIntegerField(default=30)
    longitud_min_password = models.PositiveSmallIntegerField(default=8)
    vigencia_otp_min = models.PositiveSmallIntegerField(default=10)
    max_intentos_otp = models.PositiveSmallIntegerField(default=5)
    max_sesiones_activas = models.PositiveSmallIntegerField(default=3)
    tiempo_inactividad_min = models.PositiveSmallIntegerField(default=60)
    tiempo_expiracion_access_token = models.PositiveSmallIntegerField(default=15)
    tiempo_expiracion_refresh_token = models.PositiveSmallIntegerField(default=7)
    tiempo_expiracion_refresh_token_recordarme = models.PositiveSmallIntegerField(default=30)

    class Meta:
        db_table = "politica_seguridad"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(id_politica=1),
                name="ck_politica_fila_unica",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(max_intentos_login__gt=0)
                    & models.Q(duracion_bloqueo_min__gt=0)
                    & models.Q(longitud_min_password__gt=0)
                    & models.Q(vigencia_otp_min__gt=0)
                    & models.Q(max_intentos_otp__gt=0)
                    & models.Q(max_sesiones_activas__gt=0)
                    & models.Q(tiempo_inactividad_min__gt=0)
                    & models.Q(tiempo_expiracion_access_token__gt=0)
                    & models.Q(tiempo_expiracion_refresh_token__gt=0)
                    & models.Q(tiempo_expiracion_refresh_token_recordarme__gt=0)
                ),
                name="ck_politica_valores_positivos",
            ),
        ]
        verbose_name = "Política de seguridad"
        verbose_name_plural = "Políticas de seguridad"


class ModeloAuditoriaAcceso(models.Model):
    """
    Tabla: auditoria_acceso — Registro de eventos críticos de seguridad.
    El campo id_usuario es nullable para registrar intentos con usuario inexistente.
    El campo detalle nunca contiene valores sensibles.
    """
    id_evento = models.AutoField(primary_key=True)
    id_usuario = models.ForeignKey(
        ModeloUsuario,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column="id_usuario",
        related_name="eventos_auditoria",
    )
    tipo_evento = models.CharField(
        max_length=30,
        choices=[(t.value, t.value) for t in TipoEvento],
    )
    severidad = models.CharField(
        max_length=5,
        choices=[(s.value, s.value) for s in SeveridadEvento],
    )
    fecha_hora = models.DateTimeField(auto_now_add=True)
    ip_origen = models.GenericIPAddressField(null=True, blank=True)
    resultado = models.CharField(
        max_length=6,
        choices=[(r.value, r.value) for r in ResultadoEvento],
    )
    detalle = models.TextField(null=True, blank=True)
    modulo = models.CharField(max_length=30, default="SEGURIDAD")
    tipo_objeto = models.CharField(max_length=50, null=True, blank=True)
    objeto_id = models.CharField(max_length=100, null=True, blank=True)
    motivo = models.TextField(null=True, blank=True)
    cambios = models.JSONField(null=True, blank=True, encoder=DjangoJSONEncoder)
    contexto = models.JSONField(null=True, blank=True, encoder=DjangoJSONEncoder)
    id_correlacion = models.CharField(max_length=100, null=True, blank=True)
    actor_username = models.CharField(max_length=50, null=True, blank=True)

    class Meta:
        db_table = "auditoria_acceso"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(tipo_evento__in=[t.value for t in TipoEvento]),
                name="ck_auditoria_tipo_valido",
            ),
            models.CheckConstraint(
                condition=models.Q(severidad__in=[s.value for s in SeveridadEvento]),
                name="ck_auditoria_severidad_valida",
            ),
            models.CheckConstraint(
                condition=models.Q(resultado__in=[r.value for r in ResultadoEvento]),
                name="ck_auditoria_resultado_valido",
            ),
        ]
        indexes = [
            models.Index(
                fields=["id_usuario", "fecha_hora"],
                name="idx_auditoria_usuario_fecha",
            ),
            models.Index(
                fields=["tipo_evento", "fecha_hora"],
                name="idx_auditoria_tipo_fecha",
            ),
            models.Index(
                fields=["modulo", "fecha_hora"],
                name="idx_auditoria_modulo_fecha",
            ),
            models.Index(
                fields=["tipo_objeto", "objeto_id"],
                name="idx_auditoria_objeto",
            ),
        ]
        verbose_name = "Evento de auditoría"
        verbose_name_plural = "Eventos de auditoría"
        ordering = ["-fecha_hora"]

    def __str__(self):
        return f"{self.tipo_evento} — {self.resultado} ({self.fecha_hora})"
