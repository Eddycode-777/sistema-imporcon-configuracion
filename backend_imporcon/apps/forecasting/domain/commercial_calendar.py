import calendar
from datetime import date, timedelta


def fecha_pascua(anio: int) -> date:
    """Calcula Pascua mediante el algoritmo gregoriano Meeus/Jones/Butcher."""

    a = anio % 19
    b = anio // 100
    c = anio % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mes = (h + l - 7 * m + 114) // 31
    dia = ((h + l - 7 * m + 114) % 31) + 1
    return date(anio, mes, dia)


def feriados_operativos(anio: int) -> dict[date, str]:
    """Calendario usado para construir `dias_habiles` en el dataset demo v2."""

    pascua = fecha_pascua(anio)
    carnaval_lunes = pascua - timedelta(days=48)
    feriados = {
        date(anio, 1, 1): "Ano Nuevo",
        date(anio, 1, 22): "Estado Plurinacional",
        carnaval_lunes: "Carnaval",
        carnaval_lunes + timedelta(days=1): "Carnaval",
        pascua - timedelta(days=2): "Viernes Santo",
        date(anio, 5, 1): "Dia del Trabajo",
        pascua + timedelta(days=60): "Corpus Christi",
        date(anio, 6, 21): "Ano Nuevo Andino",
        date(anio, 8, 6): "Independencia de Bolivia",
        date(anio, 9, 24): "Aniversario de Santa Cruz",
        date(anio, 11, 2): "Todos los Difuntos",
        date(anio, 12, 25): "Navidad",
    }
    trasladables = ((1, 1), (1, 22), (5, 1), (6, 21), (8, 6), (12, 25))
    for mes, dia in trasladables:
        original = date(anio, mes, dia)
        if original.weekday() == calendar.SUNDAY:
            feriados[original + timedelta(days=1)] = f"Traslado de {feriados[original]}"

    # Excepciones oficiales incorporadas al calendario con el que se genero demo v2.
    if anio == 2026:
        feriados.update(
            {
                date(2026, 1, 2): "Feriado adicional de Ano Nuevo",
                date(2026, 6, 5): "Feriado adicional de Corpus Christi",
                date(2026, 8, 7): "Feriado adicional de Independencia",
                date(2026, 9, 25): "Feriado departamental adicional",
            }
        )
    return feriados


def periodos_comerciales(anio: int) -> dict[str, tuple[date, date]]:
    pascua = fecha_pascua(anio)
    carnaval = pascua - timedelta(days=48)
    return {
        "carnaval": (carnaval - timedelta(days=28), carnaval - timedelta(days=1)),
        "san_valentin": (date(anio, 1, 25), date(anio, 2, 14)),
        "dia_madre": (date(anio, 5, 6), date(anio, 5, 27)),
        "fiestas_patrias": (date(anio, 7, 16), date(anio, 8, 5)),
        "halloween": (date(anio, 10, 8), date(anio, 10, 31)),
        "navidad": (date(anio, 11, 24), date(anio, 12, 24)),
        "anio_nuevo": (date(anio, 12, 15), date(anio, 12, 31)),
    }


def inicio_semana(fecha: date) -> date:
    return fecha - timedelta(days=fecha.weekday())
