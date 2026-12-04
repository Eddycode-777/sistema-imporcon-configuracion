"""
Enviador de correos electrónicos via Brevo (SMTP).

Implementa IEnviadorEmail usando el backend SMTP de Django
configurado con las credenciales de Brevo en settings.py.
"""

from django.core.mail import send_mail
from django.conf import settings
from apps.security.application.interfaces import IEnviadorEmail


class EnviadorEmailBrevo(IEnviadorEmail):
    """
    Envía correos transaccionales del sistema IMPORCON usando Brevo SMTP.
    Los mensajes son texto plano simple, apropiados para un sistema de gestión.
    """

    def _remitente(self) -> str:
        return settings.DEFAULT_FROM_EMAIL or settings.EMAIL_HOST_USER

    def enviar_otp(self, email_destino: str, codigo: str, tipo: str, expira_min: int) -> None:
        """Envía un código OTP al usuario (login, recuperación o cambio de email)."""
        tipos_descripcion = {
            "LOGIN": "verificación de inicio de sesión",
            "RECUPERACION": "recuperación de contraseña",
            "CAMBIO_EMAIL": "confirmación de cambio de correo",
            "ACTIVACION": "activación de cuenta",
        }
        descripcion = tipos_descripcion.get(tipo, "verificación")

        asunto = f"IMPORCON — Código de {descripcion}"
        mensaje = (
            f"Hola,\n\n"
            f"Tu código de {descripcion} es:\n\n"
            f"    {codigo}\n\n"
            f"Este código es válido por {expira_min} minutos.\n"
            f"Si no solicitaste este código, ignora este mensaje.\n\n"
            f"— Sistema IMPORCON S.R.L."
        )
        send_mail(
            subject=asunto,
            message=mensaje,
            from_email=self._remitente(),
            recipient_list=[email_destino],
            fail_silently=False,
        )

    def enviar_activacion(self, email_destino: str, nombre: str, token: str) -> None:
        """Envía el enlace de activación de cuenta al nuevo usuario."""
        # La URL base del frontend se puede configurar en settings si se desea
        url_activacion = f"http://localhost:4200/activar-cuenta?token={token}"
        asunto = "IMPORCON — Activa tu cuenta"
        mensaje = (
            f"Hola, {nombre}.\n\n"
            f"El Administrador ha creado una cuenta para ti en el sistema IMPORCON S.R.L.\n\n"
            f"Para activar tu cuenta y definir tu contraseña, haz clic en el siguiente enlace:\n\n"
            f"    {url_activacion}\n\n"
            f"Este enlace es válido por 72 horas y es de un solo uso.\n"
            f"Si no esperabas este correo, ignóralo.\n\n"
            f"— Sistema IMPORCON S.R.L."
        )
        send_mail(
            subject=asunto,
            message=mensaje,
            from_email=self._remitente(),
            recipient_list=[email_destino],
            fail_silently=False,
        )

    def enviar_recuperacion(
        self, email_destino: str, nombre: str, codigo: str, expira_min: int
    ) -> None:
        """Envía el código OTP para recuperación de contraseña."""
        asunto = "IMPORCON — Recuperación de contraseña"
        mensaje = (
            f"Hola, {nombre}.\n\n"
            f"Recibimos una solicitud para restablecer la contraseña de tu cuenta.\n\n"
            f"Tu código de recuperación es:\n\n"
            f"    {codigo}\n\n"
            f"Este código es válido por {expira_min} minutos.\n"
            f"Si no solicitaste este cambio, ignora este mensaje. Tu contraseña no será modificada.\n\n"
            f"— Sistema IMPORCON S.R.L."
        )
        send_mail(
            subject=asunto,
            message=mensaje,
            from_email=self._remitente(),
            recipient_list=[email_destino],
            fail_silently=False,
        )
