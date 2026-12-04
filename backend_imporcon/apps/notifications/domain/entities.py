from dataclasses import dataclass, field


@dataclass(frozen=True)
class EventoNotificacion:
    tipo: str
    nivel: str
    clave_evento: str
    titulo: str
    mensaje: str
    ruta: str
    datos: dict = field(default_factory=dict)
