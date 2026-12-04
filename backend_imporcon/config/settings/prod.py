from .base import *  # Importa toda la configuración base

# DEBUG desactivado en producción
DEBUG = False

# Reutiliza una conexión por worker durante un tiempo acotado. Esto reduce la
# apertura repetida de conexiones sin mantenerlas indefinidamente.
DATABASES["default"]["CONN_MAX_AGE"] = int(
    os.getenv("DB_CONN_MAX_AGE", "60")
)
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True

# Redis respalda el limitador de intentos de login, OTP y recuperación. La URL
# se obtiene del entorno para no incorporar credenciales en el código.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": os.getenv("REDIS_URL", "redis://127.0.0.1:6379/1"),
        "TIMEOUT": int(os.getenv("CACHE_DEFAULT_TIMEOUT", "300")),
        "KEY_PREFIX": "imporcon",
        "OPTIONS": {
            "socket_connect_timeout": 5,
            "socket_timeout": 5,
        },
    }
}

# El CAPTCHA nunca puede quedar omitido por herencia de la configuracion base.
# Si Turnstile no esta configurado o no responde, la validacion falla de forma segura.
TURNSTILE_BYPASS_DEV = False

# Hosts permitidos en producción
ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv("ALLOWED_HOSTS", "").split(",")
    if host.strip()
]

# Seguridad extra
CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CSRF_TRUSTED_ORIGINS", "").split(",")
    if origin.strip()
]
SECURE_SSL_REDIRECT = os.getenv("SECURE_SSL_REDIRECT") == "True"
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

# Logs más discretos
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {
        'file': {
            'level': 'WARNING',
            'class': 'logging.FileHandler',
            'filename': os.path.join(BASE_DIR, 'logs', 'django.log'),
        },
    },
    'root': {
        'handlers': ['file'],
        'level': 'WARNING',
    },
}

# Permitir solo dominios específicos en producción
CORS_ALLOW_ALL_ORIGINS = False
CORS_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
]

