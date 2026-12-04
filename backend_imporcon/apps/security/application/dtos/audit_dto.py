"""DTOs de auditoría de acceso."""

from dataclasses import dataclass
from typing import Any, Optional, List
from apps.security.domain.constants import TipoEvento, SeveridadEvento, ResultadoEvento


@dataclass(frozen=True)
class RegistrarEventoDTO:
    """
    Datos para registrar un nuevo evento en la auditoría.
    El campo detalle nunca debe contener valores sensibles.
    """
    tipo_evento: TipoEvento
    severidad: SeveridadEvento
    resultado: ResultadoEvento
    ip_origen: str
    id_usuario: Optional[int] = None    # Nullable: ej. login fallido con usuario inexistente
    detalle: Optional[str] = None       # Información adicional, sin datos sensibles
    modulo: str = "SEGURIDAD"
    tipo_objeto: Optional[str] = None
    objeto_id: Optional[str] = None
    motivo: Optional[str] = None
    cambios: Optional[dict[str, Any]] = None
    contexto: Optional[dict[str, Any]] = None
    id_correlacion: Optional[str] = None
    exigir_persistencia: bool = False


@dataclass(frozen=True)
class EventoAuditoriaDTO:
    """Representación de un evento de auditoría para respuestas de la API."""
    id_evento: int
    id_usuario: Optional[int]
    username: Optional[str]             # Desnormalizado para comodidad en la UI
    tipo_evento: str
    severidad: str
    fecha_hora: str                     # ISO 8601
    ip_origen: str
    resultado: str
    detalle: Optional[str]
    modulo: str = "SEGURIDAD"
    tipo_objeto: Optional[str] = None
    objeto_id: Optional[str] = None
    motivo: Optional[str] = None
    cambios: Optional[dict] = None
    contexto: Optional[dict] = None
    id_correlacion: Optional[str] = None
    actor_username: Optional[str] = None


@dataclass(frozen=True)
class FiltroAuditoriaDTO:
    """Filtros para consultar el historial de auditoría."""
    id_usuario: Optional[int] = None
    tipo_evento: Optional[str] = None
    severidad: Optional[str] = None
    resultado: Optional[str] = None
    fecha_desde: Optional[str] = None   # ISO 8601
    fecha_hasta: Optional[str] = None
    ip_origen: Optional[str] = None
    modulo: Optional[str] = None
    tipo_objeto: Optional[str] = None
    objeto_id: Optional[str] = None
    pagina: int = 1
    por_pagina: int = 50


@dataclass(frozen=True)
class ListaAuditoriaResponseDTO:
    """Respuesta paginada del listado de eventos de auditoría."""
    total: int
    pagina: int
    por_pagina: int
    eventos: List[EventoAuditoriaDTO]
