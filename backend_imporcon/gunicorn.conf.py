import os


# Tres procesos síncronos son proporcionales a la carga inicial de IMPORCON.
# Cada proceso atiende una solicitud a la vez y conserva, como máximo habitual,
# una conexión web persistente con PostgreSQL.
bind = os.getenv("GUNICORN_BIND", "127.0.0.1:8000")
workers = int(os.getenv("GUNICORN_WORKERS", "3"))
worker_class = "sync"
threads = 1

# Evita que una solicitud bloqueada ocupe un worker indefinidamente.
timeout = int(os.getenv("GUNICORN_TIMEOUT", "30"))
graceful_timeout = int(os.getenv("GUNICORN_GRACEFUL_TIMEOUT", "30"))
keepalive = int(os.getenv("GUNICORN_KEEPALIVE", "5"))

# Nginx registra los accesos; Gunicorn conserva errores y eventos del proceso.
accesslog = None
errorlog = "-"
loglevel = os.getenv("GUNICORN_LOG_LEVEL", "info")
