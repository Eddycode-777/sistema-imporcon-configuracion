"""
Vistas del módulo de seguridad — IMPORCON S.R.L.

Cada vista:
1. Valida la entrada con un Serializer.
2. Construye el DTO correspondiente.
3. Llama al servicio de Application (inyectado mediante get_service()).
4. Retorna una respuesta HTTP JSON.

Las vistas no contienen lógica de negocio.
"""

import hashlib
from dataclasses import asdict
from django.conf import settings
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny

from apps.security.presentation.serializers import (
    LoginSerializer, VerificarOTPLoginSerializer,
    SolicitudRecuperacionSerializer, CambiarContrasenaRecuperacionSerializer,
    CambiarContrasenaSerializer, CrearUsuarioSerializer, ActivarCuentaSerializer,
    ActualizarUsuarioSerializer, CambiarEstadoUsuarioSerializer,
    SolicitudCambioEmailSerializer, ConfirmarCambioEmailSerializer,
    ReenviarInvitacionSerializer, BotonPanicoSerializer,
    FiltroAuditoriaSerializer, ActualizarPoliticaSerializer,
    Actualizar2FASerializer, ActualizarAvatarSerializer,
)
from apps.security.presentation.permissions import (
    EstaAutenticado, EsAdministrador, EsAdministradorOPropietario,
)
from apps.security.application.dtos.auth_dto import (
    LoginRequestDTO, VerificarOTPLoginDTO, SolicitudRecuperacionDTO,
    CambiarContrasenaRecuperacionDTO, CambiarContrasenaDTO,
    RefrescarTokenDTO,
)
from apps.security.application.dtos.user_dto import (
    CrearUsuarioDTO, ActivarCuentaDTO, ActualizarUsuarioDTO,
    CambiarEstadoUsuarioDTO, SolicitudCambioEmailDTO,
    ConfirmarCambioEmailDTO, ReenviarInvitacionDTO,
    Actualizar2FADTO, ActualizarAvatarDTO,
)
from apps.security.application.dtos.session_dto import RevocarSesionDTO, BotonPanicoDTO
from apps.security.application.dtos.audit_dto import FiltroAuditoriaDTO
from apps.security.application.dtos.policy_dto import ActualizarPoliticaDTO
from apps.security.domain.constants import EstadoUsuario
from apps.security.domain.exceptions import PermisoDenegadoError

from apps.security.infrastructure.repositories import (
    RepositorioUsuario, RepositorioCredencial, RepositorioHistorialPassword,
    RepositorioOTP, RepositorioTokenSesion, RepositorioRol, RepositorioPermiso,
    RepositorioPolitica, RepositorioAuditoria,
)
from apps.security.infrastructure.password_hasher import HasheadorArgon2
from apps.security.infrastructure.jwt_handler import ManejadorJWT
from apps.security.infrastructure.otp_provider import ProveedorOTP
from apps.security.infrastructure.token_generator import GeneradorTokenActivacion
from apps.security.infrastructure.email_sender import EnviadorEmailBrevo
from apps.security.infrastructure.audit_logger import RegistradorAuditoriaDual
from apps.security.infrastructure.captcha_validator import ValidadorTurnstile
from apps.security.infrastructure.rate_limiter import LimitadorTasaCache
from apps.security.infrastructure.unit_of_work import UnidadTrabajoDjango

from apps.security.application.services.auth_service import AutenticacionService
from apps.security.application.services.user_service import UsuarioService
from apps.security.application.services.role_service import RolService
from apps.security.application.services.session_service import SesionService
from apps.security.application.services.audit_service import AuditoriaService
from apps.security.application.services.policy_service import PoliticaSeguridadService
from core.audit_context import obtener_ip_confiable


# ─── Fábrica de servicios (Composición Root) ──────────────────────────────────
# Aquí se ensamblan las dependencias. En un proyecto más grande
# esto se movería a un contenedor de DI dedicado.

def _crear_auth_service() -> AutenticacionService:
    return AutenticacionService(
        repo_usuario=RepositorioUsuario(),
        repo_credencial=RepositorioCredencial(),
        repo_otp=RepositorioOTP(),
        repo_token=RepositorioTokenSesion(),
        repo_historial=RepositorioHistorialPassword(),
        repo_politica=RepositorioPolitica(),
        hasheador=HasheadorArgon2(),
        generador_jwt=ManejadorJWT(),
        generador_otp=ProveedorOTP(),
        enviador_email=EnviadorEmailBrevo(),
        registrador_auditoria=RegistradorAuditoriaDual(),
        validador_captcha=ValidadorTurnstile(),
        limitador_tasa=LimitadorTasaCache(),
    )


def _crear_usuario_service() -> UsuarioService:
    return UsuarioService(
        repo_usuario=RepositorioUsuario(),
        repo_credencial=RepositorioCredencial(),
        repo_otp=RepositorioOTP(),
        repo_token=RepositorioTokenSesion(),
        repo_historial=RepositorioHistorialPassword(),
        repo_politica=RepositorioPolitica(),
        repo_rol=RepositorioRol(),
        hasheador=HasheadorArgon2(),
        generador_token=GeneradorTokenActivacion(),
        generador_otp=ProveedorOTP(),
        enviador_email=EnviadorEmailBrevo(),
        registrador_auditoria=RegistradorAuditoriaDual(),
        limitador_tasa=LimitadorTasaCache(),
        unidad_trabajo=UnidadTrabajoDjango(),
        media_base_url=settings.MEDIA_URL,
    )


def _crear_sesion_service() -> SesionService:
    return SesionService(
        repo_token=RepositorioTokenSesion(),
        repo_usuario=RepositorioUsuario(),
        repo_politica=RepositorioPolitica(),
        registrador_auditoria=RegistradorAuditoriaDual(),
    )


def _crear_rol_service() -> RolService:
    return RolService(
        repo_rol=RepositorioRol(),
        repo_permiso=RepositorioPermiso(),
        registrador_auditoria=RegistradorAuditoriaDual(),
        unidad_trabajo=UnidadTrabajoDjango(),
    )


def _crear_auditoria_service() -> AuditoriaService:
    return AuditoriaService(repo_auditoria=RepositorioAuditoria())


def _crear_politica_service() -> PoliticaSeguridadService:
    return PoliticaSeguridadService(
        repo_politica=RepositorioPolitica(),
        auditoria=RegistradorAuditoriaDual(),
    )


def _obtener_ip(request) -> str:
    """Extrae la IP sin confiar en encabezados de proxies no configurados."""
    return obtener_ip_confiable(request)


def _hashear_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _validar_acceso_usuario(payload: dict, id_usuario: int) -> None:
    """Permite al administrador acceder a cualquiera y al usuario solo a su perfil."""
    if payload.get("nombre_rol") == "ADMINISTRADOR":
        return
    if payload.get("id_usuario") != id_usuario:
        raise PermisoDenegadoError()


# ─── Vistas de Autenticación ──────────────────────────────────────────────────

class LoginView(APIView):
    """
    POST /api/security/auth/login/
    Fase 1 del login: valida credenciales y envía OTP al correo.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data

        servicio = _crear_auth_service()
        resultado = servicio.iniciar_sesion(
            dto=LoginRequestDTO(
                username=d["username"],
                contrasena=d["contrasena"],
                captcha_token=d["captcha_token"],
                recordarme=d.get("recordarme", False),
            ),
            ip_origen=_obtener_ip(request),
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
        )

        datos_respuesta = resultado.__dict__.copy()
        datos_respuesta.pop("refresh_token", None)
        datos_respuesta.pop("refresh_token_expiry_segundos", None)
        respuesta = Response(datos_respuesta, status=status.HTTP_200_OK)

        if not resultado.requiere_otp:
            # Refresh token en cookie HttpOnly si el login fue directo
            respuesta.set_cookie(
                key="refresh_token",
                value=resultado.refresh_token,
                max_age=resultado.refresh_token_expiry_segundos,
                httponly=True,
                secure=settings.SESSION_COOKIE_SECURE,
                samesite="Strict",
            )
        return respuesta


class VerificarOTPLoginView(APIView):
    """
    POST /api/security/auth/verificar-otp/
    Fase 2 del login: valida OTP y retorna access + refresh token.
    Los tokens se envían en cookies HttpOnly.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = VerificarOTPLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data

        servicio = _crear_auth_service()
        resultado = servicio.verificar_otp_login(
            dto=VerificarOTPLoginDTO(
                id_usuario=d["id_usuario"],
                codigo_otp=d["codigo_otp"],
                recordarme=d.get("recordarme", False),
            ),
            ip_origen=_obtener_ip(request),
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
        )

        respuesta = Response({
            "id_usuario": resultado.id_usuario,
            "username": resultado.username,
            "nombre_completo": resultado.nombre_completo,
            "nombre_rol": resultado.nombre_rol,
            "requiere_cambio_password": resultado.requiere_cambio_password,
            "access_token": resultado.access_token,
        }, status=status.HTTP_200_OK)

        # Refresh token en cookie HttpOnly (no accesible desde JavaScript)
        respuesta.set_cookie(
            key="refresh_token",
            value=resultado.refresh_token,
            max_age=resultado.refresh_token_expiry_segundos,
            httponly=True,
            secure=settings.SESSION_COOKIE_SECURE,
            samesite="Strict",
        )
        return respuesta


class CerrarSesionView(APIView):
    """POST /api/security/auth/logout/ — Revoca el refresh token actual."""
    permission_classes = [EstaAutenticado]

    def post(self, request):
        refresh_token = request.COOKIES.get("refresh_token", "")
        id_usuario = request.usuario_payload.get("id_usuario")
        servicio = _crear_auth_service()
        servicio.cerrar_sesion(
            token_hash=_hashear_token(refresh_token) if refresh_token else "",
            id_usuario=id_usuario,
            ip_origen=_obtener_ip(request),
        )
        respuesta = Response({"mensaje": "Sesión cerrada correctamente."}, status=status.HTTP_200_OK)
        respuesta.delete_cookie("refresh_token")
        return respuesta


class RefrescarTokenView(APIView):
    """
    POST /api/security/auth/refresh/
    Renueva el access token usando el refresh token almacenado en la cookie HttpOnly.

    No requiere body. El refresh token se lee exclusivamente de la cookie 'refresh_token'.
    Retorna un nuevo access token en el body si el refresh token es válido y la sesión
    sigue activa.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        refresh_token = request.COOKIES.get("refresh_token", "")
        if not refresh_token:
            return Response(
                {"error": "No hay sesión activa.", "codigo": "SinRefreshToken"},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        servicio = _crear_auth_service()
        resultado = servicio.refrescar_token(
            dto=RefrescarTokenDTO(refresh_token=refresh_token),
            ip_origen=_obtener_ip(request),
        )
        return Response({
            "access_token": resultado.access_token,
            "expira_en_segundos": resultado.access_token_expiry_segundos,
        }, status=status.HTTP_200_OK)


class SolicitudRecuperacionView(APIView):
    """POST /api/security/auth/recuperar-password/ — Solicita OTP de recuperación."""
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = SolicitudRecuperacionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data

        servicio = _crear_auth_service()
        resultado = servicio.solicitar_recuperacion(
            dto=SolicitudRecuperacionDTO(
                email=d["email"],
                captcha_token=d["captcha_token"],
            ),
            ip_origen=_obtener_ip(request),
        )
        return Response(resultado, status=status.HTTP_200_OK)


class CambiarContrasenaRecuperacionView(APIView):
    """POST /api/security/auth/cambiar-password-recuperacion/ — Restablece la contraseña."""
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = CambiarContrasenaRecuperacionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data

        servicio = _crear_auth_service()
        servicio.cambiar_contrasena_recuperacion(
            dto=CambiarContrasenaRecuperacionDTO(
                email=d["email"],
                codigo_otp=d["codigo_otp"],
                nueva_contrasena=d["nueva_contrasena"],
                confirmar_contrasena=d["confirmar_contrasena"],
            ),
            ip_origen=_obtener_ip(request),
        )
        return Response({"mensaje": "Contraseña cambiada exitosamente."}, status=status.HTTP_200_OK)


class CambiarContrasenaView(APIView):
    """POST /api/security/auth/cambiar-password/ — Cambio de contraseña autenticado."""
    permission_classes = [EstaAutenticado]

    def post(self, request):
        serializer = CambiarContrasenaSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data

        id_usuario = request.usuario_payload.get("id_usuario")
        servicio = _crear_auth_service()
        servicio.cambiar_contrasena(
            dto=CambiarContrasenaDTO(
                id_usuario=id_usuario,
                contrasena_actual=d["contrasena_actual"],
                nueva_contrasena=d["nueva_contrasena"],
                confirmar_contrasena=d["confirmar_contrasena"],
                id_sesion_actual=request.usuario_payload.get("sid"),
            ),
            ip_origen=_obtener_ip(request),
        )
        return Response({"mensaje": "Contraseña actualizada exitosamente."}, status=status.HTTP_200_OK)


# ─── Vistas de Usuarios ───────────────────────────────────────────────────────

class UsuarioListView(APIView):
    """
    GET  /api/security/usuarios/       — Lista todos los usuarios (solo Admin).
    POST /api/security/usuarios/       — Crea un nuevo usuario (solo Admin).
    """
    permission_classes = [EsAdministrador]

    def get(self, request):
        servicio = _crear_usuario_service()
        usuarios = servicio.listar_usuarios()
        return Response(
            [u.__dict__ for u in usuarios],
            status=status.HTTP_200_OK,
        )

    def post(self, request):
        serializer = CrearUsuarioSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data

        id_creador = request.usuario_payload.get("id_usuario")
        servicio = _crear_usuario_service()
        usuario = servicio.crear_usuario(
            dto=CrearUsuarioDTO(
                username=d["username"],
                nombre_completo=d["nombre_completo"],
                email=d["email"],
                id_rol=d["id_rol"],
                creado_por_id=id_creador,
            ),
            ip_origen=_obtener_ip(request),
        )
        return Response(usuario.__dict__, status=status.HTTP_201_CREATED)


class UsuarioDetailView(APIView):
    """
    GET   /api/security/usuarios/{id}/ — Detalle de usuario.
    PATCH /api/security/usuarios/{id}/ — Editar usuario.
    """
    permission_classes = [EsAdministradorOPropietario]

    def get(self, request, id_usuario):
        _validar_acceso_usuario(request.usuario_payload, id_usuario)
        servicio = _crear_usuario_service()
        usuario = servicio.obtener_usuario(id_usuario)
        return Response(usuario.__dict__, status=status.HTTP_200_OK)

    def patch(self, request, id_usuario):
        _validar_acceso_usuario(request.usuario_payload, id_usuario)
        serializer = ActualizarUsuarioSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data

        payload = request.usuario_payload
        # Solo el Admin puede cambiar el rol
        if "id_rol" in d and payload.get("nombre_rol") != "ADMINISTRADOR":
            d.pop("id_rol")

        servicio = _crear_usuario_service()
        usuario = servicio.actualizar_usuario(
            dto=ActualizarUsuarioDTO(
                id_usuario=id_usuario,
                nombre_completo=d.get("nombre_completo"),
                id_rol=d.get("id_rol"),
                editado_por_id=payload.get("id_usuario"),
            ),
            ip_origen=_obtener_ip(request),
        )
        return Response(usuario.__dict__, status=status.HTTP_200_OK)


class CambiarEstadoUsuarioView(APIView):
    """PATCH /api/security/usuarios/{id}/estado/ — Cambia estado de la cuenta."""
    permission_classes = [EsAdministrador]

    def patch(self, request, id_usuario):
        serializer = CambiarEstadoUsuarioSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data

        servicio = _crear_usuario_service()
        servicio.cambiar_estado_usuario(
            dto=CambiarEstadoUsuarioDTO(
                id_usuario=id_usuario,
                nuevo_estado=EstadoUsuario(d["nuevo_estado"]),
                motivo=d["motivo"],
                cambiado_por_id=request.usuario_payload.get("id_usuario"),
            ),
            ip_origen=_obtener_ip(request),
        )
        return Response({"mensaje": f"Estado actualizado a {d['nuevo_estado']}."}, status=status.HTTP_200_OK)


class Actualizar2FAView(APIView):
    """PATCH /api/security/usuarios/me/2fa/ — Activa o desactiva 2FA."""
    permission_classes = [EstaAutenticado]

    def patch(self, request):
        serializer = Actualizar2FASerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data

        id_usuario = request.usuario_payload.get("id_usuario")
        servicio = _crear_usuario_service()
        usuario = servicio.actualizar_2fa(
            dto=Actualizar2FADTO(
                id_usuario=id_usuario,
                contrasena_actual=d["contrasena_actual"],
                usa_2fa=d["usa_2fa"],
            ),
            ip_origen=_obtener_ip(request),
        )
        return Response(usuario.__dict__, status=status.HTTP_200_OK)


class ActualizarAvatarView(APIView):
    """POST /api/security/usuarios/me/avatar/ — Sube o actualiza avatar."""
    permission_classes = [EstaAutenticado]

    def post(self, request):
        # DRF manejará multipart/form-data automáticamente
        serializer = ActualizarAvatarSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        avatar_file = serializer.validated_data["avatar"]
        id_usuario = request.usuario_payload.get("id_usuario")
        
        # Para guardarlo a través del repositorio, necesitaremos el path o 
        # usar default_storage. Dado que ModeloUsuario tiene un ImageField, 
        # actualizamos directamente el modelo o pasamos el archivo.
        # Por mantener las capas limpias, el servicio recibe el archivo (File).
        
        # Guardaremos el archivo en default_storage para simular ImageField a nivel de capa,
        # o delegaremos al repositorio. Ya que el repositorio maneja el modelo Django,
        # podemos guardarlo ahí. Para ello, necesitamos asegurarnos de que user_service
        # reciba un objeto manejable.
        
        # Pasaremos el InMemoryUploadedFile al DTO, aunque viole un poco la pureza.
        # Otra forma es guardar el archivo aquí y pasar el path.
        from django.core.files.storage import default_storage
        import os
        from django.utils.text import get_valid_filename
        
        ext = os.path.splitext(avatar_file.name)[1]
        filename = f"avatar_{id_usuario}{ext}"
        path = default_storage.save(f"avatars/{filename}", avatar_file)
        
        servicio = _crear_usuario_service()
        usuario = servicio.actualizar_avatar(
            dto=ActualizarAvatarDTO(
                id_usuario=id_usuario,
                avatar=path,
            ),
            ip_origen=_obtener_ip(request),
        )
        return Response(usuario.__dict__, status=status.HTTP_200_OK)


class ActivarCuentaView(APIView):
    """POST /api/security/usuarios/activar-cuenta/ — Activa la cuenta con token del correo."""
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = ActivarCuentaSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data

        servicio = _crear_usuario_service()
        servicio.activar_cuenta(
            dto=ActivarCuentaDTO(
                token_activacion=d["token_activacion"],
                nueva_contrasena=d["nueva_contrasena"],
                confirmar_contrasena=d["confirmar_contrasena"],
            ),
            ip_origen=_obtener_ip(request),
        )
        return Response({"mensaje": "Cuenta activada exitosamente. Ya puedes iniciar sesión."}, status=status.HTTP_200_OK)


class ReenviarInvitacionView(APIView):
    """POST /api/security/usuarios/reenviar-invitacion/ — Reenvía el enlace de activación."""
    permission_classes = [EsAdministrador]

    def post(self, request):
        serializer = ReenviarInvitacionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data

        servicio = _crear_usuario_service()
        resultado = servicio.reenviar_invitacion(
            dto=ReenviarInvitacionDTO(
                username=d["username"],
                solicitado_por_id=request.usuario_payload.get("id_usuario"),
            ),
            ip_origen=_obtener_ip(request),
        )
        return Response(resultado, status=status.HTTP_200_OK)


class SolicitudCambioEmailView(APIView):
    """POST /api/security/usuarios/cambiar-email/ — Solicita cambio de correo."""
    permission_classes = [EstaAutenticado]

    def post(self, request):
        serializer = SolicitudCambioEmailSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data

        id_usuario = request.usuario_payload.get("id_usuario")
        servicio = _crear_usuario_service()
        resultado = servicio.solicitar_cambio_email(
            dto=SolicitudCambioEmailDTO(
                id_usuario=id_usuario,
                nuevo_email=d["nuevo_email"],
            ),
            ip_origen=_obtener_ip(request),
        )
        return Response(resultado, status=status.HTTP_200_OK)


class ConfirmarCambioEmailView(APIView):
    """POST /api/security/usuarios/confirmar-cambio-email/ — Confirma el cambio de correo."""
    permission_classes = [EstaAutenticado]

    def post(self, request):
        serializer = ConfirmarCambioEmailSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data

        id_usuario = request.usuario_payload.get("id_usuario")
        servicio = _crear_usuario_service()
        servicio.confirmar_cambio_email(
            dto=ConfirmarCambioEmailDTO(
                id_usuario=id_usuario,
                nuevo_email=d["nuevo_email"],
                codigo_otp=d["codigo_otp"],
            ),
            ip_origen=_obtener_ip(request),
        )
        return Response({"mensaje": "Correo actualizado exitosamente."}, status=status.HTTP_200_OK)


# ─── Vistas de Sesiones ───────────────────────────────────────────────────────

class SesionesActivasView(APIView):
    """GET /api/security/sesiones/ — Lista las sesiones activas del usuario actual."""
    permission_classes = [EstaAutenticado]

    def get(self, request):
        id_usuario = request.usuario_payload.get("id_usuario")
        servicio = _crear_sesion_service()
        sesiones = servicio.listar_sesiones_activas(
            id_usuario,
            request.usuario_payload.get("sid"),
        )
        return Response([s.__dict__ for s in sesiones], status=status.HTTP_200_OK)


class RevocarSesionView(APIView):
    """DELETE /api/security/sesiones/{id}/ — Revoca una sesión específica."""
    permission_classes = [EstaAutenticado]

    def delete(self, request, id_token):
        id_usuario = request.usuario_payload.get("id_usuario")
        servicio = _crear_sesion_service()
        servicio.revocar_sesion(
            dto=RevocarSesionDTO(
                id_token=id_token,
                revocado_por_id=id_usuario,
                id_sesion_actual=request.usuario_payload.get("sid"),
            ),
            ip_origen=_obtener_ip(request),
        )
        return Response({"mensaje": "Sesión revocada."}, status=status.HTTP_200_OK)


class BotonPanicoView(APIView):
    """POST /api/security/sesiones/panico/ — Revoca TODAS las sesiones (solo Admin)."""
    permission_classes = [EsAdministrador]

    def post(self, request):
        serializer = BotonPanicoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data

        servicio = _crear_sesion_service()
        cantidad = servicio.ejecutar_boton_panico(
            dto=BotonPanicoDTO(
                administrador_id=request.usuario_payload.get("id_usuario"),
                motivo=d["motivo"],
                forzar_cambio_password=d.get("forzar_cambio_password", False),
            ),
            ip_origen=_obtener_ip(request),
        )
        return Response(
            {"mensaje": f"Botón de pánico ejecutado. {cantidad} sesiones revocadas."},
            status=status.HTTP_200_OK,
        )


# ─── Vistas de Auditoría ──────────────────────────────────────────────────────

class AuditoriaView(APIView):
    """GET /api/security/auditoria/ — Listado filtrado de eventos (solo Admin)."""
    permission_classes = [EsAdministrador]

    def get(self, request):
        serializer = FiltroAuditoriaSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data

        servicio = _crear_auditoria_service()
        resultado = servicio.listar_eventos(
            FiltroAuditoriaDTO(**d)
        )
        eventos_resp = []
        for e in resultado.eventos:
            item = e.__dict__.copy()
            item["created_at"] = e.fecha_hora
            item["descripcion"] = e.detalle or f"Evento de {e.tipo_evento.lower().replace('_', ' ')}"
            eventos_resp.append(item)

        return Response({
            "total": resultado.total,
            "pagina": resultado.pagina,
            "por_pagina": resultado.por_pagina,
            "eventos": eventos_resp,
        }, status=status.HTTP_200_OK)


# ─── Vistas de Roles ──────────────────────────────────────────────────────────

class RolesView(APIView):
    """GET /api/security/roles/ — Lista roles y sus permisos (solo Admin)."""
    permission_classes = [EsAdministrador]

    def get(self, request):
        servicio = _crear_rol_service()
        roles = servicio.listar_roles()
        return Response([asdict(r) for r in roles], status=status.HTTP_200_OK)


# ─── Vistas de Política de Seguridad ─────────────────────────────────────────

class PoliticaSeguridadView(APIView):
    """
    GET   /api/security/politica/ — Consulta la política activa (solo Admin).
    PATCH /api/security/politica/ — Actualiza la política (solo Admin).
    """
    permission_classes = [EsAdministrador]

    def get(self, request):
        politica = _crear_politica_service().obtener()
        if not politica:
            return Response({"error": "No hay política configurada."}, status=status.HTTP_404_NOT_FOUND)
        return Response(politica.__dict__, status=status.HTTP_200_OK)

    def patch(self, request):
        serializer = ActualizarPoliticaSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data

        guardada = _crear_politica_service().actualizar(
            ActualizarPoliticaDTO(
                actualizado_por_id=request.usuario_payload.get("id_usuario"),
                **d,
            ),
            _obtener_ip(request),
        )
        if not guardada:
            return Response({"error": "No hay política configurada."}, status=status.HTTP_404_NOT_FOUND)
        return Response(guardada.__dict__, status=status.HTTP_200_OK)
