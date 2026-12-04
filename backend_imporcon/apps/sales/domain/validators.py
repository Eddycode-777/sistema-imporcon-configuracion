from datetime import datetime

from apps.sales.domain.exceptions import ReglaPedido


def validar_cantidad(valor, campo="cantidad"):
    if isinstance(valor, bool) or not isinstance(valor, int) or valor <= 0:
        raise ReglaPedido(f"La {campo} debe ser un entero positivo.")


def validar_fecha_entrega(fecha: datetime | None):
    if fecha is None:
        raise ReglaPedido("Indique la fecha y hora acordadas de entrega.")


def validar_motivo(texto, etiqueta="motivo"):
    if len((texto or "").strip()) < 3:
        raise ReglaPedido(f"Explique el {etiqueta} con al menos 3 caracteres.")

