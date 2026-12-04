from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from apps.supply.management.commands.seed_supply_test_data import PROVEEDORES_PRUEBA
from apps.supply.models import ModeloAgenteCompra, ModeloProveedor


class SeedSupplyTestDataCommandTests(TestCase):
    def test_crea_agente_y_proveedores_sin_duplicarlos(self):
        salida = StringIO()

        call_command("seed_supply_test_data", stdout=salida)
        call_command("seed_supply_test_data", stdout=salida)

        agente = ModeloAgenteCompra.objects.get(nombre="Agente G (pruebas)")
        self.assertEqual(ModeloAgenteCompra.objects.filter(nombre=agente.nombre).count(), 1)
        self.assertEqual(ModeloProveedor.objects.count(), len(PROVEEDORES_PRUEBA))
        self.assertFalse(ModeloProveedor.objects.exclude(id_agente=agente).exists())
        self.assertEqual(
            ModeloProveedor.objects.get(codigo_tienda="C1-1599").telefono,
            "18006516222 / 85296261",
        )

    def test_dry_run_no_escribe_datos(self):
        salida = StringIO()

        call_command("seed_supply_test_data", dry_run=True, stdout=salida)

        self.assertFalse(ModeloAgenteCompra.objects.exists())
        self.assertFalse(ModeloProveedor.objects.exists())
        self.assertIn("no se escribió ningún dato", salida.getvalue())

    def test_solo_proveedores_no_crea_agente(self):
        call_command("seed_supply_test_data", solo_proveedores=True)

        self.assertFalse(ModeloAgenteCompra.objects.exists())
        self.assertEqual(ModeloProveedor.objects.count(), len(PROVEEDORES_PRUEBA))
        self.assertFalse(ModeloProveedor.objects.exclude(id_agente=None).exists())
