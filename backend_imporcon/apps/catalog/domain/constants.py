from enum import Enum


UNIDADES_BASE_PERMITIDAS = (
    "Pieza",
    "Unidad",
    "Set",
    "Par",
    "Bolsa",
    "Bolsita",
    "Paquete",
    "Rollo",
)

# Los empaques se ordenan desde el nivel comercial más pequeño al más grande.
# La unidad base siempre ocupa el nivel cero, sin importar su nombre.
NIVELES_EMPAQUE = {
    "Paquete": 1,
    "Caja": 2,
    "Caja máster": 3,
    "Bulto": 4,
    "Cajón": 4,
}
TIPOS_EMPAQUE_PERMITIDOS = tuple(NIVELES_EMPAQUE)


class EstadoGtin(str, Enum):
    DISPONIBLE = "disponible"
    ASIGNADO = "asignado"
    RETIRADO = "retirado"


class SimbologiaCodigo(str, Enum):
    EAN13 = "ean13"
    CODE128 = "code128"


class OrigenCodigo(str, Enum):
    GTIN_AUTORIZADO = "gtin_autorizado"
    INTERNO_GENERADO = "interno_generado"


class EstadoCodigo(str, Enum):
    VIGENTE = "vigente"
    RETIRADO = "retirado"


class AccionEmision(str, Enum):
    IMPRESION = "impresion"
    DESCARGA = "descarga"


class FormatoEmision(str, Enum):
    PDF = "pdf"
    SVG = "svg"
