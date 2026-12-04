from django.core.management.base import BaseCommand

from apps.notifications.application.services import NotificacionesService
from apps.notifications.infrastructure.repositories import RepositorioNotificaciones, RelojNotificaciones


class Command(BaseCommand):
    help = "Sincroniza una vez las alertas operativas ya existentes de inventario y pedidos preparados."

    def handle(self, *args, **options):
        servicio = NotificacionesService(RepositorioNotificaciones(), RelojNotificaciones())
        resultado = servicio.inicializar_alertas_operativas()
        self.stdout.write(self.style.SUCCESS(
            f"Estado inicial revisado: {resultado['productos_revisados']} producto(s) y "
            f"{resultado['pedidos_preparados']} pedido(s) preparado(s)."
        ))
