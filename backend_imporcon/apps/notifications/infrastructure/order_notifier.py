from django.db import transaction

from apps.notifications.application.services import NotificacionesService
from apps.notifications.infrastructure.repositories import (
    RepositorioNotificaciones,
    RelojNotificaciones,
)
from apps.sales.application.interfaces import INotificadorPedidos


class NotificadorPedidoPreparado(INotificadorPedidos):
    """Publica la alerta solo después de confirmar la transacción del pedido."""

    def __init__(self, servicio=None):
        self._servicio = servicio or NotificacionesService(
            RepositorioNotificaciones(), RelojNotificaciones()
        )

    def pedido_preparado(self, pedido_id):
        transaction.on_commit(
            lambda: self._servicio.sincronizar_pedido_preparado(pedido_id)
        )
