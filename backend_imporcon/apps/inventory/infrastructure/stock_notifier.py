from django.db import transaction

from apps.notifications.application.services import NotificacionesService
from apps.notifications.infrastructure.repositories import RepositorioNotificaciones, RelojNotificaciones


class NotificadorStockInventario:
    """Adaptador de infraestructura para avisar cambios una vez confirmados."""

    def __init__(self):
        self._servicio = NotificacionesService(
            RepositorioNotificaciones(), RelojNotificaciones()
        )

    def notificar(self, producto_id):
        transaction.on_commit(
            lambda: self._servicio.sincronizar_stock(producto_id)
        )
