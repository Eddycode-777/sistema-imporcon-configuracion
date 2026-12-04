from enum import Enum


class TipoNotificacion(str, Enum):
    STOCK_BAJO = "stock_bajo"
    PRODUCTO_AGOTADO = "producto_agotado"
    PEDIDO_PREPARADO = "pedido_preparado"
    CUOTA_VENCIDA = "cuota_vencida"
    LLEGADA_PROXIMA = "llegada_proxima"


class NivelNotificacion(str, Enum):
    INFO = "info"
    ADVERTENCIA = "advertencia"
    CRITICA = "critica"


DIAS_ANTICIPACION_LLEGADA = 7
DIAS_RETENCION_HISTORICA = 180
