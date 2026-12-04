"""Contexto mínimo y confiable de la solicitud para la auditoría."""

from contextvars import ContextVar
from uuid import uuid4

from django.conf import settings


_contexto_auditoria = ContextVar("contexto_auditoria", default={})


def obtener_ip_confiable(request) -> str:
    """Usa X-Forwarded-For únicamente detrás de un proxy configurado."""
    remota = request.META.get("REMOTE_ADDR", "")
    proxies = set(getattr(settings, "TRUSTED_PROXY_IPS", []))
    if remota in proxies:
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if forwarded:
            return forwarded.split(",", 1)[0].strip()
    return remota


def crear_contexto_solicitud(request) -> dict:
    return {
        "ip_origen": obtener_ip_confiable(request),
        "user_agent": request.META.get("HTTP_USER_AGENT", "")[:500],
        "metodo_http": request.method,
        "ruta": request.path[:500],
        "id_correlacion": str(uuid4()),
    }


def establecer_contexto(contexto: dict):
    return _contexto_auditoria.set(contexto)


def restaurar_contexto(token) -> None:
    _contexto_auditoria.reset(token)


def contexto_actual() -> dict:
    return dict(_contexto_auditoria.get() or {})
