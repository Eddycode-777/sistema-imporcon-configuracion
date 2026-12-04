import re
import unicodedata
from decimal import Decimal

from apps.clients.domain.constants import MAX_DESCUENTO_PORCENTAJE
from apps.clients.domain.exceptions import ReglaClientes


def normalizar_ci(valor: str) -> str | None:
    texto = unicodedata.normalize("NFKD", (valor or "").strip().upper())
    normalizada = re.sub(r"[^A-Z0-9]", "", texto)
    return normalizada or None


def validar_referencia(nombre: str, telefono: str) -> None:
    if bool((nombre or "").strip()) != bool((telefono or "").strip()):
        raise ReglaClientes(
            "Si registra una referencia personal, complete su nombre y teléfono."
        )


def validar_descuento(valor: Decimal) -> None:
    if valor < Decimal("0") or valor > MAX_DESCUENTO_PORCENTAJE:
        raise ReglaClientes("El descuento debe estar entre 0 % y 50 %.")

