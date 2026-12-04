from datetime import date
from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from apps.catalog.infrastructure.models import ModeloProducto
from apps.clients.infrastructure.models import ModeloCliente
from apps.forecasting.infrastructure.planning_repository import (
    RepositorioDatosPlanificacionCompra,
)
from apps.inventory.infrastructure.models import ModeloConfiguracionInventario
from apps.sales.infrastructure.models import ModeloDetalleVenta, ModeloVenta
from apps.security.infrastructure.models import ModeloRol, ModeloUsuario


class SeedPredictiveDemoTests(TestCase):
    def setUp(self):
        rol, _ = ModeloRol.objects.get_or_create(
            nombre_rol="ADMINISTRADOR",
            defaults={"descripcion": "Administración"},
        )
        self.admin = ModeloUsuario.objects.create(
            username="admin-seed",
            nombre_completo="Administrador de pruebas",
            email="admin-seed@example.com",
            email_verificado=True,
            id_rol=rol,
            estado_usuario="ACTIVO",
            usa_2fa=False,
        )

    def test_carga_catalogo_ventas_inventario_y_comparables(self):
        salida = StringIO()

        call_command(
            "seed_predictive_demo",
            admin=self.admin.username,
            ventas_por_semana=1,
            stdout=salida,
        )

        self.assertEqual(ModeloProducto.objects.count(), 18)
        self.assertEqual(
            ModeloProducto.objects.filter(familia_predictiva__isnull=False).count(),
            18,
        )
        self.assertEqual(ModeloCliente.objects.count(), 10)
        self.assertEqual(ModeloVenta.objects.count(), 97)
        self.assertEqual(ModeloDetalleVenta.objects.count(), 485)
        self.assertEqual(
            ModeloConfiguracionInventario.objects.filter(
                operacion_apertura__isnull=False
            ).count(),
            18,
        )

        productos = RepositorioDatosPlanificacionCompra().consultar(
            tuple(
                ModeloProducto.objects.values_list(
                    "familia_predictiva__codigo", flat=True
                ).distinct()
            ),
            date(2027, 2, 15),
            4,
        )
        self.assertEqual(len(productos), 18)
        self.assertTrue(all(item.stock_fisico is not None for item in productos))
        self.assertGreater(sum(item.ventas_comparables for item in productos), 0)
        self.assertIn("Escenario predictivo cargado correctamente", salida.getvalue())
