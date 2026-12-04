"""Configuración del staging local contenerizado."""

from .prod import *


DEBUG = False

ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1,backend").split(",")
    if host.strip()
]

# El staging local se publica por HTTP en localhost. La terminación TLS se
# valida posteriormente en el servidor real, por lo que estas banderas no se
# presentan como seguridad de producción.
SECURE_SSL_REDIRECT = False
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
CSRF_TRUSTED_ORIGINS = ["http://localhost", "http://localhost:8080"]
CORS_ALLOWED_ORIGINS = ["http://localhost", "http://localhost:8080"]

# Permite probar los flujos locales sin depender de claves reales de Turnstile.
TURNSTILE_BYPASS_DEV = os.getenv("TURNSTILE_BYPASS_DEV", "True") == "True"

# En contenedores los logs se envían a stdout para que `docker compose logs`
# conserve una única fuente de diagnóstico.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": os.getenv("LOG_LEVEL", "INFO")},
}
