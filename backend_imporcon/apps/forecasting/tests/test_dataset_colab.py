import csv
import json
import random
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from django.test import SimpleTestCase
from django.core.management import call_command

from apps.forecasting.application.services import PrepararDatasetColabService
from apps.forecasting.infrastructure.csv_exporter import ExportadorDatasetCSV
from apps.forecasting.domain.entities import EventoComercial
from apps.forecasting.infrastructure.demo_source import (
    FuenteDatasetDemandaSintetica,
    FuenteDatasetDemandaSinteticaV3,
)


class FuenteSinteticaTests(SimpleTestCase):
    def setUp(self):
        self.fuente = FuenteDatasetDemandaSintetica()
        self.desde = date(2026, 10, 5)
        self.hasta = date(2026, 11, 1)

    def test_es_reproducible_con_la_misma_semilla(self):
        primero = self.fuente.generar(self.desde, self.hasta, 12345)
        segundo = self.fuente.generar(self.desde, self.hasta, 12345)

        self.assertEqual(primero.pedidos, segundo.pedidos)
        self.assertEqual(primero.detalles, segundo.detalles)

    def test_no_genera_pedidos_en_domingos_ni_feriados(self):
        dataset = self.fuente.generar(self.desde, self.hasta, 54321)
        fechas_cerradas = {dia.fecha for dia in dataset.calendario if not dia.es_laborable}

        self.assertTrue(fechas_cerradas)
        self.assertFalse(any(pedido.fecha in fechas_cerradas for pedido in dataset.pedidos))

    def test_cantidades_conservan_la_demanda(self):
        dataset = self.fuente.generar(self.desde, self.hasta, 98765)

        for detalle in dataset.detalles:
            self.assertEqual(
                detalle.cantidad_solicitada,
                detalle.cantidad_vendida + detalle.cantidad_no_atendida,
            )

    def test_taxonomia_predictiva_incluye_flores_y_todas_las_series_tienen_productos(self):
        dataset = self.fuente.generar(self.desde, self.hasta, 13579)
        series = {serie.codigo: serie for serie in dataset.series}
        productos_por_serie = {
            codigo: [producto for producto in dataset.productos if producto.serie == codigo]
            for codigo in series
        }

        self.assertEqual(len(series), 13)
        self.assertTrue(all(productos_por_serie.values()))
        self.assertIn("FLORES_Y_ARREGLOS", series)
        self.assertEqual(
            series["FLORES_Y_ARREGLOS"].eventos,
            ("san_valentin", "dia_madre"),
        )
        self.assertEqual(
            {producto.subcategoria for producto in productos_por_serie["FLORES_Y_ARREGLOS"]},
            {"Flores artificiales", "Ramos decorativos", "Accesorios para arreglos"},
        )


class FuenteSinteticaV3Tests(SimpleTestCase):
    def setUp(self):
        self.fuente = FuenteDatasetDemandaSinteticaV3()

    def test_v3_es_reproducible_con_la_misma_semilla(self):
        desde = date(2026, 1, 5)
        hasta = date(2026, 3, 1)
        primero = self.fuente.generar(desde, hasta, 20261205)
        segundo = self.fuente.generar(desde, hasta, 20261205)

        self.assertEqual(primero.pedidos, segundo.pedidos)
        self.assertEqual(primero.detalles, segundo.detalles)

    def test_promedia_ocho_pedidos_en_dias_normales_y_conserva_jerarquia(self):
        rng = random.Random(20261205)
        muestras = {
            nivel: [self.fuente._cantidad_pedidos(rng, nivel) for _ in range(10_000)]
            for nivel in ("bajo", "normal", "medio", "alto")
        }
        promedios = {
            nivel: sum(valores) / len(valores)
            for nivel, valores in muestras.items()
        }

        self.assertGreaterEqual(promedios["normal"], 7.8)
        self.assertLessEqual(promedios["normal"], 8.2)
        self.assertLess(promedios["bajo"], promedios["normal"])
        self.assertLess(promedios["normal"], promedios["medio"])
        self.assertLess(promedios["medio"], promedios["alto"])
        self.assertLessEqual(max(muestras["alto"]), 15)

    def test_temporada_baja_se_limita_a_junio(self):
        dataset = self.fuente.generar(
            date(2026, 6, 1),
            date(2026, 7, 12),
            24680,
        )
        junio = [
            dia for dia in dataset.calendario
            if dia.es_laborable and dia.fecha.month == 6
        ]
        julio = [
            dia for dia in dataset.calendario
            if dia.es_laborable and dia.fecha.month == 7
        ]

        self.assertTrue(junio)
        self.assertTrue(julio)
        self.assertTrue(all(dia.nivel_temporada == "bajo" for dia in junio))
        self.assertTrue(all(dia.nivel_temporada == "normal" for dia in julio))

    def test_intensidad_comercial_crece_hasta_el_evento(self):
        evento = EventoComercial(
            "carnaval",
            "Carnaval",
            date(2026, 1, 1),
            date(2026, 1, 29),
            ("GLOBOS_LATEX",),
        )
        inicio = self.fuente._intensidades_evento(date(2026, 1, 1), (evento,))
        mitad = self.fuente._intensidades_evento(date(2026, 1, 15), (evento,))
        final = self.fuente._intensidades_evento(date(2026, 1, 29), (evento,))

        self.assertEqual(inicio["carnaval"], 0.25)
        self.assertLess(inicio["carnaval"], mitad["carnaval"])
        self.assertLess(mitad["carnaval"], final["carnaval"])
        self.assertEqual(final["carnaval"], 1.0)

    def test_periodo_v3_distribuye_106_53_53_semanas(self):
        desde = date(2022, 11, 7)
        total = 212
        splits = [
            PrepararDatasetColabService._split(
                date.fromordinal(desde.toordinal() + indice * 7),
                desde,
                total,
            )
            for indice in range(total)
        ]

        self.assertEqual(splits.count("train"), 106)
        self.assertEqual(splits.count("validation"), 53)
        self.assertEqual(splits.count("test"), 53)


class PrepararDatasetColabTests(SimpleTestCase):
    def test_exporta_archivos_semanales_listos_para_colab(self):
        servicio = PrepararDatasetColabService(
            FuenteDatasetDemandaSintetica(), ExportadorDatasetCSV()
        )
        desde = date(2026, 9, 7)
        hasta = date(2026, 11, 1)

        with TemporaryDirectory() as temporal:
            raiz = Path(temporal)
            archivos = servicio.ejecutar(desde, hasta, 111, raiz, "prueba")

            demanda = raiz / "colab" / "demanda_semanal.csv"
            series = raiz / "colab" / "series_predictivas.csv"
            eventos = raiz / "colab" / "eventos.csv"
            manifiesto = raiz / "manifiesto.json"
            self.assertTrue({demanda, series, eventos, manifiesto}.issubset(set(archivos)))

            with demanda.open(encoding="utf-8-sig", newline="") as archivo:
                filas = list(csv.DictReader(archivo))
            self.assertEqual(len(filas), 8 * 13)
            self.assertEqual(
                set(filas[0]),
                {
                    "ds",
                    "serie_predictiva",
                    "y",
                    "cantidad_vendida",
                    "cantidad_no_atendida",
                    "dias_habiles",
                    "split",
                    "origen",
                    "anio_nuevo",
                    "carnaval",
                    "dia_madre",
                    "fiestas_patrias",
                    "halloween",
                    "navidad",
                    "san_valentin",
                },
            )
            self.assertTrue(all(fila["origen"] == "sintetico_demo" for fila in filas))
            self.assertEqual(sum(fila["split"] == "train" for fila in filas), 52)
            self.assertEqual(sum(fila["split"] == "validation" for fila in filas), 26)
            self.assertEqual(sum(fila["split"] == "test" for fila in filas), 26)

            datos_manifiesto = json.loads(manifiesto.read_text(encoding="utf-8"))
            self.assertEqual(datos_manifiesto["semilla"], 111)
            self.assertEqual(datos_manifiesto["cantidad_series"], 13)
            self.assertEqual(datos_manifiesto["cantidad_filas_semanales"], 104)
            self.assertIn("colab/demanda_semanal.csv", datos_manifiesto["archivos"])

    def test_comando_genera_el_paquete_sin_colisionar_con_version_de_django(self):
        with TemporaryDirectory() as temporal:
            call_command(
                "generar_dataset_demanda_demo",
                desde="2026-10-05",
                hasta="2026-11-01",
                semilla=222,
                version_dataset="prueba_comando",
                salida=temporal,
                verbosity=0,
            )
            manifiesto = json.loads(
                (Path(temporal) / "manifiesto.json").read_text(encoding="utf-8")
            )
            self.assertEqual(manifiesto["version"], "prueba_comando")
