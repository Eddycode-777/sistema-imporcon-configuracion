from apps.forecasting.application.interfaces import IRepositorioFamiliasPredictivas
from apps.forecasting.domain.entities import FamiliaPredictiva
from apps.forecasting.infrastructure.models import ModeloFamiliaPredictiva


def _entidad(modelo):
    if modelo is None:
        return None
    return FamiliaPredictiva(
        id_familia_predictiva=modelo.pk,
        codigo=modelo.codigo,
        nombre=modelo.nombre,
        descripcion=modelo.descripcion,
        activa=modelo.activa,
    )


class RepositorioFamiliasPredictivas(IRepositorioFamiliasPredictivas):
    def listar(self, solo_activas=True):
        consulta = ModeloFamiliaPredictiva.objects.all()
        if solo_activas:
            consulta = consulta.filter(activa=True)
        return tuple(_entidad(item) for item in consulta.order_by("nombre"))

    def obtener(self, familia_id):
        return _entidad(ModeloFamiliaPredictiva.objects.filter(pk=familia_id).first())
