"""
Serializers de la capa Presentation del módulo de seguridad.

Validan los datos de entrada de los requests y formatean las respuestas.
No contienen lógica de negocio — eso va en los servicios de Application.
"""

from rest_framework import serializers


# ─── Autenticación ────────────────────────────────────────────────────────────

class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=50)
    contrasena = serializers.CharField(write_only=True)
    captcha_token = serializers.CharField()
    recordarme = serializers.BooleanField(default=False, required=False)


class VerificarOTPLoginSerializer(serializers.Serializer):
    id_usuario = serializers.IntegerField()
    codigo_otp = serializers.CharField(min_length=6, max_length=6)
    recordarme = serializers.BooleanField(default=False, required=False)


class SolicitudRecuperacionSerializer(serializers.Serializer):
    email = serializers.EmailField()
    captcha_token = serializers.CharField()


class CambiarContrasenaRecuperacionSerializer(serializers.Serializer):
    email = serializers.EmailField()
    codigo_otp = serializers.CharField(min_length=6, max_length=6)
    nueva_contrasena = serializers.CharField(min_length=8, write_only=True)
    confirmar_contrasena = serializers.CharField(min_length=8, write_only=True)


class CambiarContrasenaSerializer(serializers.Serializer):
    contrasena_actual = serializers.CharField(write_only=True)
    nueva_contrasena = serializers.CharField(min_length=8, write_only=True)
    confirmar_contrasena = serializers.CharField(min_length=8, write_only=True)


# ─── Usuarios ─────────────────────────────────────────────────────────────────

class CrearUsuarioSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=50)
    nombre_completo = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    id_rol = serializers.IntegerField()


class ActivarCuentaSerializer(serializers.Serializer):
    token_activacion = serializers.CharField()
    nueva_contrasena = serializers.CharField(min_length=8, write_only=True)
    confirmar_contrasena = serializers.CharField(min_length=8, write_only=True)


class ActualizarUsuarioSerializer(serializers.Serializer):
    nombre_completo = serializers.CharField(max_length=150, required=False)
    id_rol = serializers.IntegerField(required=False)


class Actualizar2FASerializer(serializers.Serializer):
    contrasena_actual = serializers.CharField(write_only=True)
    usa_2fa = serializers.BooleanField()


class ActualizarAvatarSerializer(serializers.Serializer):
    avatar = serializers.ImageField(required=True)


class CambiarEstadoUsuarioSerializer(serializers.Serializer):
    nuevo_estado = serializers.ChoiceField(choices=["ACTIVO", "INACTIVO", "BLOQUEADO"])
    motivo = serializers.CharField()


class SolicitudCambioEmailSerializer(serializers.Serializer):
    nuevo_email = serializers.EmailField()


class ConfirmarCambioEmailSerializer(serializers.Serializer):
    nuevo_email = serializers.EmailField()
    codigo_otp = serializers.CharField(min_length=6, max_length=6)


class ReenviarInvitacionSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=50)


# ─── Sesiones ─────────────────────────────────────────────────────────────────

class BotonPanicoSerializer(serializers.Serializer):
    motivo = serializers.CharField()
    forzar_cambio_password = serializers.BooleanField(default=False, required=False)


# ─── Auditoría ────────────────────────────────────────────────────────────────

class FiltroAuditoriaSerializer(serializers.Serializer):
    id_usuario = serializers.IntegerField(required=False)
    tipo_evento = serializers.CharField(required=False)
    severidad = serializers.CharField(required=False)
    resultado = serializers.CharField(required=False)
    fecha_desde = serializers.DateTimeField(required=False)
    fecha_hasta = serializers.DateTimeField(required=False)
    ip_origen = serializers.CharField(required=False)
    modulo = serializers.CharField(max_length=30, required=False)
    tipo_objeto = serializers.CharField(max_length=50, required=False)
    objeto_id = serializers.CharField(max_length=100, required=False)
    pagina = serializers.IntegerField(default=1, min_value=1, required=False)
    por_pagina = serializers.IntegerField(default=50, min_value=1, max_value=200, required=False)


# ─── Política de seguridad ────────────────────────────────────────────────────

class ActualizarPoliticaSerializer(serializers.Serializer):
    max_intentos_login = serializers.IntegerField(min_value=1, required=False)
    duracion_bloqueo_min = serializers.IntegerField(min_value=1, required=False)
    longitud_min_password = serializers.IntegerField(min_value=6, required=False)
    vigencia_otp_min = serializers.IntegerField(min_value=1, required=False)
    max_intentos_otp = serializers.IntegerField(min_value=1, required=False)
    max_sesiones_activas = serializers.IntegerField(min_value=1, required=False)
    tiempo_inactividad_min = serializers.IntegerField(min_value=1, required=False)
    tiempo_expiracion_access_token = serializers.IntegerField(min_value=1, required=False)
    tiempo_expiracion_refresh_token = serializers.IntegerField(min_value=1, required=False)
    tiempo_expiracion_refresh_token_recordarme = serializers.IntegerField(min_value=1, required=False)
