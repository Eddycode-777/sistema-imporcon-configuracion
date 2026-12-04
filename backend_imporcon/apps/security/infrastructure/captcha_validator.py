"""
Validador de Cloudflare Turnstile (CAPTCHA).
En modo desarrollo (TURNSTILE_BYPASS_DEV=True), omite la validación real.
"""

import requests
from django.conf import settings
from apps.security.application.interfaces import IValidadorCaptcha


class ValidadorTurnstile(IValidadorCaptcha):
    """
    Valida tokens CAPTCHA de Cloudflare Turnstile contra su API.
    En desarrollo se puede bypassear con TURNSTILE_BYPASS_DEV=True en .env.
    """

    URL_VERIFICACION = "https://challenges.cloudflare.com/turnstile/v0/siteverify"

    def validar(self, token: str, ip_cliente: str = None) -> bool:
        """
        Retorna True si el token CAPTCHA es válido.
        En modo bypass de desarrollo, siempre retorna True.
        """
        # Bypass para desarrollo (cuando no se tiene la clave real)
        if getattr(settings, "TURNSTILE_BYPASS_DEV", False):
            return True

        clave_secreta = getattr(settings, "TURNSTILE_SECRET_KEY", "")
        if not clave_secreta:
            # Sin bypass explicito se falla de forma segura.
            return False

        datos = {
            "secret": clave_secreta,
            "response": token,
        }
        if ip_cliente:
            datos["remoteip"] = ip_cliente

        try:
            respuesta = requests.post(
                self.URL_VERIFICACION,
                data=datos,
                timeout=5,
            )
            resultado = respuesta.json()
            return resultado.get("success", False)
        except requests.RequestException:
            # Si la API de Cloudflare no responde, se rechaza el token por seguridad
            return False
