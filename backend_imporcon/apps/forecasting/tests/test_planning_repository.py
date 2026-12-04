from datetime import date, datetime, time
from decimal import Decimal

from apps.catalog.application.dtos import CategoriaDTO, PresentacionDTO, ProductoDTO
from apps.catalog.infrastructure.models import ModeloProducto
from apps.clients.infrastructure.models import (
    ModeloClasificacionCliente,
    ModeloCliente,
)
from apps.catalog.infrastructure.repositories import RepositorioCatalogo
from apps.catalog.tests.base import BaseCatalogoTest
from apps.forecasting.infrastructure.models import ModeloFamiliaPredictiva
from apps.forecasting.infrastructure.planning_repository import (
    RepositorioDatosPlanificacionCompra,
)
from apps.inventory.application.dtos import AperturaDTO, FilaMovimientoDTO
from apps.inventory.application.services import InventarioService
from apps.inventory.infrastructure.models import ModeloConfiguracionInventario
from apps.inventory.infrastructure.repositories import RepositorioInventario
from apps.sales.infrastructure.models import (
    ModeloDetalleVenta,
    ModeloDetallePedidoVenta,
    ModeloPedidoVenta,
    ModeloProductoPedidoVenta,
    ModeloVenta,
)
from django.utils import timezone
from apps.supply.infrastructure.models import (
    ModeloAgenteCompra,
    ModeloContenedor,
    ModeloLineaPedido,
    ModeloPedido,
)


class RepositorioDatosPlanificacionCompraTests(BaseCatalogoTest):
    def setUp(self):
        super().setUp()
        clasificacion, _ = ModeloClasificacionCliente.objects.get_or_create(
            codigo="nuevo",
            defaults={
                "nombre": "Cliente nuevo",
                "porcentaje_descuento": Decimal("0.00"),
                "actualizado_por": self.admin,
            },
        )
        self.cliente = ModeloCliente.objects.create(
            nombre_completo="Cliente comparable",
            clasificacion=clasificacion,
            creado_por=self.admin,
            actualizado_por=self.admin,
        )
        familia, _ = ModeloFamiliaPredictiva.objects.get_or_create(
            codigo="GLOBOS_LATEX",
            defaults={"nombre": "Globos de latex", "activa": True},
        )
        categoria = self.servicio.crear_categoria(CategoriaDTO("Pronostico"))
        creado = self.servicio.crear_producto(
            ProductoDTO("Globo rojo", categoria["id_categoria"], "Bolsa")
        )
        self.producto_id = creado["id_producto"]
        self.base_id = creado["presentacion_base"]["id_presentacion"]
        ModeloProducto.objects.filter(pk=self.producto_id).update(
            familia_predictiva=familia
        )
        actualizado = self.servicio.crear_presentacion(
            self.producto_id,
            PresentacionDTO("Caja", self.base_id, 10),
        )
        self.caja_id = next(
            item["id_presentacion"]
            for item in actualizado["presentaciones"]
            if item["nombre"] == "Caja"
        )

        inventario = InventarioService(
            RepositorioInventario(), RepositorioCatalogo()
        )
        inventario.confirmar_apertura(
            AperturaDTO(
                self.producto_id,
                [FilaMovimientoDTO(self.base_id, 150)],
                False,
                "apertura-pronostico",
                self.admin.pk,
            )
        )
        ModeloConfiguracionInventario.objects.filter(
            producto_id=self.producto_id
        ).update(stock_minimo_base=15)

        pedido = ModeloPedidoVenta.objects.create(
            codigo="PV-FORECAST-01",
            estado="en_preparacion",
            creado_por=self.admin,
            actualizado_por=self.admin,
            clave_idempotencia="pedido-forecast-01",
            huella_solicitud="a" * 64,
        )
        producto_pedido = ModeloProductoPedidoVenta.objects.create(
            pedido=pedido,
            producto_id=self.producto_id,
        )
        ModeloDetallePedidoVenta.objects.create(
            producto_pedido=producto_pedido,
            presentacion_solicitada_id=self.base_id,
            cantidad_solicitada_original=30,
            cantidad_vigente=30,
            factor_base_snapshot=1,
            cantidad_base_reservada=30,
        )

    def test_compone_inventario_reservas_minimo_y_presentacion_sin_duplicar_datos(self):
        productos = RepositorioDatosPlanificacionCompra().consultar(
            ("GLOBOS_LATEX",),
            date(2027, 2, 15),
            4,
        )

        self.assertEqual(len(productos), 1)
        producto = productos[0]
        self.assertEqual(producto.stock_fisico, 150)
        self.assertEqual(producto.cantidad_reservada, 30)
        self.assertEqual(producto.stock_minimo, 15)
        self.assertEqual(producto.presentacion_compra.id_presentacion, self.caja_id)
        self.assertEqual(producto.presentacion_compra.factor_base, 10)
        self.assertEqual(producto.ventas_comparables, 0)
        self.assertEqual(producto.ingresos_transito, ())

    def test_incluye_transito_en_piezas_y_advierte_unidad_ambigua(self):
        agente = ModeloAgenteCompra.objects.create(nombre="Agente tránsito")
        pedido = ModeloPedido.objects.create(
            numero_pedido="PED-TRANSITO-01",
            id_agente=agente,
            estado="confirmado",
        )
        ModeloContenedor.objects.create(
            id_pedido=pedido,
            codigo_contenedor="CONT-TRANSITO-01",
            numero_sello="SELLO-01",
            buque="Buque de prueba",
            puerto_origen="Ningbo",
            puerto_destino="Arica",
            fecha_estimada_llegada=date(2027, 2, 10),
        )
        ModeloLineaPedido.objects.create(
            id_pedido=pedido,
            producto_id=self.producto_id,
            cantidad=20,
            unidad_texto="piezas",
            estado_cumplimiento="embarcada",
        )
        ModeloLineaPedido.objects.create(
            id_pedido=pedido,
            producto_id=self.producto_id,
            cantidad=3,
            unidad_texto="cajas",
            estado_cumplimiento="embarcada",
        )

        producto = RepositorioDatosPlanificacionCompra().consultar(
            ("GLOBOS_LATEX",),
            date(2027, 2, 15),
            4,
        )[0]

        self.assertEqual(len(producto.ingresos_transito), 1)
        self.assertEqual(producto.ingresos_transito[0].cantidad_base, 20)
        self.assertTrue(
            any("no equivale" in aviso for aviso in producto.advertencias_datos)
        )

    def test_historial_comparable_promedia_dos_periodos_de_52_semanas(self):
        presentacion = ModeloProducto.objects.get(pk=self.producto_id).presentaciones.get(
            pk=self.base_id
        )
        for indice, (fecha, cantidad) in enumerate(
            ((date(2026, 1, 5), 100), (date(2025, 1, 6), 300)), start=1
        ):
            fecha_hora = timezone.make_aware(datetime.combine(fecha, time(10)))
            venta = ModeloVenta.objects.create(
                codigo=f"NV-COMP-{indice}",
                cliente=self.cliente,
                estado="confirmada",
                condicion_pago="contado",
                descuento_habitual_snapshot=Decimal("0.00"),
                descuento_aplicado=Decimal("0.00"),
                subtotal_bruto=Decimal(cantidad),
                monto_descuento=Decimal("0.00"),
                total_neto=Decimal(cantidad),
                identidad_verificada=True,
                verificada_por=self.admin,
                fecha_verificacion=fecha_hora,
                confirmada_por=self.admin,
                fecha_confirmacion=fecha_hora,
                clave_idempotencia=f"venta-comparable-{indice}",
                huella_solicitud=str(indice) * 64,
            )
            ModeloDetalleVenta.objects.create(
                venta=venta,
                presentacion=presentacion,
                codigo_snapshot="COMP",
                descripcion_snapshot="Comparable",
                presentacion_snapshot="Bolsa",
                factor_snapshot=1,
                precio_base_snapshot=Decimal("1.00"),
                cantidad_presentacion=cantidad,
                cantidad_base=cantidad,
                precio_presentacion=Decimal("1.00"),
                subtotal_bruto=Decimal(cantidad),
                monto_descuento=Decimal("0.00"),
                subtotal_neto=Decimal(cantidad),
            )

        producto = RepositorioDatosPlanificacionCompra().consultar(
            ("GLOBOS_LATEX",), date(2027, 1, 4), 1
        )[0]

        self.assertEqual(producto.ventas_comparables, 200)

    def test_semana_comparable_conserva_posicion_en_carnaval(self):
        semana_2027 = date(2027, 1, 11)

        comparable_2026 = RepositorioDatosPlanificacionCompra._semana_comparable(
            semana_2027, 1
        )
        comparable_2025 = RepositorioDatosPlanificacionCompra._semana_comparable(
            semana_2027, 2
        )

        self.assertEqual(comparable_2026, date(2026, 1, 19))
        self.assertEqual(comparable_2025, date(2025, 2, 3))

    def test_periodo_comparable_es_consecutivo_y_alineado_a_carnaval(self):
        periodo = RepositorioDatosPlanificacionCompra._periodo_comparable(
            date(2027, 1, 4), 8, 1, {"carnaval"}
        )

        self.assertEqual(periodo[0], date(2026, 1, 12))
        self.assertEqual(periodo[-1], date(2026, 3, 2))
        self.assertEqual(len(set(periodo)), 8)
