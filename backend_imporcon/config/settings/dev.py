from .base import *  # Importa toda la configuración base

# DEBUG activo en desarrollo
DEBUG = True

# En desarrollo local se permite trabajar sin depender de Cloudflare Turnstile.
TURNSTILE_BYPASS_DEV = os.getenv("TURNSTILE_BYPASS_DEV", "True") == "True"

# Hosts permitidos en desarrollo
ALLOWED_HOSTS = ["localhost", "127.0.0.1"]

# Opcional: logs detallados en dev
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': 'DEBUG',
    },
}

# Permitir todos los orígenes (solo para desarrollo)
CORS_ALLOW_ALL_ORIGINS = True

# Usar consola para correos en desarrollo (evita errores 500 por timeouts de SMTP)
#EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
