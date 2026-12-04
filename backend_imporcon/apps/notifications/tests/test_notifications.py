from datetime import date, datetime, timedelta
from decimal import Decimal

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.catalog.infrastructure.models import ModeloCategoria, ModeloPresentacion, ModeloProducto
from apps.catalog.tests.base import BaseCatalogoTest
from apps.inventory.infrastructure.models import ModeloConfiguracionInventario, ModeloMovimientoInventario, ModeloOperacionInventario
from apps.notifications.application.services import NotificacionesService
from apps.notifications.domain.entities import EventoNotificacion
from apps.notifications.infrastructure.models import ModeloNotificacion
from apps.notifications.infrastructure.order_notifier import NotificadorPedidoPreparado
from apps.notifications.infrastructure.repositories import RepositorioNotificaciones, RelojNotificaciones
from apps.inventory.infrastructure.stock_notifier import NotificadorStockInventario
from apps.sales.infrastructure.models import ModeloPedidoVenta


class RepositorioFalso:
    def __init__(self):
        self.eventos = []
        self.resueltas = []
        self.stock = None
        self.pedido = None
        self.cuotas = []
        self.llegadas = []

    def crear_o_actualizar(self, evento):
        self.eventos.append(evento)
        return 1

    def resolver_clave(self, clave, ahora): self.resueltas.append(clave)
    def resolver_ausentes(self, tipo, claves, ahora): self.resueltas.append((tipo, tuple(claves)))
    def condicion_stock(self, producto_id): return self.stock
    def pedido_preparado(self, pedido_id): return self.pedido
    def cuotas_vencidas(self, hoy): return self.cuotas
    def llegadas_proximas(self, desde, hasta): return self.llegadas


class RelojFijo:
    def hoy(self): return date(2026, 10, 30)
    def ahora(self): return timezone.make_aware(datetime(2026, 10, 30, 8, 0))


class EventosNotificacionesTests(TestCase):
    def setUp(self):
        self.repo = RepositorioFalso()
        self.servicio = NotificacionesService(self.repo, RelojFijo())

    def test_genera_alerta_de_stock_bajo(self):
        self.repo.stock = {"producto": "Globo", "saldo_base": 4, "stock_minimo_base": 5}
        self.servicio.sincronizar_stock(7)
        self.assertEqual(self.repo.eventos[0].tipo, "stock_bajo")
        self.assertEqual(self.repo.eventos[0].clave_evento, "stock_bajo:7")

    def test_genera_alerta_de_producto_agotado_y_resuelve_stock_bajo(self):
        self.repo.stock = {"producto": "Globo", "saldo_base": 0, "stock_minimo_base": 5}
        self.servicio.sincronizar_stock(7)
        self.assertEqual(self.repo.eventos[0].tipo, "producto_agotado")
        self.assertIn("stock_bajo:7", self.repo.resueltas)

    def test_genera_notificacion_de_pedido_preparado(self):
        self.repo.pedido = {"codigo": "PV-001"}
        self.servicio.sincronizar_pedido_preparado(3)
        self.assertEqual(self.repo.eventos[0].tipo, "pedido_preparado")
        self.assertIn("PV-001", self.repo.eventos[0].mensaje)

    def test_revision_diaria_genera_alerta_de_cuota_vencida(self):
        self.repo.cuotas = [{
            "cuota_id": 8, "venta_id": 2, "venta": "V-002", "cliente_id": 4,
            "cliente": "Cliente", "fecha_vencimiento": "2026-10-29", "saldo": "120.00",
        }]
        self.servicio.ejecutar_revision_diaria()
        self.assertEqual(self.repo.eventos[0].tipo, "cuota_vencida")
        self.assertEqual(self.repo.eventos[0].nivel, "critica")

    def test_revision_diaria_genera_alerta_de_llegada_proxima(self):
        self.repo.llegadas = [{
            "contenedor_id": 5, "contenedor": "MSCU-1", "pedido_id": 9,
            "pedido": "PED-0009", "fecha_estimada_llegada": date(2026, 11, 2),
        }]
        self.servicio.ejecutar_revision_diaria()
        self.assertEqual(self.repo.eventos[0].tipo, "llegada_proxima")
        self.assertIn("3 día(s)", self.repo.eventos[0].mensaje)


class PersistenciaYAPINotificacionesTests(BaseCatalogoTest):
    def setUp(self):
        super().setUp()
        self.repo = RepositorioNotificaciones()
        self.servicio = NotificacionesService(self.repo, RelojNotificaciones())
        self.evento = EventoNotificacion(
            tipo="stock_bajo", nivel="advertencia", clave_evento="stock_bajo:99",
            titulo="Stock bajo", mensaje="Producto de prueba con stock bajo.",
            ruta="/dashboard/inventario", datos={"producto_id": 99},
        )

    def test_no_duplica_un_evento_vigente(self):
        self.repo.crear_o_actualizar(self.evento)
        self.repo.crear_o_actualizar(self.evento)
        self.assertEqual(ModeloNotificacion.objects.filter(clave_evento="stock_bajo:99").count(), 1)

    def test_adaptadores_de_inventario_y_pedido_generan_notificaciones(self):
        categoria = ModeloCategoria.objects.create(nombre="Notificaciones")
        producto = ModeloProducto.objects.create(codigo_interno="IMP-P-NOTIF", nombre="Producto crítico", categoria=categoria)
        presentacion = ModeloPresentacion.objects.create(producto=producto, nombre="Pieza")
        operacion = ModeloOperacionInventario.objects.create(
            tipo="apertura", origen="inventario", referencia_origen="notif:test",
            clave_idempotencia="notif-test", huella_solicitud="n" * 64, responsable=self.admin,
        )
        ModeloConfiguracionInventario.objects.create(
            producto=producto, stock_minimo_base=10, operacion_apertura=operacion,
        )
        ModeloMovimientoInventario.objects.create(
            operacion=operacion, producto=producto, presentacion=presentacion,
            direccion="entrada", cantidad_presentacion=5, factor_base_aplicado=1,
            cantidad_base=5, referencia_detalle_origen="prueba",
        )
        pedido = ModeloPedidoVenta.objects.create(
            codigo="PV-NOT-1", estado="preparado", creado_por=self.admin, actualizado_por=self.admin,
            clave_idempotencia="pedido-notificacion-1", huella_solicitud="p" * 64,
        )
        with self.captureOnCommitCallbacks(execute=True):
            NotificadorStockInventario().notificar(producto.pk)
            NotificadorPedidoPreparado().pedido_preparado(pedido.pk)
        self.assertTrue(ModeloNotificacion.objects.filter(clave_evento=f"stock_bajo:{producto.pk}").exists())
        self.assertTrue(ModeloNotificacion.objects.filter(clave_evento=f"pedido_preparado:{pedido.pk}").exists())

    def test_consultas_diarias_funcionan_sin_eventos(self):
        self.assertEqual(self.repo.cuotas_vencidas(timezone.localdate()), [])
        self.assertEqual(self.repo.llegadas_proximas(timezone.localdate(), timezone.localdate() + timedelta(days=7)), [])

    def test_contador_lectura_individual_y_lectura_total(self):
        self.repo.crear_o_actualizar(self.evento)
        otra = EventoNotificacion(
            tipo="pedido_preparado", nivel="info", clave_evento="pedido_preparado:1",
            titulo="Pedido preparado", mensaje="Pedido listo.", ruta="/dashboard/ventas/pedidos/1",
        )
        self.repo.crear_o_actualizar(otra)
        notificacion = ModeloNotificacion.objects.get(clave_evento="stock_bajo:99")

        contador = self.client.get("/api/notifications/contador/", **self.auth())
        self.assertEqual(contador.status_code, 200)
        self.assertEqual(contador.data["no_leidas"], 2)

        leida = self.client.patch(f"/api/notifications/{notificacion.pk}/leer/", {}, format="json", **self.auth())
        self.assertEqual(leida.status_code, 200)
        self.assertTrue(leida.data["leida"])

        todas = self.client.post("/api/notifications/leer-todas/", {}, format="json", **self.auth())
        self.assertEqual(todas.data["actualizadas"], 1)
        self.assertEqual(self.client.get("/api/notifications/contador/", **self.auth()).data["no_leidas"], 0)

    def test_listado_paginado_y_permiso_exclusivo_de_administrador(self):
        self.repo.crear_o_actualizar(self.evento)
        respuesta = self.client.get("/api/notifications/", {"tamano": 1}, **self.auth())
        denegada = self.client.get("/api/notifications/", **self.auth(self.encargado))
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.data["paginacion"]["total"], 1)
        self.assertEqual(denegada.status_code, 403)

    def test_historial_filtra_tipo_lectura_vigencia_y_texto(self):
        self.repo.crear_o_actualizar(self.evento)
        notificacion = ModeloNotificacion.objects.get()
        notificacion.leida = True
        notificacion.vigente = False
        notificacion.fecha_leida = timezone.now()
        notificacion.fecha_resolucion = timezone.now()
        notificacion.save(update_fields=["leida", "vigente", "fecha_leida", "fecha_resolucion"])
        respuesta = self.client.get("/api/notifications/", {
            "tipo": "stock_bajo", "estado": "leidas", "vigencia": "resueltas", "q": "prueba",
        }, **self.auth())
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.data["paginacion"]["total"], 1)

    def test_listado_mantiene_cantidad_constante_de_consultas(self):
        self.repo.crear_o_actualizar(self.evento)
        with CaptureQueriesContext(connection) as consultas:
            resultado = self.repo.listar(self.admin.pk, 1, 15, False, "todos", "", "", "todas", "")
        self.assertEqual(resultado["paginacion"]["total"], 1)
        self.assertLessEqual(len(consultas), 2)

    def test_conserva_historial_y_limpia_solo_resueltas_leidas_antiguas(self):
        self.repo.crear_o_actualizar(self.evento)
        n = ModeloNotificacion.objects.get()
        n.leida = True
        n.vigente = False
        n.fecha_leida = timezone.now() - timedelta(days=200)
        n.fecha_resolucion = timezone.now() - timedelta(days=200)
        n.save(update_fields=["leida", "vigente", "fecha_leida", "fecha_resolucion"])
        borradas = self.servicio.limpiar_historicas(180)
        self.assertEqual(borradas, 1)
        self.assertFalse(ModeloNotificacion.objects.exists())
