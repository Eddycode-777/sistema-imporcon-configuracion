from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class SolicitudPronosticoDTO:
    familia: str
    fecha_desde: date
    semanas: int


@dataclass(frozen=True)
class SolicitudPlanificacionPronosticoDTO:
    fecha_estimada_llegada: date
    semanas_cobertura: int
    familias: tuple[str, ...]


@dataclass(frozen=True)
class ParticipacionProductoDTO:
    producto_id: int
    porcentaje: Decimal


@dataclass(frozen=True)
class DistribucionManualFamiliaDTO:
    familia: str
    participaciones: tuple[ParticipacionProductoDTO, ...]


@dataclass(frozen=True)
class SolicitudNecesidadCompraDTO:
    fecha_estimada_llegada: date
    semanas_cobertura: int
    familias: tuple[str, ...]
    distribuciones_manuales: tuple[DistribucionManualFamiliaDTO, ...] = ()


@dataclass(frozen=True)
class GuardarPlanificacionCompraDTO:
    fecha_estimada_llegada: date
    semanas_cobertura: int
    familias: tuple[str, ...]
    escenario: str
    usuario_id: int
    distribuciones_manuales: tuple[DistribucionManualFamiliaDTO, ...] = ()


@dataclass(frozen=True)
class CrearBorradorPedidoDTO:
    planificacion_id: int
    agente_compra_id: int
    clave_idempotencia: str
    usuario_id: int
