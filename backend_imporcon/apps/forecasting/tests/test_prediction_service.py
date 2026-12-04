from datetime import date
from decimal import Decimal

from django.test import SimpleTestCase

from apps.forecasting.application.dtos import SolicitudPronosticoDTO
from apps.forecasting.application.services import GenerarPronosticoService
from apps.forecasting.domain.entities import (
    ConfiguracionModeloPredictivo,
    EntradaModeloPredictivo,
    PrediccionModeloPredictivo,
)
from apps.forecasting.domain.exceptions import PeriodoPronosticoInvalido
from apps.forecasting.infrastructure.predictive_calendar import CalendarioPredictivoComercial


class RepositorioModelosFalso:
    configuracion = ConfiguracionModeloPredictivo(
        familia="GLOBOS_LATEX",
        transformacion="original",
        regresores=("dias_habiles", "temporada_baja"),
        fecha_corte=date(2026, 11, 23),
        estado="cautela",
        origen_datos="sintetico_demo",
        archivo_modelo="GLOBOS_LATEX.json",
        sha256_modelo="a" * 64,
    )

    def obtener_configuracion(self, familia):
        return self.configuracion

    def predecir(self, configuracion, entradas):
        return tuple(
            PrediccionModeloPredictivo(
                semana=entrada.semana,
                estimacion=Decimal("100.6"),
                limite_inferior=Decimal("-5.2"),
                limite_superior=Decimal("140.4"),
            )
            for entrada in entradas
        )


class CalendarioFalso:
    def construir(self, fecha_desde, semanas, regresores):
        return tuple(
            EntradaModeloPredictivo(fecha_desde, (("dias_habiles", 6),))
            for _ in range(semanas)
        )


class GenerarPronosticoServiceTests(SimpleTestCase):
    def setUp(self):
        self.servicio = GenerarPronosticoService(
            RepositorioModelosFalso(), CalendarioFalso()
        )

    def test_genera_cantidades_enteras_no_negativas_y_advierte_origen_sintetico(self):
        resultado = self.servicio.ejecutar(
            SolicitudPronosticoDTO("globos_latex", date(2026, 11, 30), 2)
        )

        self.assertEqual(resultado.familia, "GLOBOS_LATEX")
        self.assertEqual(resultado.total_demanda_estimada, 202)
        self.assertEqual(resultado.pronosticos[0].demanda_estimada, 101)
        self.assertEqual(resultado.pronosticos[0].limite_inferior, 0)
        self.assertEqual(resultado.pronosticos[0].limite_superior, 140)
        self.assertEqual(len(resultado.advertencias), 2)

    def test_rechaza_fecha_que_no_es_lunes(self):
        with self.assertRaises(PeriodoPronosticoInvalido):
            self.servicio.ejecutar(
                SolicitudPronosticoDTO("GLOBOS_LATEX", date(2026, 12, 1), 2)
            )

    def test_rechaza_fecha_anterior_al_corte_del_modelo(self):
        with self.assertRaises(PeriodoPronosticoInvalido):
            self.servicio.ejecutar(
                SolicitudPronosticoDTO("GLOBOS_LATEX", date(2026, 11, 23), 2)
            )


class CalendarioPredictivoTests(SimpleTestCase):
    def test_reproduce_temporada_baja_y_semana_con_feriado_demo(self):
        entrada = CalendarioPredictivoComercial().construir(
            date(2026, 6, 1),
            1,
            ("dias_habiles", "temporada_baja"),
        )[0]

        self.assertEqual(dict(entrada.regresores), {"dias_habiles": 4, "temporada_baja": 1})

    def test_combina_navidad_y_anio_nuevo_en_fin_de_anio(self):
        entradas = CalendarioPredictivoComercial().construir(
            date(2026, 11, 23), 6, ("fin_de_anio",)
        )

        self.assertEqual([dict(item.regresores)["fin_de_anio"] for item in entradas], [1, 1, 1, 1, 1, 1])
