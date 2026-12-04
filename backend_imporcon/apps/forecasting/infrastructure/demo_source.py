import calendar
import math
import random
from datetime import date, timedelta

from apps.forecasting.application.interfaces import IFuenteDatasetDemanda
from apps.forecasting.domain.entities import (
    ClienteDemo,
    DatasetDemanda,
    DetalleDemanda,
    DiaOperativo,
    EventoComercial,
    PedidoDemo,
    ProductoDemo,
    SeriePredictiva,
)


def _pascua(anio: int) -> date:
    """Algoritmo gregoriano de Meeus/Jones/Butcher."""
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


def _series() -> tuple[SeriePredictiva, ...]:
    return (
        SeriePredictiva(
            "GLOBOS_LATEX", "Globos de latex", "Globos de latex de uso general.",
            1.0, 1.00, 100, 700, 8000,
            ("carnaval", "halloween", "navidad", "anio_nuevo"),
        ),
        SeriePredictiva(
            "GLOBOS_METALIZADOS", "Globos metalizados",
            "Figuras, numeros, letras y corazones.", 0.80, 0.75, 12, 240, 3000,
            ("san_valentin", "dia_madre", "halloween", "navidad", "anio_nuevo"),
        ),
        SeriePredictiva(
            "BANDERINES_DECORACION", "Banderines y decoracion",
            "Banderines, guirnaldas, letreros y cortinas.", 0.90, 0.85, 24, 300,
            5000, ("fiestas_patrias", "halloween", "navidad"),
        ),
        SeriePredictiva(
            "MESA_DESECHABLE", "Mesa desechable",
            "Vasos, platos, servilletas y manteles.", 0.85, 0.80, 50, 400, 5000,
            ("halloween", "navidad", "anio_nuevo"),
        ),
        SeriePredictiva(
            "VELAS_Y_TORTAS", "Velas y tortas",
            "Velas, toppers y accesorios para torta.", 0.65, 0.55, 12, 120, 1200,
        ),
        SeriePredictiva(
            "EMPAQUE_REGALO", "Empaque y regalo",
            "Bolsas, cajas, papel, cintas y lazos.", 0.70, 0.60, 25, 250, 3000,
            ("san_valentin", "dia_madre", "navidad"),
        ),
        SeriePredictiva(
            "FLORES_Y_ARREGLOS", "Flores y arreglos",
            "Flores artificiales, ramos y accesorios para arreglos.",
            0.18, 0.22, 12, 120, 1800,
            ("san_valentin", "dia_madre"),
        ),
        SeriePredictiva(
            "COTILLON_ACCESORIOS", "Cotillon y accesorios",
            "Vinchas, coronas, antifaces, pitos y accesorios.", 0.75, 0.65, 24,
            300, 6000, ("carnaval", "halloween", "anio_nuevo"),
        ),
        SeriePredictiva(
            "DISFRACES_CARACTERIZACION", "Disfraces y caracterizacion",
            "Mascaras, pelucas, sombreros y maquillaje.", 0.35, 0.35, 12, 120,
            2000, ("carnaval", "halloween"),
        ),
        SeriePredictiva(
            "JUEGOS_AGUA", "Juegos de agua",
            "Chisquetes, pistolas y globos de agua.", 0.20, 0.20, 24, 240, 5000,
            ("carnaval",),
        ),
        SeriePredictiva(
            "ILUMINACION_EFECTOS", "Iluminacion y efectos",
            "Luces LED, bengalas y accesorios luminosos.", 0.30, 0.28, 12, 100,
            1500, ("halloween", "navidad", "anio_nuevo"),
        ),
        SeriePredictiva(
            "HALLOWEEN_EXCLUSIVO", "Halloween exclusivo",
            "Productos que solo se comercializan para Halloween.", 0.04, 0.08, 12,
            180, 3000, ("halloween",),
        ),
        SeriePredictiva(
            "NAVIDAD_ANIO_NUEVO", "Navidad y Ano Nuevo",
            "Productos exclusivos de Navidad y Ano Nuevo.", 0.05, 0.10, 12, 240,
            4000, ("navidad", "anio_nuevo"),
        ),
    )


def _productos() -> tuple[ProductoDemo, ...]:
    datos = (
        ("DEM-001", "Globo latex surtido", "Globos", "Globos de latex", "GLOBOS_LATEX", 100),
        ("DEM-002", "Globo latex rojo", "Globos", "Globos de latex", "GLOBOS_LATEX", 100),
        ("DEM-003", "Globo latex amarillo", "Globos", "Globos de latex", "GLOBOS_LATEX", 100),
        ("DEM-004", "Globo metalizado corazon", "Globos", "Globos metalizados", "GLOBOS_METALIZADOS", 12),
        ("DEM-005", "Globo metalizado numero", "Globos", "Globos metalizados", "GLOBOS_METALIZADOS", 10),
        ("DEM-006", "Globo metalizado figura", "Globos", "Globos metalizados", "GLOBOS_METALIZADOS", 12),
        ("DEM-007", "Banderin feliz cumpleanos", "Decoracion", "Banderines", "BANDERINES_DECORACION", 12),
        ("DEM-008", "Cortina de flecos", "Decoracion", "Cortinas decorativas", "BANDERINES_DECORACION", 12),
        ("DEM-009", "Guirnalda decorativa", "Decoracion", "Guirnaldas", "BANDERINES_DECORACION", 12),
        ("DEM-010", "Vaso plastico surtido", "Mesa y desechables", "Vasos", "MESA_DESECHABLE", 100),
        ("DEM-011", "Plato plastico surtido", "Mesa y desechables", "Platos", "MESA_DESECHABLE", 100),
        ("DEM-012", "Servilleta tematica", "Mesa y desechables", "Servilletas", "MESA_DESECHABLE", 50),
        ("DEM-013", "Vela tradicional", "Velas y tortas", "Velas", "VELAS_Y_TORTAS", 24),
        ("DEM-014", "Vela numerica", "Velas y tortas", "Velas numericas", "VELAS_Y_TORTAS", 12),
        ("DEM-015", "Topper para torta", "Velas y tortas", "Toppers", "VELAS_Y_TORTAS", 12),
        ("DEM-016", "Bolsa de regalo", "Empaque y regalo", "Bolsas", "EMPAQUE_REGALO", 50),
        ("DEM-017", "Caja decorativa", "Empaque y regalo", "Cajas", "EMPAQUE_REGALO", 12),
        ("DEM-018", "Cinta decorativa", "Empaque y regalo", "Cintas", "EMPAQUE_REGALO", 25),
        ("DEM-019", "Vincha de fiesta", "Cotillon", "Vinchas", "COTILLON_ACCESORIOS", 100),
        ("DEM-020", "Antifaz sencillo", "Cotillon", "Antifaces", "COTILLON_ACCESORIOS", 24),
        ("DEM-021", "Lanza papel", "Cotillon", "Confeti y lanza papel", "COTILLON_ACCESORIOS", 50),
        ("DEM-022", "Mascara de personaje", "Disfraces", "Mascaras", "DISFRACES_CARACTERIZACION", 12),
        ("DEM-023", "Peluca de color", "Disfraces", "Pelucas", "DISFRACES_CARACTERIZACION", 12),
        ("DEM-024", "Sombrero tematico", "Disfraces", "Sombreros", "DISFRACES_CARACTERIZACION", 12),
        ("DEM-025", "Chisquete pequeno", "Juegos", "Juegos de agua", "JUEGOS_AGUA", 24),
        ("DEM-026", "Pistola de agua", "Juegos", "Juegos de agua", "JUEGOS_AGUA", 12),
        ("DEM-027", "Globo de agua", "Juegos", "Juegos de agua", "JUEGOS_AGUA", 100),
        ("DEM-028", "Luz LED decorativa", "Iluminacion", "Luces LED", "ILUMINACION_EFECTOS", 12),
        ("DEM-029", "Vela LED", "Iluminacion", "Velas LED", "ILUMINACION_EFECTOS", 12),
        ("DEM-030", "Accesorio luminoso", "Iluminacion", "Accesorios luminosos", "ILUMINACION_EFECTOS", 24),
        ("DEM-031", "Telarana decorativa", "Temporada", "Halloween", "HALLOWEEN_EXCLUSIVO", 12),
        ("DEM-032", "Calabaza decorativa", "Temporada", "Halloween", "HALLOWEEN_EXCLUSIVO", 12),
        ("DEM-033", "Dientes de vampiro", "Temporada", "Halloween", "HALLOWEEN_EXCLUSIVO", 24),
        ("DEM-034", "Gorro navideno", "Temporada", "Navidad", "NAVIDAD_ANIO_NUEVO", 12),
        ("DEM-035", "Adorno navideno", "Temporada", "Navidad", "NAVIDAD_ANIO_NUEVO", 24),
        ("DEM-036", "Lentes de Ano Nuevo", "Temporada", "Ano Nuevo", "NAVIDAD_ANIO_NUEVO", 24),
        ("DEM-037", "Rosa artificial", "Regalos y arreglos", "Flores artificiales", "FLORES_Y_ARREGLOS", 12),
        ("DEM-038", "Ramo decorativo", "Regalos y arreglos", "Ramos decorativos", "FLORES_Y_ARREGLOS", 6),
        ("DEM-039", "Accesorio para arreglo", "Regalos y arreglos", "Accesorios para arreglos", "FLORES_Y_ARREGLOS", 24),
    )
    return tuple(ProductoDemo(*fila) for fila in datos)


def _clientes() -> tuple[ClienteDemo, ...]:
    factores = (1.8, 2.1, 1.6, 2.4, 1.9, 2.2, 1.7)
    fijos = tuple(
        ClienteDemo(f"CLI-FIJO-{indice:02d}", "fijo", factor)
        for indice, factor in enumerate(factores, start=1)
    )
    ocasionales = tuple(
        ClienteDemo(
            f"CLI-OCAS-{indice:03d}", "ocasional", 0.7 + (indice % 9) * 0.1
        )
        for indice in range(1, 81)
    )
    return fijos + ocasionales


def _feriados(anio: int) -> dict[date, str]:
    pascua = _pascua(anio)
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


def _eventos(anio: int, series: tuple[SeriePredictiva, ...]) -> list[EventoComercial]:
    por_evento: dict[str, tuple[str, ...]] = {}
    for serie in series:
        for evento in serie.eventos:
            por_evento[evento] = tuple(sorted(set(por_evento.get(evento, ()) + (serie.codigo,))))
    pascua = _pascua(anio)
    carnaval = pascua - timedelta(days=48)
    definiciones = (
        ("carnaval", "Carnaval", carnaval - timedelta(days=28), carnaval - timedelta(days=1)),
        ("san_valentin", "San Valentin", date(anio, 1, 25), date(anio, 2, 14)),
        ("dia_madre", "Dia de la Madre", date(anio, 5, 6), date(anio, 5, 27)),
        ("fiestas_patrias", "Fiestas Patrias", date(anio, 7, 16), date(anio, 8, 5)),
        ("halloween", "Halloween", date(anio, 10, 8), date(anio, 10, 31)),
        ("navidad", "Navidad", date(anio, 11, 24), date(anio, 12, 24)),
        ("anio_nuevo", "Ano Nuevo", date(anio, 12, 15), date(anio, 12, 31)),
    )
    return [
        EventoComercial(codigo, nombre, inicio, fin, por_evento.get(codigo, ()))
        for codigo, nombre, inicio, fin in definiciones
    ]


def _elegir_ponderado(rng: random.Random, opciones: list, pesos: list[float]):
    return rng.choices(opciones, weights=pesos, k=1)[0]


class FuenteDatasetDemandaSinteticaV2(IFuenteDatasetDemanda):
    """Fuente reproducible de demo_v2; se conserva para trazabilidad."""

    def generar(self, desde: date, hasta: date, semilla: int) -> DatasetDemanda:
        rng = random.Random(semilla)
        series = _series()
        productos = _productos()
        clientes = _clientes()
        eventos = tuple(
            evento
            for anio in range(desde.year, hasta.year + 1)
            for evento in _eventos(anio, series)
            if evento.fin >= desde and evento.inicio <= hasta
        )
        calendario = self._calendario(desde, hasta, eventos)
        pedidos, detalles = self._pedidos(rng, calendario, series, productos, clientes, eventos)
        return DatasetDemanda(
            calendario=calendario,
            series=series,
            productos=productos,
            clientes=clientes,
            eventos=eventos,
            pedidos=tuple(pedidos),
            detalles=tuple(detalles),
        )

    @staticmethod
    def _calendario(desde: date, hasta: date, eventos: tuple[EventoComercial, ...]) -> tuple[DiaOperativo, ...]:
        feriados: dict[date, str] = {}
        for anio in range(desde.year, hasta.year + 1):
            feriados.update(_feriados(anio))
        dias: list[DiaOperativo] = []
        cursor = desde
        while cursor <= hasta:
            eventos_dia = tuple(sorted(evento.codigo for evento in eventos if evento.inicio <= cursor <= evento.fin))
            if cursor.weekday() == calendar.SUNDAY:
                dias.append(DiaOperativo(cursor, False, "domingo", eventos_dia, "cerrado"))
            elif cursor in feriados:
                dias.append(DiaOperativo(cursor, False, feriados[cursor], eventos_dia, "cerrado"))
            else:
                principales = {"carnaval", "halloween", "navidad", "anio_nuevo"}
                if principales.intersection(eventos_dia):
                    nivel = "alto"
                elif cursor.month in (6, 7):
                    nivel = "bajo"
                elif eventos_dia:
                    nivel = "medio"
                else:
                    nivel = "normal"
                dias.append(DiaOperativo(cursor, True, "", eventos_dia, nivel))
            cursor += timedelta(days=1)
        return tuple(dias)

    def _pedidos(
        self,
        rng: random.Random,
        calendario: tuple[DiaOperativo, ...],
        series: tuple[SeriePredictiva, ...],
        productos: tuple[ProductoDemo, ...],
        clientes: tuple[ClienteDemo, ...],
        eventos: tuple[EventoComercial, ...],
    ) -> tuple[list[PedidoDemo], list[DetalleDemanda]]:
        clientes_fijos = [cliente for cliente in clientes if cliente.tipo == "fijo"]
        clientes_ocasionales = [cliente for cliente in clientes if cliente.tipo == "ocasional"]
        productos_por_serie: dict[str, list[ProductoDemo]] = {}
        for producto in productos:
            productos_por_serie.setdefault(producto.serie, []).append(producto)
        serie_por_codigo = {serie.codigo: serie for serie in series}
        pedidos: list[PedidoDemo] = []
        detalles: list[DetalleDemanda] = []
        correlativo = 1

        for dia in calendario:
            if not dia.es_laborable:
                continue
            cantidad_pedidos = self._cantidad_pedidos(rng, dia.nivel_temporada)
            for indice_dia in range(1, cantidad_pedidos + 1):
                cliente = rng.choice(clientes_fijos) if rng.random() < 0.30 else rng.choice(clientes_ocasionales)
                tipo_pedido, cantidad_lineas = self._tamano_pedido(rng, cliente.tipo)
                codigo_pedido = f"SIM-{dia.fecha:%Y%m%d}-{indice_dia:02d}-{correlativo:06d}"
                correlativo += 1
                pedido = PedidoDemo(codigo_pedido, dia.fecha, cliente.codigo, cliente.tipo, tipo_pedido)
                pedidos.append(pedido)

                seleccionados: set[str] = set()
                for _ in range(min(cantidad_lineas, len(productos))):
                    producto = self._seleccionar_producto(
                        rng, series, productos_por_serie, seleccionados, dia.eventos
                    )
                    if producto is None:
                        break
                    seleccionados.add(producto.codigo)
                    serie = serie_por_codigo[producto.serie]
                    solicitada = self._cantidad_solicitada(
                        rng, serie, producto, cliente.factor_volumen,
                        tipo_pedido, dia.eventos,
                    )
                    vendida, no_atendida = self._atencion(
                        rng, solicitada, producto.piezas_por_presentacion,
                        serie, dia.eventos,
                    )
                    detalles.append(
                        DetalleDemanda(
                            pedido=codigo_pedido,
                            fecha=dia.fecha,
                            producto=producto.codigo,
                            serie=serie.codigo,
                            cantidad_solicitada=solicitada,
                            cantidad_vendida=vendida,
                            cantidad_no_atendida=no_atendida,
                        )
                    )
        return pedidos, detalles

    @staticmethod
    def _cantidad_pedidos(rng: random.Random, nivel: str) -> int:
        distribuciones = {
            "bajo": ((0, 1, 2, 3, 4, 6, 9), (25, 18, 17, 16, 9, 13, 2)),
            "normal": ((0, 1, 2, 3, 4, 7, 12), (8, 7, 8, 10, 10, 52, 5)),
            "medio": ((0, 1, 2, 4, 8, 12), (5, 5, 8, 12, 58, 12)),
            "alto": ((0, 1, 2, 4, 8, 13), (2, 2, 3, 10, 58, 25)),
        }
        centros, pesos = distribuciones.get(nivel, distribuciones["normal"])
        centro = _elegir_ponderado(rng, list(centros), list(pesos))
        if centro == 0:
            return 0
        rangos = {
            1: (1, 1), 2: (2, 2), 3: (3, 3), 4: (3, 4), 6: (5, 8),
            7: (5, 10), 8: (5, 10), 9: (9, 12), 12: (11, 15), 13: (11, 15),
        }
        minimo, maximo = rangos[centro]
        return rng.randint(minimo, maximo)

    @staticmethod
    def _tamano_pedido(rng: random.Random, tipo_cliente: str) -> tuple[str, int]:
        if tipo_cliente == "fijo":
            tipos = ("pequeno", "normal", "grande", "extraordinario")
            pesos = (10, 45, 35, 10)
        else:
            tipos = ("pequeno", "normal", "grande", "extraordinario")
            pesos = (30, 52, 15, 3)
        tipo = _elegir_ponderado(rng, list(tipos), list(pesos))
        rangos = {
            "pequeno": (1, 3), "normal": (4, 8),
            "grande": (9, 15), "extraordinario": (16, 25),
        }
        return tipo, rng.randint(*rangos[tipo])

    @staticmethod
    def _seleccionar_producto(
        rng: random.Random,
        series: tuple[SeriePredictiva, ...],
        productos_por_serie: dict[str, list[ProductoDemo]],
        seleccionados: set[str],
        eventos_dia: tuple[str, ...],
    ) -> ProductoDemo | None:
        candidatas: list[SeriePredictiva] = []
        pesos: list[float] = []
        for serie in series:
            disponibles = [
                producto for producto in productos_por_serie[serie.codigo]
                if producto.codigo not in seleccionados
            ]
            if not disponibles:
                continue
            factor_evento = 3.5 if set(serie.eventos).intersection(eventos_dia) else 1.0
            es_exclusiva = serie.codigo in {
                "HALLOWEEN_EXCLUSIVO", "NAVIDAD_ANIO_NUEVO",
            }
            if es_exclusiva and not set(serie.eventos).intersection(eventos_dia):
                factor_evento = 0.02
            candidatas.append(serie)
            pesos.append(serie.probabilidad_seleccion * factor_evento)
        if not candidatas:
            return None
        serie = _elegir_ponderado(rng, candidatas, pesos)
        disponibles = [
            producto for producto in productos_por_serie[serie.codigo]
            if producto.codigo not in seleccionados
        ]
        return rng.choice(disponibles)

    @staticmethod
    def _cantidad_solicitada(
        rng: random.Random,
        serie: SeriePredictiva,
        producto: ProductoDemo,
        factor_cliente: float,
        tipo_pedido: str,
        eventos_dia: tuple[str, ...],
    ) -> int:
        factor_pedido = {"pequeno": 0.55, "normal": 1.0, "grande": 1.65, "extraordinario": 2.8}[tipo_pedido]
        factor_evento = 1.0
        if set(serie.eventos).intersection(eventos_dia):
            factor_evento = rng.uniform(1.35, 2.45)
        variacion = rng.lognormvariate(-0.10, 0.55)
        objetivo = serie.cantidad_tipica * factor_cliente * factor_pedido * factor_evento * variacion
        objetivo = max(serie.cantidad_minima, min(objetivo, serie.cantidad_maxima))
        presentaciones = max(1, math.ceil(objetivo / producto.piezas_por_presentacion))
        return presentaciones * producto.piezas_por_presentacion

    @staticmethod
    def _atencion(
        rng: random.Random,
        solicitada: int,
        factor_presentacion: int,
        serie: SeriePredictiva,
        eventos_dia: tuple[str, ...],
    ) -> tuple[int, int]:
        probabilidad = 0.03
        if serie.codigo in {"GLOBOS_LATEX", "GLOBOS_METALIZADOS", "BANDERINES_DECORACION"}:
            probabilidad += 0.03
        if set(serie.eventos).intersection(eventos_dia):
            probabilidad += 0.07
        if rng.random() >= probabilidad:
            return solicitada, 0
        proporcion = rng.uniform(0.50, 0.90)
        vendida = int((solicitada * proporcion) // factor_presentacion) * factor_presentacion
        vendida = max(0, min(vendida, solicitada))
        return vendida, solicitada - vendida


class FuenteDatasetDemandaSinteticaV3(FuenteDatasetDemandaSinteticaV2):
    """Perfil v3 con reglas comerciales más estables y documentadas."""

    CRECIMIENTO_ANUAL = 0.03

    @staticmethod
    def _intensidades_evento(
        fecha: date,
        eventos: tuple[EventoComercial, ...],
    ) -> dict[str, float]:
        """Devuelve un avance gradual de 0.25 a 1.0 dentro de cada ventana."""
        intensidades: dict[str, float] = {}
        for evento in eventos:
            if not evento.inicio <= fecha <= evento.fin:
                continue
            duracion = max(1, (evento.fin - evento.inicio).days)
            avance = (fecha - evento.inicio).days / duracion
            intensidades[evento.codigo] = max(0.25, min(1.0, 0.25 + 0.75 * avance))
        return intensidades

    @classmethod
    def _calendario(
        cls,
        desde: date,
        hasta: date,
        eventos: tuple[EventoComercial, ...],
    ) -> tuple[DiaOperativo, ...]:
        feriados: dict[date, str] = {}
        for anio in range(desde.year, hasta.year + 1):
            feriados.update(_feriados(anio))

        dias: list[DiaOperativo] = []
        cursor = desde
        principales = {"carnaval", "halloween", "navidad", "anio_nuevo"}
        while cursor <= hasta:
            intensidades = cls._intensidades_evento(cursor, eventos)
            eventos_dia = tuple(sorted(intensidades))
            if cursor.weekday() == calendar.SUNDAY:
                dias.append(DiaOperativo(cursor, False, "domingo", eventos_dia, "cerrado"))
            elif cursor in feriados:
                dias.append(DiaOperativo(cursor, False, feriados[cursor], eventos_dia, "cerrado"))
            else:
                intensidad_principal = max(
                    (valor for codigo, valor in intensidades.items() if codigo in principales),
                    default=0.0,
                )
                if intensidad_principal >= 0.70:
                    nivel = "alto"
                elif intensidades:
                    nivel = "medio"
                elif cursor.month == 6:
                    nivel = "bajo"
                else:
                    nivel = "normal"
                dias.append(DiaOperativo(cursor, True, "", eventos_dia, nivel))
            cursor += timedelta(days=1)
        return tuple(dias)

    def _pedidos(
        self,
        rng: random.Random,
        calendario: tuple[DiaOperativo, ...],
        series: tuple[SeriePredictiva, ...],
        productos: tuple[ProductoDemo, ...],
        clientes: tuple[ClienteDemo, ...],
        eventos: tuple[EventoComercial, ...],
    ) -> tuple[list[PedidoDemo], list[DetalleDemanda]]:
        clientes_fijos = [cliente for cliente in clientes if cliente.tipo == "fijo"]
        clientes_ocasionales = [cliente for cliente in clientes if cliente.tipo == "ocasional"]
        productos_por_serie: dict[str, list[ProductoDemo]] = {}
        for producto in productos:
            productos_por_serie.setdefault(producto.serie, []).append(producto)
        serie_por_codigo = {serie.codigo: serie for serie in series}
        pedidos: list[PedidoDemo] = []
        detalles: list[DetalleDemanda] = []
        correlativo = 1
        fecha_base = calendario[0].fecha

        for dia in calendario:
            if not dia.es_laborable:
                continue
            intensidades = self._intensidades_evento(dia.fecha, eventos)
            cantidad_pedidos = self._cantidad_pedidos(rng, dia.nivel_temporada)
            factor_tendencia = 1.0 + self.CRECIMIENTO_ANUAL * (
                (dia.fecha - fecha_base).days / 365.25
            )
            for indice_dia in range(1, cantidad_pedidos + 1):
                cliente = (
                    rng.choice(clientes_fijos)
                    if rng.random() < 0.30
                    else rng.choice(clientes_ocasionales)
                )
                tipo_pedido, cantidad_lineas = self._tamano_pedido(rng, cliente.tipo)
                codigo_pedido = f"SIM-{dia.fecha:%Y%m%d}-{indice_dia:02d}-{correlativo:06d}"
                correlativo += 1
                pedidos.append(
                    PedidoDemo(
                        codigo_pedido,
                        dia.fecha,
                        cliente.codigo,
                        cliente.tipo,
                        tipo_pedido,
                    )
                )

                seleccionados: set[str] = set()
                for _ in range(min(cantidad_lineas, len(productos))):
                    producto = self._seleccionar_producto_v3(
                        rng,
                        series,
                        productos_por_serie,
                        seleccionados,
                        intensidades,
                    )
                    if producto is None:
                        break
                    seleccionados.add(producto.codigo)
                    serie = serie_por_codigo[producto.serie]
                    solicitada = self._cantidad_solicitada_v3(
                        rng,
                        serie,
                        producto,
                        cliente.factor_volumen,
                        tipo_pedido,
                        intensidades,
                        factor_tendencia,
                    )
                    vendida, no_atendida = self._atencion(
                        rng,
                        solicitada,
                        producto.piezas_por_presentacion,
                        serie,
                        dia.eventos,
                    )
                    detalles.append(
                        DetalleDemanda(
                            pedido=codigo_pedido,
                            fecha=dia.fecha,
                            producto=producto.codigo,
                            serie=serie.codigo,
                            cantidad_solicitada=solicitada,
                            cantidad_vendida=vendida,
                            cantidad_no_atendida=no_atendida,
                        )
                    )
        return pedidos, detalles

    @staticmethod
    def _cantidad_pedidos(rng: random.Random, nivel: str) -> int:
        distribuciones = {
            "bajo": ((0, 1, 2, 3, 4), (10, 20, 40, 20, 10)),
            "normal": ((4, 6, 8, 10, 12), (5, 20, 50, 20, 5)),
            "medio": ((6, 8, 10, 12, 14), (5, 20, 45, 20, 10)),
            "alto": ((8, 10, 12, 14, 15), (5, 15, 35, 30, 15)),
        }
        cantidades, pesos = distribuciones.get(nivel, distribuciones["normal"])
        return int(_elegir_ponderado(rng, list(cantidades), list(pesos)))

    @staticmethod
    def _seleccionar_producto_v3(
        rng: random.Random,
        series: tuple[SeriePredictiva, ...],
        productos_por_serie: dict[str, list[ProductoDemo]],
        seleccionados: set[str],
        intensidades: dict[str, float],
    ) -> ProductoDemo | None:
        candidatas: list[SeriePredictiva] = []
        pesos: list[float] = []
        for serie in series:
            disponibles = [
                producto
                for producto in productos_por_serie[serie.codigo]
                if producto.codigo not in seleccionados
            ]
            if not disponibles:
                continue
            intensidad = max(
                (intensidades.get(evento, 0.0) for evento in serie.eventos),
                default=0.0,
            )
            exclusiva = serie.codigo in {"HALLOWEEN_EXCLUSIVO", "NAVIDAD_ANIO_NUEVO"}
            if exclusiva and intensidad == 0:
                factor_evento = 0.0
            else:
                factor_evento = 1.0 + 2.5 * intensidad
            candidatas.append(serie)
            pesos.append(serie.probabilidad_seleccion * factor_evento)

        if not candidatas:
            return None
        serie = _elegir_ponderado(rng, candidatas, pesos)
        disponibles = [
            producto
            for producto in productos_por_serie[serie.codigo]
            if producto.codigo not in seleccionados
        ]
        return rng.choice(disponibles)

    @staticmethod
    def _cantidad_solicitada_v3(
        rng: random.Random,
        serie: SeriePredictiva,
        producto: ProductoDemo,
        factor_cliente: float,
        tipo_pedido: str,
        intensidades: dict[str, float],
        factor_tendencia: float,
    ) -> int:
        factor_pedido = {
            "pequeno": 0.55,
            "normal": 1.0,
            "grande": 1.65,
            "extraordinario": 2.8,
        }[tipo_pedido]
        intensidad = max(
            (intensidades.get(evento, 0.0) for evento in serie.eventos),
            default=0.0,
        )
        factor_evento = (1.0 + 1.10 * intensidad) * rng.uniform(0.95, 1.05)
        variacion = rng.lognormvariate(-0.045, 0.30)
        objetivo = (
            serie.cantidad_tipica
            * factor_cliente
            * factor_pedido
            * factor_evento
            * factor_tendencia
            * variacion
        )
        objetivo = max(serie.cantidad_minima, min(objetivo, serie.cantidad_maxima))
        presentaciones = max(1, math.ceil(objetivo / producto.piezas_por_presentacion))
        return presentaciones * producto.piezas_por_presentacion


# Alias histórico para no romper importaciones existentes de demo_v2.
FuenteDatasetDemandaSintetica = FuenteDatasetDemandaSinteticaV2
