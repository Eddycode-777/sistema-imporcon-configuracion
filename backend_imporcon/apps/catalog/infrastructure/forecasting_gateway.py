from apps.catalog.application.interfaces import IConsultaFamiliasPredictivas
from apps.forecasting.infrastructure.family_repository import RepositorioFamiliasPredictivas


class AdaptadorFamiliasPredictivasCatalogo(IConsultaFamiliasPredictivas):
    def __init__(self, repositorio=None):
        self._repositorio = repositorio or RepositorioFamiliasPredictivas()

    def obtener(self, familia_id):
        return self._repositorio.obtener(familia_id)
