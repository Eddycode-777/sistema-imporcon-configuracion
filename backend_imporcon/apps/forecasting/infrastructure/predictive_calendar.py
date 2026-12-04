from datetime import date, timedelta

from apps.forecasting.application.interfaces import ICalendarioPredictivo
from apps.forecasting.domain.commercial_calendar import (
    feriados_operativos,
    inicio_semana,
    periodos_comerciales,
)
from apps.forecasting.domain.entities import EntradaModeloPredictivo
from apps.forecasting.domain.exceptions import PaqueteModelosInvalido


class CalendarioPredictivoComercial(ICalendarioPredictivo):
    REGRESORES_SOPORTADOS = {
        "dias_habiles",
        "temporada_baja",
        "carnaval",
        "san_valentin",
        "dia_madre",
        "fiestas_patrias",
        "halloween",
        "fin_de_anio",
    }

    def construir(
        self,
        fecha_desde: date,
        semanas: int,
        regresores: tuple[str, ...],
    ) -> tuple[EntradaModeloPredictivo, ...]:
        desconocidos = set(regresores) - self.REGRESORES_SOPORTADOS
        if desconocidos:
            raise PaqueteModelosInvalido(
                "El modelo solicita regresores que el sistema no reconoce."
            )

        return tuple(
            self._entrada(fecha_desde + timedelta(weeks=indice), regresores)
            for indice in range(semanas)
        )

    def _entrada(
        self,
        semana: date,
        regresores: tuple[str, ...],
    ) -> EntradaModeloPredictivo:
        eventos = self._eventos_semana(semana)
        valores = {
            "dias_habiles": self._dias_habiles(semana),
            "temporada_baja": int(semana.month in (6, 7)),
            "carnaval": eventos["carnaval"],
            "san_valentin": eventos["san_valentin"],
            "dia_madre": eventos["dia_madre"],
            "fiestas_patrias": eventos["fiestas_patrias"],
            "halloween": eventos["halloween"],
            "fin_de_anio": max(eventos["navidad"], eventos["anio_nuevo"]),
        }
        return EntradaModeloPredictivo(
            semana=semana,
            regresores=tuple((nombre, valores[nombre]) for nombre in regresores),
        )

    @staticmethod
    def _dias_habiles(semana: date) -> int:
        feriados = {}
        for anio in {semana.year, (semana + timedelta(days=6)).year}:
            feriados.update(feriados_operativos(anio))
        return sum(
            1
            for desplazamiento in range(7)
            if (dia := semana + timedelta(days=desplazamiento)).weekday() != 6
            and dia not in feriados
        )

    @staticmethod
    def _eventos_semana(semana: date) -> dict[str, int]:
        eventos = {
            "carnaval": 0,
            "san_valentin": 0,
            "dia_madre": 0,
            "fiestas_patrias": 0,
            "halloween": 0,
            "navidad": 0,
            "anio_nuevo": 0,
        }
        for anio in {semana.year, (semana + timedelta(days=6)).year}:
            for codigo, (inicio, fin) in periodos_comerciales(anio).items():
                if inicio_semana(inicio) <= semana <= inicio_semana(fin):
                    eventos[codigo] = 1
        return eventos
