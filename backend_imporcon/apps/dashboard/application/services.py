import calendar
from datetime import timedelta


class DashboardService:
    PERIODOS = {"hoy", "7d", "mes", "6m"}

    def __init__(self, repositorio, reloj):
        self.repo = repositorio
        self.reloj = reloj

    def resumen_administrador(self, periodo="mes"):
        periodo = periodo if periodo in self.PERIODOS else "mes"
        hoy = self.reloj.hoy()
        ahora = self.reloj.ahora()
        desde, anterior_desde, anterior_hasta, serie_desde, granularidad = self._rangos(periodo, hoy)
        return self.repo.resumen_administrador({
            "periodo": periodo,
            "hoy": hoy,
            "ahora": ahora,
            "desde": desde,
            "hasta": hoy,
            "anterior_desde": anterior_desde,
            "anterior_hasta": anterior_hasta,
            "serie_desde": serie_desde,
            "granularidad": granularidad,
        })

    def _rangos(self, periodo, hoy):
        if periodo == "hoy":
            return hoy, hoy - timedelta(days=1), hoy - timedelta(days=1), hoy - timedelta(days=6), "dia"
        if periodo == "7d":
            desde = hoy - timedelta(days=6)
            return desde, desde - timedelta(days=7), desde - timedelta(days=1), desde, "dia"
        if periodo == "6m":
            inicio = self._mover_mes(hoy.replace(day=1), -5)
            anterior_fin = inicio - timedelta(days=1)
            anterior_inicio = self._mover_mes(inicio, -6)
            return inicio, anterior_inicio, anterior_fin, inicio, "mes"
        desde = hoy.replace(day=1)
        anterior_fin = desde - timedelta(days=1)
        dia_equivalente = min(hoy.day, calendar.monthrange(anterior_fin.year, anterior_fin.month)[1])
        anterior_desde = anterior_fin.replace(day=1)
        anterior_hasta = anterior_fin.replace(day=dia_equivalente)
        return desde, anterior_desde, anterior_hasta, desde, "semana"

    @staticmethod
    def _mover_mes(fecha, meses):
        indice = fecha.year * 12 + fecha.month - 1 + meses
        return fecha.replace(year=indice // 12, month=indice % 12 + 1, day=1)
