from datetime import date
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.forecasting.application.services import ErrorDatasetDemanda, PrepararDatasetColabService
from apps.forecasting.infrastructure.csv_exporter import ExportadorDatasetCSV
from apps.forecasting.infrastructure.demo_source import (
    FuenteDatasetDemandaSinteticaV2,
    FuenteDatasetDemandaSinteticaV3,
)


class Command(BaseCommand):
    help = "Genera un dataset sintetico, aislado y reproducible para entrenar Prophet en Colab."

    def add_arguments(self, parser):
        parser.add_argument("--desde", default="2022-11-07", help="Lunes inicial en formato AAAA-MM-DD.")
        parser.add_argument("--hasta", default="2026-11-29", help="Domingo final en formato AAAA-MM-DD.")
        parser.add_argument("--semilla", type=int, default=20261205)
        parser.add_argument("--version-dataset", default="demo_v3")
        parser.add_argument(
            "--perfil-generacion",
            choices=("v2", "v3"),
            default="v3",
            help="Reglas sintéticas reproducibles que se aplicarán.",
        )
        parser.add_argument(
            "--salida",
            default=str(Path(settings.BASE_DIR).parent / "outputs" / "demanda_demo_v3"),
            help="Directorio aislado donde se escribiran los CSV.",
        )

    def handle(self, *args, **options):
        try:
            desde = date.fromisoformat(options["desde"])
            hasta = date.fromisoformat(options["hasta"])
        except ValueError as exc:
            raise CommandError("Las fechas deben usar el formato AAAA-MM-DD.") from exc

        directorio = Path(options["salida"]).resolve()
        fuentes = {
            "v2": FuenteDatasetDemandaSinteticaV2,
            "v3": FuenteDatasetDemandaSinteticaV3,
        }
        servicio = PrepararDatasetColabService(
            fuente=fuentes[options["perfil_generacion"]](),
            exportador=ExportadorDatasetCSV(),
        )
        try:
            archivos = servicio.ejecutar(
                desde=desde,
                hasta=hasta,
                semilla=options["semilla"],
                directorio=directorio,
                version=options["version_dataset"],
            )
        except (ErrorDatasetDemanda, ValueError) as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write(self.style.SUCCESS(f"Dataset generado en: {directorio}"))
        for archivo in archivos:
            self.stdout.write(f"- {archivo.relative_to(directorio)}")
