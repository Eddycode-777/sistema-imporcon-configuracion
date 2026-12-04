from datetime import timedelta
from decimal import Decimal
import uuid

from django.utils import timezone

from apps.catalog.application.dtos import CategoriaDTO, PresentacionDTO, ProductoDTO
from apps.catalog.infrastructure.models import ModeloCodigoPresentacion, ModeloProductoFoto
from apps.catalog.tests.base import BaseCatalogoTest
from apps.clients.infrastructure.models import ModeloCliente
from apps.inventory.application.dtos import AperturaDTO, FilaMovimientoDTO, UbicacionDTO
from apps.inventory.application.services import InventarioService
from apps.inventory.infrastructure.models import ModeloMovimientoInventario
from apps.inventory.infrastructure.repositories import RepositorioInventario
from apps.sales.application.dtos import GuardarPedidoDTO, LineaPedidoDTO, RegistrarPreparacionDTO, ReportarFaltanteDTO, ResolverFaltanteDTO
from apps.sales.application.services import PedidosService
from apps.sales.domain.exceptions import ConflictoPedido, ReglaPedido
from apps.sales.infrastructure.repositories import IntegracionesPedidosDjango, RelojDjango, RepositorioPedidos, UnitOfWorkPedidosDjango
from apps.sales.infrastructure.models import (
    ModeloDetallePedidoVenta,
    ModeloEventoPreparacion,
    ModeloProductoPedidoVenta,
)


class NotificadorPedidosFalso:
    def __init__(self):
        self.pedidos_preparados = []

    def pedido_preparado(self, pedido_id):
        self.pedidos_preparados.append(pedido_id)


class TestPedidosReservas(BaseCatalogoTest):
    def setUp(self):
        super().setUp()
        categoria = self.servicio.crear_categoria(CategoriaDTO("Artículos de fiesta"))
        self.producto = self.servicio.crear_producto(ProductoDTO("Vincha lisa", categoria["id_categoria"], "Pieza", precio_base_bs=Decimal("0.50")))
        self.base = self.producto["presentacion_base"]
        self.producto = self.servicio.crear_presentacion(self.producto["id_producto"], PresentacionDTO("Paquete", self.base["id_presentacion"], 12))
        self.paquete = next(p for p in self.producto["presentaciones"] if p["nombre"] == "Paquete")
        ModeloCodigoPresentacion.objects.create(presentacion_id=self.base["id_presentacion"], valor="1234567890123", simbologia="ean13", origen="gtin_autorizado", usuario=self.admin)
        ModeloCodigoPresentacion.objects.create(presentacion_id=self.paquete["id_presentacion"], valor="IMP-E000001", simbologia="code128", origen="interno_generado", usuario=self.admin)
        self.inventario = InventarioService(RepositorioInventario(), self.servicio.repo)
        self.inventario.confirmar_apertura(AperturaDTO(self.producto["id_producto"], [FilaMovimientoDTO(self.base["id_presentacion"], 100)], False, "apertura-ventas", self.admin.pk))
        self.cliente = ModeloCliente.objects.create(nombre_completo="Gaby Sánchez", ci="123", ci_normalizada="123", clasificacion_id="fijo", estado_credito="habilitado", creado_por=self.admin, actualizado_por=self.admin)
        self.notificador = NotificadorPedidosFalso()
        self.pedidos = PedidosService(
            RepositorioPedidos(), IntegracionesPedidosDjango(),
            UnitOfWorkPedidosDjango(), RelojDjango(), self.notificador,
        )

    def dto(self, cantidad=2, presentacion=None, preparador=None):
        return GuardarPedidoDTO(
            self.cliente.pk, timezone.now() + timedelta(days=1), "Recoge en almacén",
            [LineaPedidoDTO(self.producto["id_producto"], (presentacion or self.paquete)["id_presentacion"], cantidad)],
            [preparador or self.admin.pk],
            f"pedido-test-{uuid.uuid4()}",
        )

    def confirmar(self, cantidad=2):
        pedido = self.pedidos.crear(self.dto(cantidad), self.admin.pk)
        return self.pedidos.confirmar(pedido["id_pedido"], self.admin.pk)

    def confirmar_con_dos_preparadores(self, cantidad=2, presentacion=None):
        dto = GuardarPedidoDTO(
            self.cliente.pk, timezone.now() + timedelta(days=1), "Recoge en almacÃ©n",
            [LineaPedidoDTO(self.producto["id_producto"], (presentacion or self.paquete)["id_presentacion"], cantidad)],
            [self.admin.pk, self.encargado.pk],
            f"pedido-test-{uuid.uuid4()}",
        )
        return self.pedidos.crear_confirmado(dto, self.admin.pk)

    def test_confirmar_reserva_sin_crear_movimientos(self):
        movimientos_antes = ModeloMovimientoInventario.objects.count()
        pedido = self.confirmar(2)
        self.assertEqual(pedido["estado"], "pendiente_preparacion")
        self.assertEqual(pedido["detalles"][0]["factor_base"], 12)
        self.assertEqual(pedido["detalles"][0]["cantidad_base_reservada"], 24)
        self.assertEqual(RepositorioPedidos().reservado_producto(self.producto["id_producto"]), 24)
        self.assertEqual(ModeloMovimientoInventario.objects.count(), movimientos_antes)

    def test_presentaciones_del_mismo_producto_comparten_agrupacion_de_preparacion(self):
        dto = GuardarPedidoDTO(
            self.cliente.pk,
            timezone.now() + timedelta(days=1),
            "Dos presentaciones del mismo producto",
            [
                LineaPedidoDTO(self.producto["id_producto"], self.base["id_presentacion"], 12),
                LineaPedidoDTO(self.producto["id_producto"], self.paquete["id_presentacion"], 1),
            ],
            [self.admin.pk],
            f"pedido-agrupacion-{uuid.uuid4()}",
        )
        pedido = self.pedidos.crear_confirmado(dto, self.admin.pk)

        agrupacion = ModeloProductoPedidoVenta.objects.get(pedido_id=pedido["id_pedido"])
        self.assertEqual(agrupacion.producto_id, self.producto["id_producto"])
        self.assertEqual(
            ModeloDetallePedidoVenta.objects.filter(producto_pedido=agrupacion).count(), 2,
        )

        preparado = self.pedidos.contar(RegistrarPreparacionDTO(
            pedido["id_pedido"], self.admin.pk, f"conteo-agrupado-{uuid.uuid4()}",
            producto_id=self.producto["id_producto"],
            presentacion_id=self.paquete["id_presentacion"], cantidad=2,
        ))
        evento = ModeloEventoPreparacion.objects.get(producto_pedido=agrupacion)
        self.assertEqual(evento.delta_cantidad_base, 24)
        self.assertEqual(preparado["resumen_productos"][0]["pendiente_base"], 0)

    def test_opciones_informa_estado_credito_sin_bloquear_al_cliente(self):
        self.cliente.estado_credito = "suspendido"
        self.cliente.save(update_fields=["estado_credito"])

        cliente = next(c for c in self.pedidos.opciones()["clientes"] if c["id_cliente"] == self.cliente.pk)

        self.assertEqual(cliente["estado_credito"], "suspendido")

    def test_crear_confirmado_reserva_y_bloquea_edicion(self):
        pedido = self.pedidos.crear_confirmado(self.dto(2), self.admin.pk)
        self.assertEqual(pedido["estado"], "pendiente_preparacion")
        self.assertEqual(pedido["detalles"][0]["cantidad_base_reservada"], 24)
        with self.assertRaises(ConflictoPedido):
            self.pedidos.actualizar(pedido["id_pedido"], self.dto(1), self.admin.pk)
        with self.assertRaises(ConflictoPedido):
            self.pedidos.asignar(pedido["id_pedido"], [self.encargado.pk], self.admin.pk)

    def test_crear_pedido_confirmado_es_idempotente(self):
        dto = self.dto(2)
        primero = self.pedidos.crear_confirmado(dto, self.admin.pk)
        segundo = self.pedidos.crear_confirmado(dto, self.admin.pk)

        self.assertEqual(segundo["id_pedido"], primero["id_pedido"])
        self.assertEqual(
            RepositorioPedidos().listar({"pagina": 1, "tamano": 100})["total"], 1,
        )

        diferente = GuardarPedidoDTO(
            dto.cliente_id, dto.fecha_hora_entrega, dto.observaciones,
            [LineaPedidoDTO(self.producto["id_producto"], self.paquete["id_presentacion"], 1)],
            dto.preparador_ids, dto.clave_idempotencia,
        )
        with self.assertRaises(ConflictoPedido):
            self.pedidos.crear_confirmado(diferente, self.admin.pk)

    def test_crear_confirmado_no_deja_borrador_si_falla_la_reserva(self):
        total_antes = self.pedidos.listar({"pagina": 1, "tamano": 100})["total"]
        with self.assertRaises(ConflictoPedido):
            self.pedidos.crear_confirmado(self.dto(9), self.admin.pk)
        total_despues = self.pedidos.listar({"pagina": 1, "tamano": 100})["total"]
        self.assertEqual(total_despues, total_antes)

    def test_reserva_impide_sobreventa_y_cancelar_la_libera(self):
        primero = self.confirmar(8)
        segundo = self.pedidos.crear(self.dto(1), self.admin.pk)
        with self.assertRaises(ConflictoPedido):
            self.pedidos.confirmar(segundo["id_pedido"], self.admin.pk)
        self.pedidos.cancelar(primero["id_pedido"], "El cliente canceló el pedido", self.admin.pk)
        confirmado = self.pedidos.confirmar(segundo["id_pedido"], self.admin.pk)
        self.assertEqual(confirmado["estado"], "pendiente_preparacion")

    def test_escaneo_repetido_es_intencional_e_idempotencia_no_duplica(self):
        pedido = self.confirmar(1)
        pedido_id = pedido["id_pedido"]
        uno = RegistrarPreparacionDTO(pedido_id, self.admin.pk, "lectura-1", codigo="1234567890123")
        self.pedidos.escanear(uno)
        self.pedidos.escanear(uno)
        self.pedidos.escanear(RegistrarPreparacionDTO(pedido_id, self.admin.pk, "lectura-2", codigo="1234567890123"))
        detalle = self.pedidos.detalle(pedido_id)
        self.assertEqual(detalle["resumen_productos"][0]["preparado_base"], 2)

    def test_code128_completa_y_exceso_es_rechazado(self):
        pedido = self.confirmar(1)
        pedido_id = pedido["id_pedido"]
        preparado = self.pedidos.escanear(RegistrarPreparacionDTO(pedido_id, self.admin.pk, "caja-1", codigo="IMP-E000001"))
        self.assertEqual(preparado["resumen_productos"][0]["pendiente_base"], 0)
        with self.assertRaises(ConflictoPedido):
            self.pedidos.escanear(RegistrarPreparacionDTO(pedido_id, self.admin.pk, "extra", codigo="1234567890123"))
        final = self.pedidos.finalizar(pedido_id, self.admin.pk)
        self.assertEqual(final["estado"], "preparado")
        self.assertEqual(self.notificador.pedidos_preparados, [pedido_id])
        self.pedidos.finalizar(pedido_id, self.admin.pk)
        self.assertEqual(self.notificador.pedidos_preparados, [pedido_id])

    def test_usuario_no_asignado_no_puede_preparar(self):
        pedido = self.confirmar(1)
        with self.assertRaises(ReglaPedido):
            self.pedidos.escanear(RegistrarPreparacionDTO(pedido["id_pedido"], self.encargado.pk, "no-asignado", codigo="1234567890123"))

    def test_reversion_compensa_sin_borrar_el_evento(self):
        pedido = self.confirmar(1); pedido_id = pedido["id_pedido"]
        preparado = self.pedidos.escanear(RegistrarPreparacionDTO(pedido_id, self.admin.pk, "unidad-revertible", codigo="1234567890123"))
        evento = next(e for e in preparado["eventos"] if e["delta_cantidad_base"] > 0)
        resultado = self.pedidos.revertir(pedido_id, evento["id_evento"], "Lectura realizada por error", "reversion-1", self.admin.pk)
        self.assertEqual(resultado["resumen_productos"][0]["preparado_base"], 0)
        self.assertEqual(len(resultado["eventos"]), 2)
        with self.assertRaises(ConflictoPedido):
            self.pedidos.revertir(pedido_id, evento["id_evento"], "Segundo intento", "reversion-2", self.admin.pk)

    def test_faltante_impide_finalizar_hasta_resolverlo(self):
        pedido = self.confirmar(1); pedido_id = pedido["id_pedido"]
        preparado = self.pedidos.escanear(RegistrarPreparacionDTO(pedido_id, self.admin.pk, "caja-completa", codigo="IMP-E000001"))
        incidencia = self.pedidos.reportar_faltante(ReportarFaltanteDTO(pedido_id, self.producto["id_producto"], 1, "Diferencia encontrada al verificar", self.admin.pk))
        with self.assertRaises(ConflictoPedido):
            self.pedidos.finalizar(pedido_id, self.admin.pk)
        self.pedidos.resolver_faltante(ResolverFaltanteDTO(incidencia["id_incidencia"], None, None, "Se encontró la unidad al revisar", self.admin.pk))
        final = self.pedidos.finalizar(pedido_id, self.admin.pk)
        self.assertEqual(final["estado"], "preparado")

    def test_conteo_asistido_respeta_la_cantidad_pendiente(self):
        pedido = self.confirmar(1); pedido_id = pedido["id_pedido"]
        self.pedidos.contar(RegistrarPreparacionDTO(pedido_id, self.admin.pk, "conteo-10", producto_id=self.producto["id_producto"], presentacion_id=self.base["id_presentacion"], cantidad=10))
        with self.assertRaises(ConflictoPedido):
            self.pedidos.contar(RegistrarPreparacionDTO(pedido_id, self.admin.pk, "conteo-exceso", producto_id=self.producto["id_producto"], presentacion_id=self.base["id_presentacion"], cantidad=3))

    def test_dos_preparadores_no_pueden_trabajar_el_mismo_producto(self):
        pedido = self.confirmar_con_dos_preparadores()
        pedido_id = pedido["id_pedido"]
        tomado = self.pedidos.tomar_producto(pedido_id, self.producto["id_producto"], self.admin.pk)
        asignacion = tomado["resumen_productos"][0]["preparador_actual"]
        self.assertEqual(asignacion["usuario_id"], self.admin.pk)

        with self.assertRaisesMessage(ConflictoPedido, self.admin.nombre_completo):
            self.pedidos.escanear(RegistrarPreparacionDTO(
                pedido_id, self.encargado.pk, "escaneo-ocupado", codigo="1234567890123",
            ))
        with self.assertRaisesMessage(ConflictoPedido, self.admin.nombre_completo):
            self.pedidos.contar(RegistrarPreparacionDTO(
                pedido_id, self.encargado.pk, "conteo-ocupado",
                producto_id=self.producto["id_producto"], presentacion_id=self.base["id_presentacion"], cantidad=1,
            ))

    def test_producto_liberado_puede_ser_continuado_por_otro_preparador(self):
        pedido = self.confirmar_con_dos_preparadores()
        pedido_id = pedido["id_pedido"]
        self.pedidos.contar(RegistrarPreparacionDTO(
            pedido_id, self.admin.pk, "conteo-admin", producto_id=self.producto["id_producto"],
            presentacion_id=self.base["id_presentacion"], cantidad=1,
        ))
        liberado = self.pedidos.liberar_producto(pedido_id, self.producto["id_producto"], self.admin.pk)
        self.assertIsNone(liberado["resumen_productos"][0]["preparador_actual"])

        continuado = self.pedidos.contar(RegistrarPreparacionDTO(
            pedido_id, self.encargado.pk, "conteo-encargado", producto_id=self.producto["id_producto"],
            presentacion_id=self.base["id_presentacion"], cantidad=1,
        ))
        self.assertEqual(
            continuado["resumen_productos"][0]["preparador_actual"]["usuario_id"],
            self.encargado.pk,
        )

    def test_asignacion_se_libera_automaticamente_al_completar_producto(self):
        pedido = self.confirmar_con_dos_preparadores(cantidad=2, presentacion=self.base)
        resultado = self.pedidos.contar(RegistrarPreparacionDTO(
            pedido["id_pedido"], self.admin.pk, "conteo-completo",
            producto_id=self.producto["id_producto"], presentacion_id=self.base["id_presentacion"], cantidad=2,
        ))
        self.assertEqual(resultado["resumen_productos"][0]["pendiente_base"], 0)
        self.assertIsNone(resultado["resumen_productos"][0]["preparador_actual"])

    def test_un_solo_preparador_no_necesita_tomar_producto(self):
        pedido = self.confirmar(1)
        resultado = self.pedidos.contar(RegistrarPreparacionDTO(
            pedido["id_pedido"], self.admin.pk, "conteo-solo",
            producto_id=self.producto["id_producto"], presentacion_id=self.base["id_presentacion"], cantidad=1,
        ))
        self.assertFalse(resultado["requiere_asignacion_productos"])
        self.assertIsNone(resultado["resumen_productos"][0]["preparador_actual"])

    def test_api_permite_tomar_y_liberar_producto(self):
        pedido = self.confirmar_con_dos_preparadores()
        url_tomar = f"/api/sales/pedidos/{pedido['id_pedido']}/productos/tomar/"
        url_liberar = f"/api/sales/pedidos/{pedido['id_pedido']}/productos/liberar/"
        datos = {"producto_id": self.producto["id_producto"]}

        tomado = self.client.post(url_tomar, datos, format="json", **self.auth(self.admin))
        self.assertEqual(tomado.status_code, 200)
        ocupado = self.client.post(url_tomar, datos, format="json", **self.auth(self.encargado))
        self.assertEqual(ocupado.status_code, 409)
        liberado = self.client.post(url_liberar, datos, format="json", **self.auth(self.admin))
        self.assertEqual(liberado.status_code, 200)
        self.assertIsNone(liberado.json()["resumen_productos"][0]["preparador_actual"])

    def test_opciones_para_crear_pedido_son_solo_del_administrador(self):
        denegada = self.client.get("/api/sales/pedidos/opciones/", **self.auth(self.encargado))
        permitida = self.client.get("/api/sales/pedidos/opciones/", **self.auth(self.admin))
        self.assertEqual(denegada.status_code, 403)
        self.assertEqual(permitida.status_code, 200)
        self.assertIn("productos", permitida.json())

    def test_consulta_codigo_muestra_identificacion_imagen_y_ubicacion_sin_datos_comerciales(self):
        zona = self.inventario.crear_ubicacion(UbicacionDTO("zona", 1, "Almacén principal"))
        estante = self.inventario.crear_ubicacion(UbicacionDTO(
            "estructura", 2, "Estante azul", padre_id=zona["id_ubicacion"],
        ))
        self.inventario.configurar(self.producto["id_producto"], 5, [estante["id_ubicacion"]])
        ModeloProductoFoto.objects.create(
            producto_id=self.producto["id_producto"], archivo_url="/media/productos/vincha.jpg",
            es_principal=True,
        )
        respuesta = self.client.get(
            "/api/sales/productos/consultar-codigo/", {"codigo": "IMP-E000001"},
            **self.auth(self.encargado),
        )
        self.assertEqual(respuesta.status_code, 200)
        datos = respuesta.json()
        self.assertEqual(datos["producto_nombre"], "Vincha lisa")
        self.assertEqual(datos["presentacion_nombre"], "Paquete")
        self.assertEqual(datos["equivalencia_base"], 12)
        self.assertEqual(datos["ubicaciones"][0]["referencia"], "Z01-E02")
        self.assertEqual(datos["imagen_url"], "/media/productos/vincha.jpg")
        self.assertNotIn("precio", datos)
        self.assertNotIn("stock", datos)
        por_codigo_empresa = self.client.get(
            "/api/sales/productos/consultar-codigo/",
            {"codigo": self.producto["codigo_interno"]},
            **self.auth(self.encargado),
        )
        self.assertEqual(por_codigo_empresa.status_code, 200)
        self.assertEqual(por_codigo_empresa.json()["producto_id"], self.producto["id_producto"])
        self.assertEqual(por_codigo_empresa.json()["presentacion_id"], self.base["id_presentacion"])
        self.assertEqual(por_codigo_empresa.json()["simbologia"], "interno")
