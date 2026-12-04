"""
URLs del módulo de seguridad — IMPORCON S.R.L.

Todas las rutas están bajo el prefijo /api/security/
que se define en config/urls.py.

Organización:
  /auth/         → autenticación (login, logout, OTP, recuperación)
  /usuarios/     → gestión de usuarios
  /sesiones/     → sesiones activas y botón de pánico
  /roles/        → roles y permisos
  /auditoria/    → log de auditoría (solo Admin)
  /politica/     → política de seguridad (solo Admin)
"""

from django.urls import path
from apps.security.presentation.views import (
    # Autenticación
    LoginView,
    VerificarOTPLoginView,
    CerrarSesionView,
    RefrescarTokenView,
    SolicitudRecuperacionView,
    CambiarContrasenaRecuperacionView,
    CambiarContrasenaView,
    # Usuarios
    UsuarioListView,
    UsuarioDetailView,
    CambiarEstadoUsuarioView,
    ActivarCuentaView,
    ReenviarInvitacionView,
    SolicitudCambioEmailView,
    ConfirmarCambioEmailView,
    Actualizar2FAView,
    ActualizarAvatarView,
    # Sesiones
    SesionesActivasView,
    RevocarSesionView,
    BotonPanicoView,
    # Roles
    RolesView,
    # Auditoría
    AuditoriaView,
    # Política
    PoliticaSeguridadView,
)

app_name = "security"

urlpatterns = [
    # ── Autenticación ────────────────────────────────────────────────────────
    path("auth/login/", LoginView.as_view(), name="login"),
    path("auth/verificar-otp/", VerificarOTPLoginView.as_view(), name="verificar-otp-login"),
    path("auth/logout/", CerrarSesionView.as_view(), name="logout"),
    path("auth/refresh/", RefrescarTokenView.as_view(), name="refresh-token"),
    path("auth/recuperar-password/", SolicitudRecuperacionView.as_view(), name="recuperar-password"),
    path("auth/cambiar-password-recuperacion/", CambiarContrasenaRecuperacionView.as_view(), name="cambiar-password-recuperacion"),
    path("auth/cambiar-password/", CambiarContrasenaView.as_view(), name="cambiar-password"),

    # ── Usuarios ──────────────────────────────────────────────────────────────
    path("usuarios/", UsuarioListView.as_view(), name="usuario-list"),
    path("usuarios/<int:id_usuario>/", UsuarioDetailView.as_view(), name="usuario-detail"),
    path("usuarios/<int:id_usuario>/estado/", CambiarEstadoUsuarioView.as_view(), name="cambiar-estado-usuario"),
    path("usuarios/activar-cuenta/", ActivarCuentaView.as_view(), name="activar-cuenta"),
    path("usuarios/reenviar-invitacion/", ReenviarInvitacionView.as_view(), name="reenviar-invitacion"),
    path("usuarios/cambiar-email/", SolicitudCambioEmailView.as_view(), name="cambiar-email"),
    path("usuarios/confirmar-cambio-email/", ConfirmarCambioEmailView.as_view(), name="confirmar-cambio-email"),
    path("usuarios/me/2fa/", Actualizar2FAView.as_view(), name="actualizar-2fa"),
    path("usuarios/me/avatar/", ActualizarAvatarView.as_view(), name="actualizar-avatar"),

    # ── Sesiones ──────────────────────────────────────────────────────────────
    path("sesiones/", SesionesActivasView.as_view(), name="sesiones-activas"),
    path("sesiones/<int:id_token>/", RevocarSesionView.as_view(), name="revocar-sesion"),
    path("sesiones/panico/", BotonPanicoView.as_view(), name="boton-panico"),

    # ── Roles y Permisos ──────────────────────────────────────────────────────
    path("roles/", RolesView.as_view(), name="roles"),

    # ── Auditoría ─────────────────────────────────────────────────────────────
    path("auditoria/", AuditoriaView.as_view(), name="auditoria"),

    # ── Política de Seguridad ─────────────────────────────────────────────────
    path("politica/", PoliticaSeguridadView.as_view(), name="politica-seguridad"),
]
