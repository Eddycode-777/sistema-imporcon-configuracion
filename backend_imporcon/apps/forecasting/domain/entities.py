from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class FamiliaPredictiva:
    id_familia_predictiva: int
    codigo: str
    nombre: str
    descripcion: str
    activa: bool


@dataclass(frozen=True)
class SeriePredictiva:
    codigo: str
    nombre: str
    descripcion: str
    demanda_base: float
    probabilidad_seleccion: float
    cantidad_minima: int
    cantidad_tipica: int
    cantidad_maxima: int
    eventos: tuple[str, ...] = ()


@dataclass(frozen=True)
class ProductoDemo:
    codigo: str
    nombre: str
    categoria: str
    subcategoria: str
    serie: str
    piezas_por_presentacion: int


@dataclass(frozen=True)
class ClienteDemo:
    codigo: str
    tipo: str
    factor_volumen: float


@dataclass(frozen=True)
class DiaOperativo:
    fecha: date
    es_laborable: bool
    motivo_cierre: str
    eventos: tuple[str, ...]
    nivel_temporada: str


@dataclass(frozen=True)
class PedidoDemo:
    codigo: str
    fecha: date
    cliente: str
    tipo_cliente: str
    tipo_pedido: str
    origen: str = "sintetico_demo"


@dataclass(frozen=True)
class DetalleDemanda:
    pedido: str
    fecha: date
    producto: str
    serie: str
    cantidad_solicitada: int
    cantidad_vendida: int
    cantidad_no_atendida: int


@dataclass(frozen=True)
class EventoComercial:
    codigo: str
    nombre: str
    inicio: date
    fin: date
    series_aplicables: tuple[str, ...]


@dataclass(frozen=True)
class DatasetDemanda:
    calendario: tuple[DiaOperativo, ...]
    series: tuple[SeriePredictiva, ...]
    productos: tuple[ProductoDemo, ...]
    clientes: tuple[ClienteDemo, ...]
    eventos: tuple[EventoComercial, ...]
    pedidos: tuple[PedidoDemo, ...]
    detalles: tuple[DetalleDemanda, ...]


@dataclass(frozen=True)
class ConfiguracionModeloPredictivo:
    """Contrato inmutable de un artefacto Prophet disponible para pronosticar."""

    familia: str
    transformacion: str
    regresores: tuple[str, ...]
    fecha_corte: date
    estado: str
    origen_datos: str
    archivo_modelo: str
    sha256_modelo: str
    wape: Decimal | None = None
    sesgo: Decimal | None = None


@dataclass(frozen=True)
class EntradaModeloPredictivo:
    semana: date
    regresores: tuple[tuple[str, int], ...]


@dataclass(frozen=True)
class PrediccionModeloPredictivo:
    semana: date
    estimacion: Decimal
    limite_inferior: Decimal
    limite_superior: Decimal


@dataclass(frozen=True)
class PronosticoSemanal:
    semana: date
    demanda_estimada: int
    limite_inferior: int
    limite_superior: int


@dataclass(frozen=True)
class ResultadoPronostico:
    familia: str
    transformacion: str
    estado_modelo: str
    origen_datos: str
    fecha_corte_modelo: date
    total_demanda_estimada: int
    advertencias: tuple[str, ...]
    pronosticos: tuple[PronosticoSemanal, ...]


@dataclass(frozen=True)
class PronosticoFamiliaPlanificacion:
    familia: str
    demanda_hasta_llegada: int
    demanda_cobertura: int
    limite_inferior: int
    limite_superior: int
    estado_modelo: str
    transformacion: str
    advertencias: tuple[str, ...]
    pronosticos_hasta_llegada: tuple[PronosticoSemanal, ...]
    pronosticos_cobertura: tuple[PronosticoSemanal, ...]


@dataclass(frozen=True)
class ResultadoPlanificacionPronostico:
    fecha_estimada_llegada: date
    fecha_inicio_pronostico: date
    fecha_inicio_cobertura: date
    semanas_hasta_llegada: int
    semanas_cobertura: int
    resultados: tuple[PronosticoFamiliaPlanificacion, ...]


@dataclass(frozen=True)
class IngresoTransitoProducto:
    fecha_estimada_llegada: date
    cantidad_base: int


@dataclass(frozen=True)
class PresentacionCompraProducto:
    id_presentacion: int
    nombre: str
    factor_base: int


@dataclass(frozen=True)
class EstadoProductoPlanificacion:
    producto_id: int
    codigo_interno: str
    nombre: str
    familia: str
    stock_fisico: int | None
    cantidad_reservada: int
    stock_minimo: int | None
    ventas_comparables: int
    ingresos_transito: tuple[IngresoTransitoProducto, ...]
    presentacion_compra: PresentacionCompraProducto
    advertencias_datos: tuple[str, ...] = ()


@dataclass(frozen=True)
class DistribucionProductoCompra:
    producto_id: int
    codigo_interno: str
    nombre: str
    ventas_comparables: int
    producto_nuevo_sin_historial: bool
    participacion_porcentual: Decimal | None
    cantidad_objetivo_base: int | None
    presentacion_id: int
    presentacion_nombre: str
    factor_base: int
    cantidad_presentaciones: int | None
    cantidad_compra_base: int | None
    excedente_empaque_base: int | None


@dataclass(frozen=True)
class RecomendacionCompraFamilia:
    familia: str
    demanda_hasta_llegada: int
    demanda_cobertura: int
    stock_fisico: int | None
    cantidad_reservada: int
    stock_disponible: int | None
    stock_minimo: int
    ingresos_antes_llegada: int
    ingresos_durante_cobertura: int
    stock_proyectado_llegada: int | None
    necesidad_recomendada_base: int | None
    estado_modelo: str
    estado_calculo: str
    origen_distribucion: str
    suma_participacion: Decimal
    advertencias: tuple[str, ...]
    productos: tuple[DistribucionProductoCompra, ...]
    limite_inferior_cobertura: int = 0
    limite_superior_cobertura: int = 0


@dataclass(frozen=True)
class ResultadoNecesidadCompra:
    fecha_estimada_llegada: date
    fecha_inicio_pronostico: date
    fecha_inicio_cobertura: date
    semanas_cobertura: int
    recomendaciones: tuple[RecomendacionCompraFamilia, ...]


@dataclass(frozen=True)
class PlanificacionCompraGuardada:
    id_planificacion: int
    escenario: str
    estado: str
    creada_en: str
    pedido_borrador_id: int | None
    resultado: ResultadoNecesidadCompra


@dataclass(frozen=True)
class BorradorPedidoCreado:
    id_planificacion: int
    id_pedido: int
    numero_pedido: str
    estado: str
    origen: str
    creado_ahora: bool
