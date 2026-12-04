from decimal import Decimal
from enum import Enum


class ClasificacionCliente(str, Enum):
    NUEVO = "nuevo"
    FIJO = "fijo"


class EstadoCredito(str, Enum):
    HABILITADO = "habilitado"
    SUSPENDIDO = "suspendido"


MAX_DESCUENTO_PORCENTAJE = Decimal("50.00")
DESCUENTO_INICIAL_NUEVO = Decimal("10.00")
DESCUENTO_INICIAL_FIJO = Decimal("20.00")
CREDITOS_ACTIVOS_ESTANDAR = 2
LIMITE_CREDITO_ESTANDAR_BS = Decimal("5000.00")
LIMITE_CREDITO_MAXIMO_BS = Decimal("10000.00")

