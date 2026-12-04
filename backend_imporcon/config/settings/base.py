"""
Configuración base de Django para el proyecto IMPORCON S.R.L.

Este archivo define la configuración compartida entre todos los entornos
(desarrollo y producción). Las configuraciones específicas de cada entorno
se encuentran en dev.py y prod.py.

Arquitectura: Capas con Inyección de Dependencias
Stack: Django 6.0 + DRF 3.16 + PostgreSQL
"""

from pathlib import Path
import os
from dotenv import load_dotenv

# ─── Rutas base ───────────────────────────────────────────────────────────────
# BASE_DIR apunta a la raíz del proyecto (backend_imporcon/)
BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(os.path.join(BASE_DIR, ".env"))

# ─── Seguridad general ────────────────────────────────────────────────────────
SECRET_KEY = os.getenv("SECRET_KEY")
DEBUG = os.getenv("DEBUG") == "True"
ALLOWED_HOSTS = []
TRUSTED_PROXY_IPS = [
    ip.strip() for ip in os.getenv("TRUSTED_PROXY_IPS", "").split(",") if ip.strip()
]

# ─── Aplicaciones instaladas ──────────────────────────────────────────────────
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    # Módulos del sistema IMPORCON
    'apps.security',
    'apps.supply',
    'apps.catalog',
    'apps.inventory',
    'apps.clients',
    'apps.sales',
    'apps.dashboard',
    'apps.reports',
    'apps.forecasting',
    'apps.notifications',
    # Paquetes de terceros
    'rest_framework',
    'corsheaders',
]

# ─── Middleware ───────────────────────────────────────────────────────────────
MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    # Middleware personalizado: verifica estado del usuario en cada request
    'core.middlewares.MiddlewareVerificacionSesion',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

# ─── Base de datos ────────────────────────────────────────────────────────────
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': os.getenv("DB_NAME"),
        'USER': os.getenv("DB_USER"),
        'PASSWORD': os.getenv("DB_PASSWORD"),
        'HOST': os.getenv("DB_HOST"),
        'PORT': os.getenv("DB_PORT"),
        # Desarrollo y pruebas cierran la conexión al finalizar cada petición.
        # La configuración de producción sobrescribe estos valores.
        'CONN_MAX_AGE': 0,
        'CONN_HEALTH_CHECKS': False,
    }
}

# Caché aislada para desarrollo y pruebas unitarias. Los entornos de staging y
# producción reemplazan este backend por Redis sin hacer que la suite local
# dependa de un servicio externo.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "imporcon-local-cache",
        "TIMEOUT": 300,
        "KEY_PREFIX": "imporcon",
    }
}

# ─── Hashing de contraseñas ───────────────────────────────────────────────────
# Argon2 como algoritmo principal (más resistente a ataques por GPU).
# PBKDF2 como respaldo por compatibilidad con Django.
PASSWORD_HASHERS = [
    'django.contrib.auth.hashers.Argon2PasswordHasher',
    'django.contrib.auth.hashers.PBKDF2PasswordHasher',
]

# ─── Validadores de contraseña ────────────────────────────────────────────────
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# ─── Django REST Framework ────────────────────────────────────────────────────
REST_FRAMEWORK = {
    # Se usa autenticación JWT personalizada (no la de DRF por defecto)
    'DEFAULT_AUTHENTICATION_CLASSES': [],
    # Por defecto se requiere estar autenticado
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    # Respuestas de error en formato JSON consistente
    'EXCEPTION_HANDLER': 'core.exceptions.manejador_excepcion_global',
    # Formato de fecha/hora en ISO 8601
    'DATETIME_FORMAT': '%Y-%m-%dT%H:%M:%SZ',
}

# ─── Email (Brevo SMTP) ───────────────────────────────────────────────────────
EMAIL_BACKEND = os.getenv(
    "EMAIL_BACKEND", "django.core.mail.backends.smtp.EmailBackend"
)
EMAIL_HOST = os.getenv("EMAIL_HOST", "smtp-relay.brevo.com")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", 587))
EMAIL_USE_TLS = os.getenv("EMAIL_USE_TLS", "True") == "True"
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "")
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:4200")

# ─── JWT personalizado ────────────────────────────────────────────────────────
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", SECRET_KEY)
JWT_ACCESS_TOKEN_EXPIRY_MINUTES = int(os.getenv("JWT_ACCESS_TOKEN_EXPIRY_MINUTES", 90))
JWT_REFRESH_TOKEN_EXPIRY_DAYS = int(os.getenv("JWT_REFRESH_TOKEN_EXPIRY_DAYS", 7))
JWT_REFRESH_TOKEN_EXPIRY_DAYS_RECORDARME = int(os.getenv("JWT_REFRESH_TOKEN_EXPIRY_DAYS_RECORDARME", 30))

# ─── Cloudflare Turnstile (CAPTCHA) ───────────────────────────────────────────
TURNSTILE_SECRET_KEY = os.getenv("TURNSTILE_SECRET_KEY", "")
# En True, omite la validación real de Turnstile durante el desarrollo
TURNSTILE_BYPASS_DEV = os.getenv("TURNSTILE_BYPASS_DEV", "True") == "True"

# ─── CORS ─────────────────────────────────────────────────────────────────────
CORS_ALLOW_ALL_ORIGINS = False
CORS_ALLOWED_ORIGINS = []  # Se define en dev.py y prod.py

# ─── Internacionalización ─────────────────────────────────────────────────────
LANGUAGE_CODE = 'es-bo'
TIME_ZONE = 'America/La_Paz'
USE_I18N = True
USE_TZ = True

# ─── Archivos estáticos y medios ───────────────────────────────────────────────
STATIC_URL = '/static/'
STATIC_ROOT = os.path.join(BASE_DIR, 'staticfiles')
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

MEDIA_URL = '/media/'
MEDIA_ROOT = os.path.join(BASE_DIR, 'media')

# ─── Logging de auditoría ─────────────────────────────────────────────────────
# Directorio donde se guardan los logs de auditoría en modo archivo
AUDIT_LOG_DIR = os.path.join(BASE_DIR, "logs")

# Paquete de modelos generado en la etapa 4. En produccion se configura mediante
# FORECASTING_MODELS_DIR para mantener los artefactos fuera del codigo fuente.
FORECASTING_MODELS_DIR = Path(
    os.getenv(
        "FORECASTING_MODELS_DIR",
        str(
            BASE_DIR.parent
            / "outputs"
            / "demanda_demo_v3"
            / "modelos_prophet_demo_v3_controlado"
        ),
    )
)

