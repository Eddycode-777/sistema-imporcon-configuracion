from datetime import timedelta

from .exceptions import ReglaReportes


MAXIMO_DIAS_REPORTE = 366


def validar_rango_fechas(fecha_desde, fecha_hasta):
    if fecha_desde > fecha_hasta:
        raise ReglaReportes("La fecha inicial no puede ser posterior a la fecha final.")
    if fecha_hasta - fecha_desde > timedelta(days=MAXIMO_DIAS_REPORTE):
        raise ReglaReportes("El rango máximo permitido es de 366 días.")


def validar_paginacion(pagina, tamano):
    if pagina < 1 or tamano < 1 or tamano > 100:
        raise ReglaReportes("La paginación solicitada no es válida.")
