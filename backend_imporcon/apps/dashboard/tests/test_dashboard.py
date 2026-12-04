from decimal import Decimal

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.catalog.infrastructure.models import (
    ModeloCategoria,
    ModeloPresentacion,
    ModeloProducto,
)
from apps.catalog.tests.base import BaseCatalogoTest
from apps.clients.infrastructure.models import ModeloCliente
from apps.inventory.infrastructure.models import (
    ModeloConfiguracionInventario,
    ModeloMovimientoInventario,
    ModeloOperacionInventario,
)
from apps.sales.infrastructure.models import ModeloVenta


class TestDashboardAdministrador(BaseCatalogoTest):
    url = "/api/dashboard/administrador/resumen/"

    def test_resumen_requiere_administrador(self):
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.get(self.url, **self.auth(self.encargado)).status_code, 403)

    def test_resumen_consolida_secciones_y_acepta_periodo(self):
        respuesta = self.client.get(self.url, {"periodo": "7d"}, **self.auth())

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.data["periodo"], "7d")
        self.assertIn("ventas", respuesta.data["kpis"])
        self.assertIn("importaciones", respuesta.data)
        self.assertIn("ventas_por_condicion", respuesta.data)
        self.assertIn("productos_mas_vendidos", respuesta.data)
        self.assertIn("alertas", respuesta.data)
        self.assertEqual(len(respuesta.data["serie_ventas"]), 7)
        self.assertEqual(
            [fila["condicion"] for fila in respuesta.data["ventas_por_condicion"]],
            ["contado", "credito"],
        )

    def test_periodo_invalido_es_rechazado(self):
        respuesta = self.client.get(self.url, {"periodo": "anual"}, **self.auth())
        self.assertEqual(respuesta.status_code, 400)

    def test_inventario_separa_sin_apertura_agotados_y_stock_bajo(self):
        categoria = ModeloCategoria.objects.create(nombre="Dashboard")
        sin_apertura = ModeloProducto.objects.create(
            codigo_interno="IMP-P-DASH-1", nombre="Sin apertura", categoria=categoria
        )
        bajo = ModeloProducto.objects.create(
            codigo_interno="IMP-P-DASH-2", nombre="Stock bajo", categoria=categoria
        )
        agotado = ModeloProducto.objects.create(
            codigo_interno="IMP-P-DASH-3", nombre="Agotado", categoria=categoria
        )
        presentacion_bajo = ModeloPresentacion.objects.create(
            producto=bajo, nombre="Pieza"
        )
        ModeloPresentacion.objects.create(producto=agotado, nombre="Pieza")
        operaciones = []
        for indice, producto in enumerate((bajo, agotado), start=1):
            operacion = ModeloOperacionInventario.objects.create(
                tipo="apertura",
                origen="inventario",
                referencia_origen=f"dashboard:{indice}",
                clave_idempotencia=f"dashboard-apertura-{indice}",
                huella_solicitud=str(indice) * 64,
                responsable=self.admin,
            )
            ModeloConfiguracionInventario.objects.create(
                producto=producto,
                stock_minimo_base=10,
                operacion_apertura=operacion,
            )
            operaciones.append(operacion)
        ModeloMovimientoInventario.objects.create(
            operacion=operaciones[0],
            producto=bajo,
            presentacion=presentacion_bajo,
            direccion="entrada",
            cantidad_presentacion=5,
            factor_base_aplicado=1,
            cantidad_base=5,
            referencia_detalle_origen="apertura",
        )

        respuesta = self.client.get(self.url, **self.auth())

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.data["inventario"]["stock_bajo"], 1)
        self.assertEqual(respuesta.data["inventario"]["agotados"], 1)
        ids_criticos = {
            fila["producto_id"]
            for fila in respuesta.data["inventario"]["productos_criticos"]
        }
        self.assertNotIn(sin_apertura.pk, ids_criticos)
        self.assertIn(bajo.pk, ids_criticos)
        self.assertIn(agotado.pk, ids_criticos)

    def test_consultas_del_dashboard_son_constantes_y_acotadas(self):
        with CaptureQueriesContext(connection) as consultas:
            respuesta = self.client.get(self.url, **self.auth())

        self.assertEqual(respuesta.status_code, 200)
        self.assertLessEqual(
            len(consultas), 24, [consulta["sql"] for consulta in consultas]
        )

    def test_por_cobrar_no_incluye_ventas_al_contado(self):
        cliente = ModeloCliente.objects.create(
            nombre_completo="Cliente Dashboard",
            ci="DASH-1",
            ci_normalizada="DASH1",
            clasificacion_id="nuevo",
            estado_credito="habilitado",
            creado_por=self.admin,
            actualizado_por=self.admin,
        )
        ahora = timezone.now()
        comunes = {
            "cliente": cliente,
            "estado": "confirmada",
            "descuento_habitual_snapshot": Decimal("0.00"),
            "descuento_aplicado": Decimal("0.00"),
            "subtotal_bruto": Decimal("100.00"),
            "monto_descuento": Decimal("0.00"),
            "total_neto": Decimal("100.00"),
            "identidad_verificada": True,
            "verificada_por": self.admin,
            "fecha_verificacion": ahora,
            "confirmada_por": self.admin,
            "fecha_confirmacion": ahora,
        }
        ModeloVenta.objects.create(
            **comunes,
            codigo="NV-DASH-CREDITO",
            condicion_pago="credito",
            clave_idempotencia="dashboard-venta-credito",
            huella_solicitud="c" * 64,
        )
        ModeloVenta.objects.create(
            **comunes,
            codigo="NV-DASH-CONTADO",
            condicion_pago="contado",
            clave_idempotencia="dashboard-venta-contado",
            huella_solicitud="d" * 64,
        )

        respuesta = self.client.get(self.url, **self.auth())

        self.assertEqual(
            Decimal(respuesta.data["kpis"]["cobros"]["total"]),
            Decimal("100.00"),
        )
