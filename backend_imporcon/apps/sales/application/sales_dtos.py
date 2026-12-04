from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal


@dataclass
class LineaVentaDTO:
    producto_id: int
    presentacion_id: int
    cantidad: int


@dataclass
class MedioPagoDTO:
    medio: str
    monto_aplicado: Decimal
    monto_recibido: Decimal
    referencia: str = ""


@dataclass
class AplicacionPagoDTO:
    venta_id: int
    monto_aplicado: Decimal
    cuota_id: int | None = None


@dataclass
class PlanPagoConfirmacionDTO:
    frecuencia: str
    numero_cuotas: int
    fecha_primera_cuota: date
    tasa_interes_mensual: Decimal = Decimal("0.00")


@dataclass
class ConfirmarVentaDTO:
    cliente_id: int
    condicion_pago: str
    identidad_verificada: bool
    clave_idempotencia: str
    descuento_aplicado: Decimal = Decimal("0.00")
    lineas: list[LineaVentaDTO] = field(default_factory=list)
    medios: list[MedioPagoDTO] = field(default_factory=list)
    motivo_descuento: str = ""
    numero_nota_fisica: str | None = None
    pedido_id: int | None = None
    plan_pago: PlanPagoConfirmacionDTO | None = None


@dataclass
class RegistrarPagoDTO:
    cliente_id: int
    tipo: str
    clave_idempotencia: str
    medios: list[MedioPagoDTO]
    aplicaciones: list[AplicacionPagoDTO] = field(default_factory=list)
    fecha_pago: datetime | None = None
    observacion: str = ""


@dataclass
class CrearPlanPagoDTO:
    venta_id: int
    frecuencia: str
    numero_cuotas: int
    fecha_primera_cuota: date
    tasa_interes_mensual: Decimal = Decimal("0.00")
