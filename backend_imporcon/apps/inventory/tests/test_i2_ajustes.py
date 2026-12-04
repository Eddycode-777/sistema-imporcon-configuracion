from datetime import timedelta
from decimal import Decimal

from django.utils import timezone
from apps.catalog.application.dtos import CategoriaDTO, ProductoDTO
from apps.catalog.application.p3_service import CatalogacionP3Service
from apps.catalog.infrastructure.p3_repository import RepositorioCatalogacionP3
from apps.catalog.infrastructure.inventory_gateway import AdaptadorInventarioCatalogo
from apps.catalog.infrastructure.repositories import RepositorioCatalogo, RelojCatalogoDjango, UnitOfWorkCatalogoDjango
from apps.catalog.tests.base import BaseCatalogoTest
from apps.inventory.application.dtos import AccionCasoDTO, AperturaDTO, AumentoInventarioDTO, CasoInventarioDTO, CorreccionInventarioDTO, FilaCorreccionDTO, FilaMovimientoDTO, IngresoRecepcionDTO
from apps.inventory.application.i2_services import AjustesInventarioService
from apps.inventory.application.services import InventarioService
from apps.inventory.domain.exceptions import ConflictoInventario
from apps.inventory.infrastructure.i2_repository import RepositorioAjustesInventario, UnitOfWorkAjustesInventarioDjango
from apps.inventory.infrastructure.models import ModeloAccionAjusteInventario, ModeloCasoInventario, ModeloMovimientoInventario, ModeloOperacionInventario
from apps.inventory.infrastructure.repositories import RepositorioInventario
from apps.sales.infrastructure.models import (
    ModeloDetallePedidoVenta,
    ModeloPedidoVenta,
    ModeloProductoPedidoVenta,
)
from apps.supply.infrastructure.models import ModeloAgenteCompra, ModeloContenedor, ModeloIncidenciaRecepcion, ModeloLineaPedido, ModeloPedido, ModeloRecepcionContenedor
from apps.security.infrastructure.audit_logger import RegistradorAuditoriaDual
from apps.security.infrastructure.models import ModeloAuditoriaAcceso


class TestAjustesInventarioI2(BaseCatalogoTest):
    def setUp(self):
        super().setUp()
        self.catalogo = RepositorioCatalogo()
        self.i1 = InventarioService(RepositorioInventario(), self.catalogo)
        self.i2 = AjustesInventarioService(RepositorioAjustesInventario(), self.catalogo)
        categoria = self.servicio.crear_categoria(CategoriaDTO("Ajustes"))
        self.producto = self.servicio.crear_producto(ProductoDTO("Globos metalizados", categoria["id_categoria"], "Pieza"))
        self.base = self.producto["presentacion_base"]
        self.apertura = self.i1.confirmar_apertura(AperturaDTO(self.producto["id_producto"], [FilaMovimientoDTO(self.base["id_presentacion"], 100)], False, "abrir-i2", self.admin.pk))

    def crear_caso(self, cantidad=None):
        return self.i2.crear_caso(CasoInventarioDTO(
            self.producto["id_producto"], "faltante", "Revisar diferencia encontrada.", self.admin.pk,
            self.base["id_presentacion"] if cantidad else None, cantidad, None,
            f"caso-prueba-{ModeloCasoInventario.objects.count() + 1}",
        ))

    def confirmar(self, caso_id, cantidad, clave="perdida-1"):
        return self.i2.confirmar_perdida(AccionCasoDTO(caso_id, self.base["id_presentacion"], cantidad, "Faltante verificado físicamente.", clave, self.admin.pk))

    def test_observacion_pendiente_y_cierre_no_modifican_stock(self):
        caso = self.crear_caso()
        self.assertEqual(self.i1.resumen(self.producto["id_producto"])["saldo_base"], 100)
        cerrado = self.i2.cerrar_sin_perdida(caso["id_caso"], "Se encontró en otra ubicación.", self.admin.pk)
        self.assertEqual(cerrado["estado"], "cerrado_sin_perdida")
        self.assertEqual(ModeloMovimientoInventario.objects.count(), 1)
        reabierto = self.i2.reabrir(caso["id_caso"], "Se requiere una segunda verificación.", self.admin.pk)
        self.assertEqual(reabierto["estado"], "pendiente")

    def test_reporte_de_caso_es_idempotente(self):
        dto = CasoInventarioDTO(
            self.producto["id_producto"], "dano", "Caja mojada durante descarga.",
            self.encargado.pk, self.base["id_presentacion"], 2, None, "reporte-unico",
        )
        primero = self.i2.crear_caso(dto)
        repetido = self.i2.crear_caso(dto)
        self.assertEqual(primero["id_caso"], repetido["id_caso"])
        self.assertEqual(ModeloCasoInventario.objects.filter(clave_idempotencia="reporte-unico").count(), 1)

    def test_faltante_descuenta_una_vez_y_rechaza_stock_insuficiente(self):
        caso = self.crear_caso(5)
        primera = self.confirmar(caso["id_caso"], 5)
        repetida = self.confirmar(caso["id_caso"], 5)
        self.assertEqual(primera["id_accion"], repetida["id_accion"])
        self.assertEqual(self.i1.resumen(self.producto["id_producto"])["saldo_base"], 95)
        otro = self.crear_caso(96)
        with self.assertRaises(ConflictoInventario):
            self.confirmar(otro["id_caso"], 96, "perdida-2")
        self.assertEqual(ModeloCasoInventario.objects.get(pk=otro["id_caso"]).estado, "pendiente")

    def test_perdida_no_puede_consumir_stock_reservado_para_pedidos(self):
        pedido = ModeloPedidoVenta.objects.create(
            codigo="PED-RESERVA-I2",
            estado="pendiente_preparacion",
            creado_por=self.admin,
            actualizado_por=self.admin,
        )
        producto_pedido = ModeloProductoPedidoVenta.objects.create(
            pedido=pedido, producto_id=self.producto["id_producto"],
        )
        ModeloDetallePedidoVenta.objects.create(
            producto_pedido=producto_pedido,
            presentacion_solicitada_id=self.base["id_presentacion"],
            cantidad_solicitada_original=90,
            cantidad_vigente=90,
            factor_base_snapshot=1,
            cantidad_base_reservada=90,
        )
        caso = self.crear_caso(11)

        with self.assertRaisesMessage(
            ConflictoInventario,
            "La pérdida dejaría 89 unidades base, pero 90 están reservadas en pedidos.",
        ):
            self.confirmar(caso["id_caso"], 11, "perdida-reservada")

        self.assertEqual(self.i1.resumen(self.producto["id_producto"])["saldo_base"], 100)
        self.assertEqual(ModeloCasoInventario.objects.get(pk=caso["id_caso"]).estado, "pendiente")
        self.assertFalse(ModeloAccionAjusteInventario.objects.filter(clave_idempotencia="perdida-reservada").exists())

    def test_recuperacion_parcial_y_anulacion_compensan_solo_el_neto(self):
        caso = self.crear_caso(10)
        self.confirmar(caso["id_caso"], 10)
        recuperacion = AccionCasoDTO(caso["id_caso"], self.base["id_presentacion"], 3, "Tres unidades aparecieron utilizables.", "recuperar-3", self.admin.pk)
        self.i2.recuperar(recuperacion)
        self.assertEqual(self.i2.detalle_caso(caso["id_caso"])["saldo_pendiente_base"], 7)
        with self.assertRaises(ConflictoInventario):
            self.i2.recuperar(AccionCasoDTO(caso["id_caso"], self.base["id_presentacion"], 8, "No debe superar el pendiente.", "recuperar-8", self.admin.pk))
        self.i2.anular(caso["id_caso"], "El faltante completo fue un error.", "anular-caso", self.admin.pk)
        self.assertEqual(self.i1.resumen(self.producto["id_producto"])["saldo_base"], 100)
        self.assertEqual(self.i2.detalle_caso(caso["id_caso"])["estado"], "anulado")

    def test_perdida_y_recuperacion_referencian_la_accion_sin_duplicar_movimientos(self):
        servicio = AjustesInventarioService(
            RepositorioAjustesInventario(), self.catalogo,
            UnitOfWorkAjustesInventarioDjango(), RegistradorAuditoriaDual(),
        )
        caso = servicio.crear_caso(CasoInventarioDTO(
            self.producto["id_producto"], "faltante", "Diferencia auditada.", self.admin.pk,
            self.base["id_presentacion"], 5, None, "caso-auditado",
        ))
        perdida_dto = AccionCasoDTO(
            caso["id_caso"], self.base["id_presentacion"], 5,
            "Faltante confirmado.", "perdida-auditada", self.admin.pk,
        )
        accion = servicio.confirmar_perdida(perdida_dto)
        servicio.confirmar_perdida(perdida_dto)
        recuperada = servicio.recuperar(AccionCasoDTO(
            caso["id_caso"], self.base["id_presentacion"], 2,
            "Unidades recuperadas.", "recuperacion-auditada", self.admin.pk,
        ))
        self.assertEqual(ModeloAuditoriaAcceso.objects.filter(
            tipo_evento="INVENTARIO_PERDIDA", objeto_id=str(accion["id_accion"]),
        ).count(), 1)
        evento = ModeloAuditoriaAcceso.objects.get(
            tipo_evento="INVENTARIO_RECUPERACION", objeto_id=str(recuperada["id_accion"]),
        )
        self.assertEqual(evento.contexto["caso_id"], caso["id_caso"])
        self.assertIsNone(evento.cambios)

    def test_correccion_de_apertura_suma_diferencia_sin_reemplazar_saldo(self):
        dto = CorreccionInventarioDTO(
            self.apertura["id_operacion"],
            [FilaCorreccionDTO(self.producto["id_producto"], self.base["id_presentacion"], 20, "entrada")],
            "La apertura correcta era 120, no 100.", "corregir-apertura", self.admin.pk,
        )
        accion = self.i2.corregir_registro(dto)
        self.assertEqual(self.i1.resumen(self.producto["id_producto"])["saldo_base"], 120)
        self.assertEqual(accion["operacion_origen_id"], self.apertura["id_operacion"])
        self.assertEqual(ModeloOperacionInventario.objects.filter(tipo="apertura").count(), 1)

    def test_aumento_manual_suma_stock_con_motivo_e_idempotencia(self):
        dto = AumentoInventarioDTO(
            self.producto["id_producto"],
            self.base["id_presentacion"],
            15,
            "Se encontraron unidades existentes sin registrar.",
            "aumento-manual-15",
            self.admin.pk,
        )
        primera = self.i2.registrar_aumento(dto)
        repetida = self.i2.registrar_aumento(dto)
        self.assertEqual(primera["id_accion"], repetida["id_accion"])
        self.assertEqual(self.i1.resumen(self.producto["id_producto"])["saldo_base"], 115)
        operacion = ModeloOperacionInventario.objects.get(tipo="ajuste_entrada")
        self.assertEqual(operacion.movimientos.get().direccion, "entrada")
        self.assertEqual(operacion.motivo, dto.explicacion)
        movimiento = self.i1.detalle(self.producto["id_producto"])["movimientos"][0]
        self.assertEqual(movimiento["motivo"], dto.explicacion)

    def test_aumento_manual_exige_apertura_confirmada(self):
        pendiente = self.servicio.crear_producto(
            ProductoDTO("Producto pendiente", self.producto["categoria_id"], "Pieza")
        )
        with self.assertRaises(ConflictoInventario):
            self.i2.registrar_aumento(AumentoInventarioDTO(
                pendiente["id_producto"],
                pendiente["presentacion_base"]["id_presentacion"],
                2,
                "Unidades encontradas durante el conteo.",
                "aumento-sin-apertura",
                self.admin.pk,
            ))

    def test_correccion_de_ingreso_recepcion_compensa_sin_modificar_el_original(self):
        ingreso = self.i1.registrar_ingreso(IngresoRecepcionDTO(
            self.producto["id_producto"],
            [FilaMovimientoDTO(self.base["id_presentacion"], 40)],
            "vinculo:99:recepcion:88", "ingreso-recepcion-corregible", self.admin.pk,
        ))
        dto = CorreccionInventarioDTO(
            ingreso["id_operacion"],
            [FilaCorreccionDTO(self.producto["id_producto"], self.base["id_presentacion"], 35, "salida")],
            "El ingreso correcto era 5, no 40.", "corregir-ingreso-recepcion", self.admin.pk,
        )

        primera = self.i2.corregir_registro(dto)
        repetida = self.i2.corregir_registro(dto)

        self.assertEqual(primera["id_accion"], repetida["id_accion"])
        self.assertEqual(primera["operacion_origen_id"], ingreso["id_operacion"])
        self.assertEqual(self.i1.resumen(self.producto["id_producto"])["saldo_base"], 105)
        original = ModeloOperacionInventario.objects.get(pk=ingreso["id_operacion"])
        self.assertEqual(original.tipo, "ingreso_recepcion")
        self.assertEqual(original.movimientos.get().cantidad_base, 40)

    def test_correccion_de_ingreso_recepcion_no_permite_stock_negativo(self):
        ingreso = self.i1.registrar_ingreso(IngresoRecepcionDTO(
            self.producto["id_producto"],
            [FilaMovimientoDTO(self.base["id_presentacion"], 10)],
            "vinculo:100:recepcion:88", "ingreso-recepcion-limite", self.admin.pk,
        ))
        dto = CorreccionInventarioDTO(
            ingreso["id_operacion"],
            [FilaCorreccionDTO(self.producto["id_producto"], self.base["id_presentacion"], 111, "salida")],
            "La diferencia no puede dejar saldo negativo.", "corregir-ingreso-negativo", self.admin.pk,
        )

        with self.assertRaises(ConflictoInventario):
            self.i2.corregir_registro(dto)
        self.assertFalse(ModeloAccionAjusteInventario.objects.filter(clave_idempotencia="corregir-ingreso-negativo").exists())

    def test_perdida_se_corrige_desde_el_caso_y_no_como_movimiento_general(self):
        caso = self.crear_caso(5)
        self.confirmar(caso["id_caso"], 5)
        perdida = ModeloOperacionInventario.objects.get(tipo="perdida")
        dto = CorreccionInventarioDTO(
            perdida.pk,
            [FilaCorreccionDTO(self.producto["id_producto"], self.base["id_presentacion"], 1, "entrada")],
            "Debe conservarse dentro del historial del caso.", "corregir-perdida-general", self.admin.pk,
        )

        with self.assertRaises(ConflictoInventario):
            self.i2.corregir_registro(dto)

    def test_correccion_multi_producto_es_atomica(self):
        segundo = self.servicio.crear_producto(ProductoDTO("Serpentinas", self.producto["categoria_id"], "Pieza"))
        base2 = segundo["presentacion_base"]
        self.i1.confirmar_apertura(AperturaDTO(segundo["id_producto"], [FilaMovimientoDTO(base2["id_presentacion"], 2)], False, "abrir-segundo", self.admin.pk))
        dto = CorreccionInventarioDTO(self.apertura["id_operacion"], [
            FilaCorreccionDTO(self.producto["id_producto"], self.base["id_presentacion"], 5, "entrada"),
            FilaCorreccionDTO(segundo["id_producto"], base2["id_presentacion"], 1, "entrada"),
        ], "Corrección de atribución entre productos.", "multi", self.admin.pk)
        with self.assertRaises(ConflictoInventario):
            self.i2.corregir_registro(dto)
        self.assertEqual(self.i1.resumen(self.producto["id_producto"])["saldo_base"], 100)
        self.assertFalse(ModeloAccionAjusteInventario.objects.filter(clave_idempotencia="multi").exists())

    def test_encargado_reporta_caso_pero_no_confirma_perdida(self):
        consulta = self.client.get("/api/inventory/casos/", **self.auth(self.encargado))
        registro = self.client.post("/api/inventory/casos/", {"producto_id": self.producto["id_producto"], "motivo": "dano", "explicacion": "Caja mojada.", "clave_idempotencia": "reporte-encargado"}, format="json", **self.auth(self.encargado))
        self.assertEqual(consulta.status_code, 200)
        self.assertEqual(registro.status_code, 201)
        confirmacion = self.client.post(
            f"/api/inventory/casos/{registro.data['id_caso']}/confirmar/",
            {
                "presentacion_id": self.base["id_presentacion"],
                "cantidad": 1,
                "explicacion": "Daño confirmado.",
                "clave_idempotencia": "encargado-no-confirma",
            },
            format="json",
            **self.auth(self.encargado),
        )
        self.assertEqual(confirmacion.status_code, 403)

    def test_auxiliar_no_accede_directamente_al_inventario(self):
        productos = self.client.get("/api/inventory/productos/", **self.auth(self.auxiliar))
        casos = self.client.get("/api/inventory/casos/", **self.auth(self.auxiliar))
        self.assertEqual(productos.status_code, 403)
        self.assertEqual(casos.status_code, 403)

    def test_solo_administrador_registra_aumento_manual(self):
        datos = {
            "presentacion_id": self.base["id_presentacion"],
            "cantidad": 3,
            "explicacion": "Unidades omitidas durante un conteo anterior.",
            "clave_idempotencia": "aumento-api-3",
        }
        prohibido = self.client.post(
            f"/api/inventory/productos/{self.producto['id_producto']}/aumentos/",
            datos, format="json", **self.auth(self.encargado),
        )
        permitido = self.client.post(
            f"/api/inventory/productos/{self.producto['id_producto']}/aumentos/",
            datos, format="json", **self.auth(),
        )
        self.assertEqual(prohibido.status_code, 403)
        self.assertEqual(permitido.status_code, 201)
        self.assertEqual(self.i1.resumen(self.producto["id_producto"])["saldo_base"], 103)

    def test_revision_heredada_se_concilia_por_diferencia_y_admite_revision_cero(self):
        p3 = CatalogacionP3Service(RepositorioCatalogacionP3(RelojCatalogoDjango()), self.catalogo, AdaptadorInventarioCatalogo(self.i1), UnitOfWorkCatalogoDjango())
        agente = ModeloAgenteCompra.objects.create(nombre="Agente I2")
        pedido = ModeloPedido.objects.create(numero_pedido="PED-I2-001", id_agente=agente, estado="confirmado")
        linea = ModeloLineaPedido.objects.create(id_pedido=pedido, descripcion_nueva="Globos", cantidad=Decimal("100"), codigo_item_excel="G-I2", estado_cumplimiento="embarcada", es_detalle_excel=True, estado_conciliacion="conciliada", unidad_texto="piezas")
        contenedor = ModeloContenedor.objects.create(id_pedido=pedido, codigo_contenedor="CONT-I2", numero_sello="S1", buque="Buque", puerto_origen="China", puerto_destino="Bolivia")
        recepcion = ModeloRecepcionContenedor.objects.create(id_contenedor=contenedor, estado="finalizada", cajas_contadas=1, fecha_finalizacion=timezone.now(), usuario_finalizacion=self.admin)
        p3.iniciar(linea.pk, False, self.admin.pk)
        catalogacion = p3.agregar_vinculo(linea.pk, self.producto["id_producto"], self.base["id_presentacion"], Decimal("100"), {"verificacion": "manual"}, self.admin.pk)
        p3.confirmar(linea.pk, True, "Conversión revisada", self.admin.pk)
        vinculo = catalogacion["vinculos"][0]
        ingreso = p3.confirmar_ingreso(vinculo["id_vinculo"], [{"presentacion_id": self.base["id_presentacion"], "cantidad": 100}], "", "ingreso-i2", self.admin.pk)
        incidencia = ModeloIncidenciaRecepcion.objects.create(id_recepcion=recepcion, id_linea=linea, tipo="danado", piezas_afectadas=10, piezas_recuperadas=0, usuario=self.admin)
        p3.distribuir_incidencia(vinculo["id_vinculo"], incidencia.pk, self.base["id_presentacion"], 10, 0, self.admin.pk)
        p3.confirmar(linea.pk, True, "Conversión de incidencia revisada", self.admin.pk)
        recepcion.fecha_finalizacion = timezone.now() + timedelta(minutes=1)
        recepcion.save(update_fields=["fecha_finalizacion"])
        pendiente = self.i2.detalle_conciliacion(ingreso["id_ingreso"])
        self.assertEqual(pendiente["diferencia_base"], -10)
        self.assertEqual(p3.marcas_pedido(pedido.pk)[linea.pk], "requiere_conciliacion")
        primera = self.i2.confirmar_conciliacion(ingreso["id_ingreso"], pendiente["revision_origen"], "Se descuentan diez dañados confirmados.", "conciliar-10", self.admin.pk)
        repetida = self.i2.confirmar_conciliacion(ingreso["id_ingreso"], pendiente["revision_origen"], "Se descuentan diez dañados confirmados.", "conciliar-10", self.admin.pk)
        self.assertEqual(primera["id_accion"], repetida["id_accion"])
        self.assertEqual(self.i1.resumen(self.producto["id_producto"])["saldo_base"], 190)
        self.assertEqual(p3.marcas_pedido(pedido.pk)[linea.pk], "stock_ingresado")
        recepcion.fecha_finalizacion = recepcion.fecha_finalizacion + timedelta(minutes=1)
        recepcion.save(update_fields=["fecha_finalizacion"])
        cero = self.i2.detalle_conciliacion(ingreso["id_ingreso"])
        movimientos = ModeloMovimientoInventario.objects.count()
        self.assertEqual(cero["diferencia_base"], 0)
        self.i2.confirmar_conciliacion(ingreso["id_ingreso"], cero["revision_origen"], "La segunda revisión no cambia cantidades.", "conciliar-cero", self.admin.pk)
        self.assertEqual(ModeloMovimientoInventario.objects.count(), movimientos)

    def test_vinculo_corregido_transfiere_stock_entre_productos_atomicamente(self):
        p3 = CatalogacionP3Service(RepositorioCatalogacionP3(RelojCatalogoDjango()), self.catalogo, AdaptadorInventarioCatalogo(self.i1), UnitOfWorkCatalogoDjango())
        segundo = self.servicio.crear_producto(ProductoDTO("Globos correctos", self.producto["categoria_id"], "Pieza"))
        base2 = segundo["presentacion_base"]
        self.i1.confirmar_apertura(AperturaDTO(segundo["id_producto"], [], True, "abrir-destino", self.admin.pk))
        agente = ModeloAgenteCompra.objects.create(nombre="Agente transferencia")
        pedido = ModeloPedido.objects.create(numero_pedido="PED-I2-TR", id_agente=agente, estado="confirmado")
        linea = ModeloLineaPedido.objects.create(id_pedido=pedido, descripcion_nueva="Globos correctos", cantidad=Decimal("20"), codigo_item_excel="G-TR", estado_cumplimiento="embarcada", es_detalle_excel=True, estado_conciliacion="conciliada", unidad_texto="piezas")
        contenedor = ModeloContenedor.objects.create(id_pedido=pedido, codigo_contenedor="CONT-I2-TR", numero_sello="S-TR", buque="Buque", puerto_origen="China", puerto_destino="Bolivia")
        recepcion = ModeloRecepcionContenedor.objects.create(id_contenedor=contenedor, estado="finalizada", cajas_contadas=1, fecha_finalizacion=timezone.now(), usuario_finalizacion=self.admin)
        p3.iniciar(linea.pk, False, self.admin.pk)
        catalogacion = p3.agregar_vinculo(linea.pk, self.producto["id_producto"], self.base["id_presentacion"], Decimal("20"), {"verificacion": "manual"}, self.admin.pk)
        p3.confirmar(linea.pk, True, "Vínculo inicial", self.admin.pk)
        vinculo = catalogacion["vinculos"][0]
        ingreso = p3.confirmar_ingreso(vinculo["id_vinculo"], [{"presentacion_id": self.base["id_presentacion"], "cantidad": 20}], "", "ingreso-transferencia", self.admin.pk)

        p3.actualizar_vinculo(vinculo["id_vinculo"], segundo["id_producto"], base2["id_presentacion"], Decimal("20"), {"verificacion": "corregida"}, "El ingreso correspondía al segundo producto.", self.admin.pk)
        p3.confirmar(linea.pk, True, "Vinculación corregida", self.admin.pk)
        pendiente = self.i2.detalle_conciliacion(ingreso["id_ingreso"])
        self.assertEqual(
            {(a["producto_id"], a["direccion"], a["cantidad_base"]) for a in pendiente["ajustes"]},
            {(self.producto["id_producto"], "salida", 20), (segundo["id_producto"], "entrada", 20)},
        )
        self.i2.confirmar_conciliacion(ingreso["id_ingreso"], pendiente["revision_origen"], "Se transfiere al producto correcto.", "conciliar-transferencia", self.admin.pk)
        self.assertEqual(self.i1.resumen(self.producto["id_producto"])["saldo_base"], 100)
        self.assertEqual(self.i1.resumen(segundo["id_producto"])["saldo_base"], 20)
        accion = ModeloAccionAjusteInventario.objects.get(clave_idempotencia="conciliar-transferencia")
        self.assertEqual(accion.operacion_inventario.movimientos.count(), 2)
        self.assertEqual(p3.marcas_pedido(pedido.pk)[linea.pk], "stock_ingresado")

    def test_ingreso_cero_recuperado_actualiza_marca_despues_de_conciliar(self):
        p3 = CatalogacionP3Service(RepositorioCatalogacionP3(RelojCatalogoDjango()), self.catalogo, AdaptadorInventarioCatalogo(self.i1), UnitOfWorkCatalogoDjango())
        agente = ModeloAgenteCompra.objects.create(nombre="Agente cero")
        pedido = ModeloPedido.objects.create(numero_pedido="PED-I2-CERO", id_agente=agente, estado="confirmado")
        linea = ModeloLineaPedido.objects.create(id_pedido=pedido, descripcion_nueva="Globos cero", cantidad=Decimal("5"), codigo_item_excel="G-CERO", estado_cumplimiento="embarcada", es_detalle_excel=True, estado_conciliacion="conciliada", unidad_texto="piezas")
        contenedor = ModeloContenedor.objects.create(id_pedido=pedido, codigo_contenedor="CONT-I2-CERO", numero_sello="S-CERO", buque="Buque", puerto_origen="China", puerto_destino="Bolivia")
        ModeloRecepcionContenedor.objects.create(id_contenedor=contenedor, estado="finalizada", cajas_contadas=1, fecha_finalizacion=timezone.now(), usuario_finalizacion=self.admin)
        p3.iniciar(linea.pk, False, self.admin.pk)
        catalogacion = p3.agregar_vinculo(linea.pk, self.producto["id_producto"], self.base["id_presentacion"], Decimal("0"), {"verificacion": "manual"}, self.admin.pk)
        p3.confirmar(linea.pk, True, "Ingreso inicialmente sin utilizables", self.admin.pk)
        vinculo = catalogacion["vinculos"][0]
        ingreso = p3.confirmar_ingreso(vinculo["id_vinculo"], [], "", "ingreso-cero", self.admin.pk)
        p3.actualizar_vinculo(vinculo["id_vinculo"], self.producto["id_producto"], self.base["id_presentacion"], Decimal("5"), {"verificacion": "corregida"}, "Se recuperaron cinco unidades.", self.admin.pk)
        p3.confirmar(linea.pk, True, "Cantidad utilizable corregida", self.admin.pk)
        pendiente = self.i2.detalle_conciliacion(ingreso["id_ingreso"])
        self.i2.confirmar_conciliacion(ingreso["id_ingreso"], pendiente["revision_origen"], "Se incorporan cinco unidades recuperadas.", "conciliar-cero-cinco", self.admin.pk)
        self.assertEqual(p3.marcas_pedido(pedido.pk)[linea.pk], "stock_ingresado")
