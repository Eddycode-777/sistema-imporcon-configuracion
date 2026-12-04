"""Unidad de trabajo de Django para los casos de uso de seguridad."""

from django.db import transaction

from apps.security.application.interfaces import IUnidadTrabajo


class UnidadTrabajoDjango(IUnidadTrabajo):
    """Implementa una transaccion atomica por bloque de caso de uso."""

    def __enter__(self):
        self._atomic = transaction.atomic()
        return self._atomic.__enter__()

    def __exit__(self, exc_type, exc_value, traceback):
        return self._atomic.__exit__(exc_type, exc_value, traceback)
