from decimal import Decimal, InvalidOperation

from apps.catalog.domain.exceptions import ReglaCatalogoError
from apps.catalog.domain.constants import NIVELES_EMPAQUE, UNIDADES_BASE_PERMITIDAS


def validar_nombre(nombre: str, etiqueta: str) -> None:
    if not (nombre or "").strip():
        raise ReglaCatalogoError(f"El nombre de {etiqueta} es obligatorio.")


def validar_factor(factor: int | None) -> None:
    if factor is None:
        raise ReglaCatalogoError("La cantidad del contenido es obligatoria.")
    if isinstance(factor, bool) or int(factor) != factor or factor <= 0:
        raise ReglaCatalogoError("La cantidad del contenido debe ser un entero positivo.")


def validar_factor_empaque(factor: int | None) -> None:
    validar_factor(factor)
    if factor < 2:
        raise ReglaCatalogoError(
            "Un empaque debe contener al menos dos unidades de la presentación inferior."
        )


def validar_tipo_empaque(nombre: str) -> str:
    normalizado = (nombre or "").strip()
    if normalizado not in NIVELES_EMPAQUE:
        raise ReglaCatalogoError("Seleccione un tipo de empaque estandarizado.")
    return normalizado


def validar_jerarquia_empaque(nombre: str, contenida) -> None:
    if contenida.es_base:
        return
    nivel_contenedor = NIVELES_EMPAQUE.get(nombre)
    nivel_contenido = NIVELES_EMPAQUE.get(contenida.nombre)
    if nivel_contenedor is None or nivel_contenido is None or nivel_contenedor <= nivel_contenido:
        raise ReglaCatalogoError(
            "El empaque solo puede contener la unidad base o un empaque de nivel inferior."
        )


def validar_precio(precio) -> None:
    if precio is None:
        return
    try:
        valor = Decimal(str(precio))
    except (InvalidOperation, TypeError, ValueError):
        raise ReglaCatalogoError("El precio de lista debe ser un número válido.")
    if valor < 0:
        raise ReglaCatalogoError("El precio de lista no puede ser negativo.")


def validar_categoria_padre(categoria_id: int | None, padre_id: int | None) -> None:
    if categoria_id is not None and categoria_id == padre_id:
        raise ReglaCatalogoError("Una categoría no puede depender de sí misma.")


def validar_foto(archivo_url: str) -> None:
    if not (archivo_url or "").strip():
        raise ReglaCatalogoError("La referencia de la fotografía es obligatoria.")


def validar_unidad_base(unidad: str) -> str:
    normalizada = (unidad or "").strip()
    if normalizada not in UNIDADES_BASE_PERMITIDAS:
        raise ReglaCatalogoError("Seleccione una unidad base estandarizada.")
    return normalizada


def validar_ean13(valor: str) -> str:
    codigo = (valor or "").strip()
    if len(codigo) != 13 or not codigo.isdigit():
        raise ReglaCatalogoError("El EAN-13 debe contener exactamente 13 dígitos.")
    suma = sum(int(digito) * (1 if indice % 2 == 0 else 3)
               for indice, digito in enumerate(codigo[:12]))
    esperado = (10 - suma % 10) % 10
    if int(codigo[-1]) != esperado:
        raise ReglaCatalogoError("El dígito de control del EAN-13 no es válido.")
    return codigo


def validar_copias(copias: int) -> None:
    if isinstance(copias, bool) or not isinstance(copias, int) or copias <= 0:
        raise ReglaCatalogoError("La cantidad de copias debe ser un entero positivo.")
