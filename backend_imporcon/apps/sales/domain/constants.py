from enum import Enum


class EstadoPedido(str, Enum):
    BORRADOR = "borrador"
    PENDIENTE_PREPARACION = "pendiente_preparacion"
    EN_PREPARACION = "en_preparacion"
    PREPARADO = "preparado"
    CANCELADO = "cancelado"
    CONVERTIDO_VENTA = "convertido_venta"


class TipoEventoPreparacion(str, Enum):
    ESCANEO = "escaneo"
    CONTEO = "conteo"
    REVERSION = "reversion"


class EstadoIncidencia(str, Enum):
    ABIERTA = "abierta"
    RESUELTA = "resuelta"


ESTADOS_CON_RESERVA = {
    EstadoPedido.PENDIENTE_PREPARACION.value,
    EstadoPedido.EN_PREPARACION.value,
    EstadoPedido.PREPARADO.value,
}


class EstadoVenta(str, Enum):
    BORRADOR = "borrador"
    CONFIRMADA = "confirmada"
    ANULADA = "anulada"


class CondicionPago(str, Enum):
    CONTADO = "contado"
    CREDITO = "credito"


class TipoPago(str, Enum):
    PAGO_VENTA = "pago_venta"
    ABONO = "abono"


class FrecuenciaPlanPago(str, Enum):
    SEMANAL = "semanal"
    QUINCENAL = "quincenal"
    MENSUAL = "mensual"


class EstadoPago(str, Enum):
    CONFIRMADO = "confirmado"
    ANULADO = "anulado"


class MedioPago(str, Enum):
    EFECTIVO = "efectivo"
    TRANSFERENCIA = "transferencia"
    QR = "qr"
    OTRO = "otro"
