import csv
import json
import math
import tempfile
from datetime import date
from pathlib import Path
from unittest import skipUnless

from django.conf import settings
from django.test import SimpleTestCase

from apps.forecasting.application.dtos import (
    SolicitudPlanificacionPronosticoDTO,
    SolicitudPronosticoDTO,
)
from apps.forecasting.application.services import (
    GenerarPlanificacionPronosticoService,
    GenerarPronosticoService,
)
from apps.forecasting.domain.exceptions import (
    FamiliaPredictivaNoDisponible,
    PaqueteModelosInvalido,
)
from apps.forecasting.infrastructure.predictive_calendar import CalendarioPredictivoComercial
from apps.forecasting.infrastructure.prophet_repository import RepositorioModelosProphet


DIRECTORIO_PAQUETE = Path(settings.FORECASTING_MODELS_DIR)
PAQUETE_DISPONIBLE = DIRECTORIO_PAQUETE.joinpath("configuracion_modelos.json").exists()


@skipUnless(PAQUETE_DISPONIBLE, "El paquete local de modelos no esta disponible.")
class ArtefactosProphetTests(SimpleTestCase):
    def test_carga_solo_los_seis_modelos_aprobados(self):
        repositorio = RepositorioModelosProphet(settings.FORECASTING_MODELS_DIR)

        configuraciones = repositorio.listar_configuraciones()

        self.assertEqual(len(configuraciones), 6)
        self.assertIn("GLOBOS_LATEX", {item.familia for item in configuraciones})
        self.assertEqual(
            {item.estado for item in configuraciones},
            {"favorable", "cautela"},
        )
        globos = next(item for item in configuraciones if item.familia == "GLOBOS_LATEX")
        self.assertAlmostEqual(float(globos.wape), 26.7560, places=3)
        self.assertAlmostEqual(float(globos.sesgo), 9.4596, places=3)
        with self.assertRaises(FamiliaPredictivaNoDisponible):
            repositorio.obtener_configuracion("MESA_DESECHABLE")

    def test_expone_snapshot_reproducible_del_paquete(self):
        repositorio = RepositorioModelosProphet(settings.FORECASTING_MODELS_DIR)

        snapshot = repositorio.obtener_trazabilidad(("GLOBOS_LATEX",))

        self.assertEqual(len(snapshot["identificador_paquete"]), 64)
        self.assertEqual(snapshot["version_dataset"], "demanda_demo_v3")
        self.assertEqual(snapshot["origen_datos"], "sintetico_demo")
        self.assertEqual(snapshot["fecha_corte"], date(2026, 11, 23))
        self.assertIn("GLOBOS_LATEX", snapshot["parametros"])
        self.assertIn("GLOBOS_LATEX", snapshot["metricas"])
        self.assertEqual(
            len(snapshot["artefactos"]["modelos"]["GLOBOS_LATEX"]["sha256_modelo"]),
            64,
        )

    def test_modelo_real_genera_una_semana_futura(self):
        servicio = GenerarPronosticoService(
            RepositorioModelosProphet(settings.FORECASTING_MODELS_DIR),
            CalendarioPredictivoComercial(),
        )

        resultado = servicio.ejecutar(
            SolicitudPronosticoDTO("GLOBOS_LATEX", date(2026, 11, 30), 1)
        )

        self.assertEqual(resultado.familia, "GLOBOS_LATEX")
        self.assertEqual(resultado.pronosticos[0].semana, date(2026, 11, 30))
        self.assertGreater(resultado.pronosticos[0].demanda_estimada, 0)
        self.assertLessEqual(
            resultado.pronosticos[0].limite_inferior,
            resultado.pronosticos[0].demanda_estimada,
        )
        self.assertGreaterEqual(
            resultado.pronosticos[0].limite_superior,
            resultado.pronosticos[0].demanda_estimada,
        )

    def test_planificacion_real_ejecuta_modelos_original_y_log1p(self):
        repositorio = RepositorioModelosProphet(settings.FORECASTING_MODELS_DIR)
        generador = GenerarPronosticoService(
            repositorio,
            CalendarioPredictivoComercial(),
        )
        servicio = GenerarPlanificacionPronosticoService(
            generador,
            repositorio,
            proveedor_hoy=lambda: date(2026, 11, 13),
        )

        resultado = servicio.ejecutar(
            SolicitudPlanificacionPronosticoDTO(
                date(2027, 2, 10),
                4,
                ("COTILLON_ACCESORIOS", "GLOBOS_LATEX"),
            )
        )

        self.assertEqual(resultado.semanas_hasta_llegada, 11)
        self.assertEqual(
            [item.transformacion for item in resultado.resultados],
            ["original", "log1p"],
        )
        for item in resultado.resultados:
            self.assertGreater(item.demanda_hasta_llegada, 0)
            self.assertGreater(item.demanda_cobertura, 0)
            self.assertLessEqual(item.limite_inferior, item.demanda_cobertura)
            self.assertGreaterEqual(item.limite_superior, item.demanda_cobertura)

        repeticion = servicio.ejecutar(
            SolicitudPlanificacionPronosticoDTO(
                date(2027, 2, 10),
                4,
                ("COTILLON_ACCESORIOS", "GLOBOS_LATEX"),
            )
        )
        self.assertEqual(resultado, repeticion)

    def test_todos_los_modelos_generan_intervalos_validos_y_reproducibles(self):
        repositorio = RepositorioModelosProphet(settings.FORECASTING_MODELS_DIR)
        servicio = GenerarPronosticoService(
            repositorio,
            CalendarioPredictivoComercial(),
        )

        for configuracion in repositorio.listar_configuraciones():
            with self.subTest(familia=configuracion.familia):
                solicitud = SolicitudPronosticoDTO(
                    configuracion.familia,
                    date(2026, 11, 30),
                    8,
                )
                primero = servicio.ejecutar(solicitud)
                segundo = servicio.ejecutar(solicitud)

                self.assertEqual(primero, segundo)
                self.assertEqual(len(primero.pronosticos), 8)
                for semana in primero.pronosticos:
                    self.assertGreaterEqual(semana.limite_inferior, 0)
                    self.assertLessEqual(semana.limite_inferior, semana.demanda_estimada)
                    self.assertGreaterEqual(semana.limite_superior, semana.demanda_estimada)

    def test_metricas_exportadas_son_completas_y_finitas(self):
        ruta = DIRECTORIO_PAQUETE / "tablas" / "metricas_modelos.csv"
        with ruta.open(encoding="utf-8", newline="") as archivo:
            filas = list(csv.DictReader(archivo))

        configuraciones = RepositorioModelosProphet(
            settings.FORECASTING_MODELS_DIR
        ).listar_configuraciones()
        self.assertEqual(
            {fila["serie_predictiva"] for fila in filas},
            {item.familia for item in configuraciones},
        )
        for fila in filas:
            for campo in ("MAE", "RMSE", "WAPE", "sesgo", "cobertura_intervalo"):
                self.assertTrue(math.isfinite(float(fila[campo])), f"{fila['serie_predictiva']}:{campo}")

    def test_paquete_conserva_la_evaluacion_y_documenta_exclusiones(self):
        ruta_evaluacion = (
            DIRECTORIO_PAQUETE / "tablas" / "metricas_evaluacion_completa.csv"
        )
        ruta_exclusiones = DIRECTORIO_PAQUETE / "tablas" / "familias_sin_modelo.csv"

        with ruta_evaluacion.open(encoding="utf-8", newline="") as archivo:
            evaluadas = list(csv.DictReader(archivo))
        with ruta_exclusiones.open(encoding="utf-8", newline="") as archivo:
            excluidas = list(csv.DictReader(archivo))

        self.assertEqual(len(evaluadas), 11)
        self.assertEqual(len(excluidas), 7)
        self.assertEqual(
            {fila["estado_final"] for fila in evaluadas},
            {"favorable", "cautela", "no_concluyente"},
        )
        self.assertIn(
            "MESA_DESECHABLE",
            {fila["serie_predictiva"] for fila in excluidas},
        )

    def test_rechaza_un_modelo_con_estado_fuera_de_la_politica(self):
        configuraciones = json.loads(
            (DIRECTORIO_PAQUETE / "configuracion_modelos.json").read_text(
                encoding="utf-8"
            )
        )
        metadata = json.loads(
            (DIRECTORIO_PAQUETE / "metadata_entrenamiento.json").read_text(
                encoding="utf-8"
            )
        )
        configuraciones[0]["metricas_evaluacion"]["estado_final"] = "no_concluyente"

        with tempfile.TemporaryDirectory() as temporal:
            directorio = Path(temporal)
            (directorio / "configuracion_modelos.json").write_text(
                json.dumps(configuraciones),
                encoding="utf-8",
            )
            (directorio / "metadata_entrenamiento.json").write_text(
                json.dumps(metadata),
                encoding="utf-8",
            )

            with self.assertRaises(PaqueteModelosInvalido):
                RepositorioModelosProphet(directorio).listar_configuraciones()
