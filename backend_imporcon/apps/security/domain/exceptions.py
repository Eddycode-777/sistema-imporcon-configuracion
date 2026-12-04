"""
Excepciones del dominio de seguridad.

Define los errores propios del negocio. Son excepciones puras de Python,
sin dependencia de Django ni de ninguna librería externa.

La capa de Presentation (views.py) las captura y las convierte en
respuestas HTTP apropiadas a través del manejador global en core/exceptions.py.

Principio SOLID aplicado:
    - Single Responsibility: cada excepción representa un único tipo de error
      del dominio, con mensaje y código propio.
"""


class ErrorDominio(Exception):
    """
    Clase base para todas las excepciones del dominio de seguridad.
    Centraliza el código HTTP sugerido y el mensaje por defecto.
    """
    codigo_http: int = 400
    mensaje_defecto: str = "Error en el dominio de seguridad."

    def __init__(self, mensaje: str = None):
        self.mensaje = mensaje or self.mensaje_defecto
        super().__init__(self.mensaje)


# ─── Autenticación ────────────────────────────────────────────────────────────

class CredencialesInvalidasError(ErrorDominio):
    """Usuario o contraseña incorrectos."""
    codigo_http = 401
    mensaje_defecto = "Credenciales inválidas."


class CuentaBloqueadaError(ErrorDominio):
    """
    Cuenta bloqueada temporalmente por exceso de intentos fallidos.
    Se incluye la fecha de desbloqueo en el mensaje.
    """
    codigo_http = 403
    mensaje_defecto = "La cuenta está bloqueada temporalmente."

    def __init__(self, mensaje: str = None, bloqueado_hasta=None):
        super().__init__(mensaje)
        self.bloqueado_hasta = bloqueado_hasta


class CuentaInactivaError(ErrorDominio):
    """La cuenta existe pero su estado no es ACTIVO."""
    codigo_http = 403
    mensaje_defecto = "La cuenta no está activa."


class CambioPasswordRequeridoError(ErrorDominio):
    """
    El usuario debe cambiar su contraseña antes de continuar.
    Aplica en: primer login tras activación con clave temporal,
    o al reactivar una cuenta desactivada.
    """
    codigo_http = 403
    mensaje_defecto = "Se requiere cambiar la contraseña antes de continuar."


# ─── OTP ─────────────────────────────────────────────────────────────────────

class OTPInvalidoError(ErrorDominio):
    """El código OTP ingresado no coincide o no existe."""
    codigo_http = 400
    mensaje_defecto = "El código OTP ingresado es inválido."


class OTPExpiradoError(ErrorDominio):
    """El código OTP ha superado su tiempo de vigencia (10 minutos)."""
    codigo_http = 400
    mensaje_defecto = "El código OTP ha expirado. Solicita uno nuevo."


class OTPYaUsadoError(ErrorDominio):
    """El código OTP ya fue utilizado previamente."""
    codigo_http = 400
    mensaje_defecto = "Este código OTP ya fue utilizado."


class OTPMaxIntentosError(ErrorDominio):
    """
    Se superó el límite de intentos de validación del código OTP (máx. 5).
    El código queda inválido y el usuario debe solicitar uno nuevo.
    """
    codigo_http = 400
    mensaje_defecto = "Se superó el límite de intentos. Solicita un nuevo código OTP."


# ─── Activación de cuenta ─────────────────────────────────────────────────────

class TokenActivacionInvalidoError(ErrorDominio):
    """El token de activación de cuenta no existe, ya fue usado o expiró."""
    codigo_http = 400
    mensaje_defecto = "El enlace de activación es inválido o ha expirado."


# ─── Contraseñas ──────────────────────────────────────────────────────────────

class ContrasenaReutilizadaError(ErrorDominio):
    """La nueva contraseña coincide con una usada recientemente."""
    codigo_http = 400
    mensaje_defecto = "No puedes reutilizar una contraseña reciente."


class ContrasenaDebilError(ErrorDominio):
    """La contraseña no cumple los requisitos de complejidad."""
    codigo_http = 400
    mensaje_defecto = "La contraseña no cumple los requisitos de seguridad."


# ─── Sesiones ─────────────────────────────────────────────────────────────────

class SesionRevocadaError(ErrorDominio):
    """El token de sesión fue revocado (cierre de sesión o botón de pánico)."""
    codigo_http = 401
    mensaje_defecto = "La sesión ha sido revocada. Inicia sesión nuevamente."


class SesionExpiradaError(ErrorDominio):
    """El token de sesión expiró por tiempo o inactividad."""
    codigo_http = 401
    mensaje_defecto = "La sesión ha expirado. Inicia sesión nuevamente."


class TokenInvalidoError(ErrorDominio):
    """El JWT no es válido (firma incorrecta, mal formado, etc.)."""
    codigo_http = 401
    mensaje_defecto = "Token de autenticación inválido."


# ─── Autorización ─────────────────────────────────────────────────────────────

class PermisoDenegadoError(ErrorDominio):
    """El usuario no tiene permisos suficientes para esta acción."""
    codigo_http = 403
    mensaje_defecto = "No tiene permisos para realizar esta acción."


# ─── Rate Limiting ────────────────────────────────────────────────────────────

class RateLimitExcedidoError(ErrorDominio):
    """Se excedió el límite de solicitudes en el período de tiempo definido."""
    codigo_http = 429
    mensaje_defecto = "Demasiadas solicitudes. Intenta más tarde."


# ─── Captcha ──────────────────────────────────────────────────────────────────

class CaptchaInvalidoError(ErrorDominio):
    """La validación del CAPTCHA (Cloudflare Turnstile) falló."""
    codigo_http = 400
    mensaje_defecto = "La verificación CAPTCHA falló. Intenta nuevamente."


# ─── Usuarios ─────────────────────────────────────────────────────────────────

class UsuarioNoEncontradoError(ErrorDominio):
    """No se encontró el usuario solicitado."""
    codigo_http = 404
    mensaje_defecto = "Usuario no encontrado."


class UsernameYaExisteError(ErrorDominio):
    """El username ya está registrado en el sistema."""
    codigo_http = 409
    mensaje_defecto = "El nombre de usuario ya está en uso."


class EmailYaRegistradoError(ErrorDominio):
    """El correo electrónico ya está asociado a otra cuenta."""
    codigo_http = 409
    mensaje_defecto = "El correo electrónico ya está registrado."


class AdminAutoDesactivacionError(ErrorDominio):
    """
    Un Administrador no puede desactivar su propia cuenta.
    Evita que el sistema quede sin ningún Administrador operativo.
    """
    codigo_http = 403
    mensaje_defecto = "Un Administrador no puede desactivar su propia cuenta."
