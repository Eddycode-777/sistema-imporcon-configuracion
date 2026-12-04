"""Carga agentes y proveedores de prueba para el módulo de Abastecimiento."""

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.supply.models import ModeloAgenteCompra, ModeloProveedor


PROVEEDORES_PRUEBA = (
    {
        "codigo_tienda": "ZHENG YANG",
        "nombre": "Zheng Yang",
        "telefono": "18867198732",
        "linea_producto": "Alas",
    },
    {
        "codigo_tienda": "A3-6367",
        "nombre": "Proveedor A3-6367",
        "telefono": "13738990169",
        "linea_producto": "Lanza papel y decoración",
    },
    {
        "codigo_tienda": "D3-7966",
        "nombre": "Proveedor D3-7966",
        "telefono": "13665879820",
        "linea_producto": "Abridores",
    },
    {
        "codigo_tienda": "C1-1599",
        "nombre": "Proveedor C1-1599",
        # El archivo de ejemplo contiene ambos números para el mismo Shop N°.
        "telefono": "18006516222 / 85296261",
        "linea_producto": "Tableros, globos y decoración de fiesta",
    },
)


class Command(BaseCommand):
    help = (
        "Crea un agente y los proveedores de prueba obtenidos del Excel de ejemplo. "
        "No crea pedidos, productos ni importaciones Excel."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--agente-nombre",
            default="Agente G (pruebas)",
            help="Nombre del agente de compra que se creará o reutilizará.",
        )
        parser.add_argument(
            "--actualizar",
            action="store_true",
            help="Actualiza los campos de registros existentes con los datos del script.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Muestra qué ocurriría sin escribir en la base de datos.",
        )
        parser.add_argument(
            "--solo-proveedores",
            action="store_true",
            help="Crea únicamente proveedores y los deja sin agente relacionado.",
        )

    def handle(self, *args, **options):
        nombre_agente = options["agente_nombre"].strip()
        actualizar = options["actualizar"]
        solo_proveedores = options["solo_proveedores"]

        if not solo_proveedores and not nombre_agente:
            self.stderr.write(self.style.ERROR("El nombre del agente no puede estar vacío."))
            return

        if options["dry_run"]:
            self._mostrar_vista_previa(nombre_agente, actualizar, solo_proveedores)
            return

        with transaction.atomic():
            creados, existentes, actualizados = self._cargar(
                nombre_agente, actualizar, solo_proveedores
            )

        self.stdout.write(
            self.style.SUCCESS(
                "Carga terminada: "
                f"{creados} registro(s) creado(s), "
                f"{actualizados} actualizado(s) y "
                f"{existentes} conservado(s) sin cambios."
            )
        )

    def _mostrar_vista_previa(self, nombre_agente, actualizar, solo_proveedores):
        if not solo_proveedores:
            agente_existe = ModeloAgenteCompra.objects.filter(nombre=nombre_agente).exists()
            accion_agente = "actualizaría" if agente_existe and actualizar else "conservaría" if agente_existe else "crearía"
            self.stdout.write(f"[Vista previa] Se {accion_agente} el agente: {nombre_agente}")

        for datos in PROVEEDORES_PRUEBA:
            existe = ModeloProveedor.objects.filter(codigo_tienda=datos["codigo_tienda"]).exists()
            accion = "actualizaría" if existe and actualizar else "conservaría" if existe else "crearía"
            self.stdout.write(f"[Vista previa] Se {accion} el proveedor: {datos['codigo_tienda']}")

        self.stdout.write(self.style.WARNING("Vista previa finalizada: no se escribió ningún dato."))

    def _cargar(self, nombre_agente, actualizar, solo_proveedores=False):
        creados = 0
        existentes = 0
        actualizados = 0
        fecha_actual = timezone.localdate()

        agente = None
        if not solo_proveedores:
            agente = ModeloAgenteCompra.objects.filter(nombre=nombre_agente).first()
            if agente is None:
                agente = ModeloAgenteCompra.objects.create(
                    nombre=nombre_agente,
                    empresa="Customer G · datos de prueba",
                    email="eddymamanimamani9@gmail.com",
                    fecha_registro=fecha_actual,
                )
                creados += 1
                self.stdout.write(self.style.SUCCESS(f"Agente creado: {agente.nombre}"))
            elif actualizar:
                agente.empresa = "Customer G · datos de prueba"
                agente.email = "eddymamanimamani9@gmail.com"
                agente.save(update_fields=["empresa", "email"])
                actualizados += 1
                self.stdout.write(self.style.WARNING(f"Agente actualizado: {agente.nombre}"))
            else:
                existentes += 1
                self.stdout.write(f"Agente existente, sin cambios: {agente.nombre}")

        for datos in PROVEEDORES_PRUEBA:
            proveedor = ModeloProveedor.objects.filter(
                codigo_tienda=datos["codigo_tienda"]
            ).first()

            if proveedor is None:
                ModeloProveedor.objects.create(
                    **datos,
                    id_agente=agente,
                    fecha_registro=fecha_actual,
                )
                creados += 1
                self.stdout.write(
                    self.style.SUCCESS(f"Proveedor creado: {datos['codigo_tienda']}")
                )
                continue

            if actualizar:
                proveedor.nombre = datos["nombre"]
                proveedor.telefono = datos["telefono"]
                proveedor.linea_producto = datos["linea_producto"]
                campos_actualizados = ["nombre", "telefono", "linea_producto"]
                if not solo_proveedores:
                    proveedor.id_agente = agente
                    campos_actualizados.append("id_agente")
                proveedor.save(
                    update_fields=campos_actualizados
                )
                actualizados += 1
                self.stdout.write(
                    self.style.WARNING(f"Proveedor actualizado: {datos['codigo_tienda']}")
                )
            else:
                existentes += 1
                self.stdout.write(
                    f"Proveedor existente, sin cambios: {datos['codigo_tienda']}"
                )

        return creados, existentes, actualizados
