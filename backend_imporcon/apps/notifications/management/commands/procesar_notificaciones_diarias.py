from django.core.management.base import BaseCommand

from apps.notifications.application.services import NotificacionesService
from apps.notifications.domain.constants import DIAS_RETENCION_HISTORICA
from apps.notifications.infrastructure.repositories import RepositorioNotificaciones, RelojNotificaciones


class Command(BaseCommand):
    help = "Genera alertas de vencimientos y llegadas, y limpia el historial antiguo ya resuelto."

    def add_arguments(self, parser):
        parser.add_argument("--dias-llegada", type=int, default=7)
        parser.add_argument("--retencion-dias", type=int, default=DIAS_RETENCION_HISTORICA)

    def handle(self, *args, **options):
        if options["dias_llegada"] < 0 or options["retencion_dias"] < 30:
            self.stderr.write(self.style.ERROR("Los días de llegada deben ser positivos y la retención al menos 30 días."))
            return
        servicio = NotificacionesService(RepositorioNotificaciones(), RelojNotificaciones())
        resultado = servicio.ejecutar_revision_diaria(options["dias_llegada"])
        borradas = servicio.limpiar_historicas(options["retencion_dias"])
        self.stdout.write(self.style.SUCCESS(
            f"Notificaciones procesadas: {resultado['cuotas_vencidas']} cuota(s), "
            f"{resultado['llegadas_proximas']} llegada(s), {borradas} histórica(s) eliminada(s)."
        ))
