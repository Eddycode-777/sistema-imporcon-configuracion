from datetime import date, timedelta

from django.test import SimpleTestCase

from apps.forecasting.application.dtos import SolicitudPlanificacionPronosticoDTO
from apps.forecasting.application.services import GenerarPlanificacionPronosticoService
from apps.forecasting.domain.entities import (
    ConfiguracionModeloPredictivo,
    PronosticoSemanal,
    ResultadoPronostico,
)
from apps.forecasting.domain.exceptions import PeriodoPronosticoInvalido


class ModelosPlanificacionFalsos:
    def obtener_configuracion(self, familia):
        return ConfiguracionModeloPredictivo(
            familia=familia,
            transformacion="original",
            regresores=("dias_habiles",),
            fecha_corte=date(2026, 11, 23),
            estado="favorable",
            origen_datos="sintetico_demo",
            archivo_modelo=f"{familia}.json",
            sha256_modelo="a" * 64,
        )


class GeneradorPlanificacionFalso:
    def ejecutar(self, solicitud):
        pronosticos = tuple(
            PronosticoSemanal(
                semana=solicitud.fecha_desde + timedelta(weeks=indice),
                demanda_estimada=100,
                limite_inferior=80,
                limite_superior=130,
            )
            for indice in range(solicitud.semanas)
        )
        return ResultadoPronostico(
            familia=solicitud.familia,
            transformacion="original",
            estado_modelo="favorable",
            origen_datos="sintetico_demo",
            fecha_corte_modelo=date(2026, 11, 23),
            total_demanda_estimada=sum(item.demanda_estimada for item in pronosticos),
            advertencias=("Datos sintéticos.",),
            pronosticos=pronosticos,
        )


class GenerarPlanificacionPronosticoServiceTests(SimpleTestCase):
    def setUp(self):
        self.servicio = GenerarPlanificacionPronosticoService(
            GeneradorPlanificacionFalso(),
            ModelosPlanificacionFalsos(),
            proveedor_hoy=lambda: date(2026, 11, 13),
        )

    def test_separa_demanda_hasta_llegada_y_cobertura(self):
        resultado = self.servicio.ejecutar(
            SolicitudPlanificacionPronosticoDTO(
                fecha_estimada_llegada=date(2027, 2, 10),
                semanas_cobertura=4,
                familias=("globos_latex", "MESA_DESECHABLE"),
            )
        )

        self.assertEqual(resultado.fecha_inicio_pronostico, date(2026, 11, 30))
        self.assertEqual(resultado.fecha_inicio_cobertura, date(2027, 2, 15))
        self.assertEqual(resultado.semanas_hasta_llegada, 11)
        self.assertEqual(len(resultado.resultados), 2)
        familia = resultado.resultados[0]
        self.assertEqual(familia.demanda_hasta_llegada, 1100)
        self.assertEqual(familia.demanda_cobertura, 400)
        self.assertEqual(familia.limite_inferior, 320)
        self.assertEqual(familia.limite_superior, 520)
        self.assertEqual(len(familia.pronosticos_cobertura), 4)

    def test_rechaza_familias_repetidas(self):
        with self.assertRaises(PeriodoPronosticoInvalido):
            self.servicio.ejecutar(
                SolicitudPlanificacionPronosticoDTO(
                    date(2027, 2, 10), 4, ("GLOBOS_LATEX", "globos_latex")
                )
            )

    def test_rechaza_horizonte_superior_a_52_semanas(self):
        with self.assertRaises(PeriodoPronosticoInvalido):
            self.servicio.ejecutar(
                SolicitudPlanificacionPronosticoDTO(
                    date(2027, 11, 30), 4, ("GLOBOS_LATEX",)
                )
            )
