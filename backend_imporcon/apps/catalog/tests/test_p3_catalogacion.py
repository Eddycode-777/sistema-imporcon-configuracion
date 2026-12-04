from datetime import date, timedelta
from decimal import Decimal

from django.utils import timezone

from apps.catalog.application.dtos import CategoriaDTO, ProductoDTO
from apps.catalog.application.p3_service import CatalogacionP3Service
from apps.catalog.domain.exceptions import ConflictoCatalogoError, ReglaCatalogoError
from apps.catalog.infrastructure.models import ModeloVinculoCatalogoDetalle
from apps.catalog.infrastructure.p3_repository import RepositorioCatalogacionP3
from apps.catalog.infrastructure.inventory_gateway import AdaptadorInventarioCatalogo
from apps.catalog.infrastructure.repositories import RepositorioCatalogo, RelojCatalogoDjango, UnitOfWorkCatalogoDjango
from apps.catalog.tests.base import BaseCatalogoTest
from apps.inventory.application.dtos import AperturaDTO, FilaMovimientoDTO
from apps.inventory.application.services import InventarioService
from apps.inventory.infrastructure.models import ModeloMovimientoInventario, ModeloOperacionInventario
from apps.inventory.infrastructure.repositories import RepositorioInventario
from apps.supply.infrastructure.models import ModeloAgenteCompra, ModeloContenedor, ModeloIncidenciaRecepcion, ModeloLineaPedido, ModeloPedido, ModeloRecepcionContenedor


class TestP3CatalogacionIngreso(BaseCatalogoTest):
    def setUp(self):
        super().setUp();self.repo_catalogo=RepositorioCatalogo();self.inventario=InventarioService(RepositorioInventario(),self.repo_catalogo);self.p3=CatalogacionP3Service(RepositorioCatalogacionP3(RelojCatalogoDjango()),self.repo_catalogo,AdaptadorInventarioCatalogo(self.inventario),UnitOfWorkCatalogoDjango())
        categoria=self.servicio.crear_categoria(CategoriaDTO("Importados"));self.producto=self.servicio.crear_producto(ProductoDTO("Vaso rojo",categoria["id_categoria"],"Pieza"));self.base=self.producto["presentacion_base"]
        agente=ModeloAgenteCompra.objects.create(nombre="Agente China");self.pedido=ModeloPedido.objects.create(numero_pedido="PED-P3-001",id_agente=agente,estado="confirmado")
        self.linea=ModeloLineaPedido.objects.create(id_pedido=self.pedido,descripcion_nueva="Vasos rojos",cantidad=Decimal("100"),codigo_item_excel="VR-1",estado_cumplimiento="embarcada",es_detalle_excel=True,estado_conciliacion="conciliada",unidad_texto="piezas")
        contenedor=ModeloContenedor.objects.create(id_pedido=self.pedido,codigo_contenedor="CONT-P3",numero_sello="S1",buque="Buque",puerto_origen="China",puerto_destino="Bolivia")
        self.recepcion=ModeloRecepcionContenedor.objects.create(id_contenedor=contenedor,estado="finalizada",cajas_contadas=1,fecha_finalizacion=timezone.now(),usuario_finalizacion=self.admin)

    def catalogar(self):
        self.p3.iniciar(self.linea.pk,False,self.admin.pk);cat=self.p3.agregar_vinculo(self.linea.pk,self.producto["id_producto"],self.base["id_presentacion"],Decimal("100"),{"unidad_original":"piezas","verificacion":"manual"},self.admin.pk);self.p3.confirmar(self.linea.pk,True,"Conversión revisada",self.admin.pk);return cat["vinculos"][0]

    def test_catalogar_no_modifica_linea_ni_stock(self):
        original=self.linea.producto_id;v=self.catalogar();self.linea.refresh_from_db()
        self.assertEqual(self.linea.producto_id,original);self.assertEqual(ModeloMovimientoInventario.objects.count(),0);self.assertEqual(self.p3.marcas_pedido(self.pedido.pk)[self.linea.pk],"pendiente_ingreso")

    def test_listado_de_pedidos_sin_filtro_usa_una_consulta(self):
        with self.assertNumQueries(1):
            pedidos = self.p3.listar_pedidos()

        self.assertEqual(pedidos[0]["id_pedido"], self.pedido.pk)
        self.assertEqual(pedidos[0]["total_detalles"], 1)

    def test_100_menos_20_mas_5_ingresa_85_una_vez(self):
        v=self.catalogar();inc=ModeloIncidenciaRecepcion.objects.create(id_recepcion=self.recepcion,id_linea=self.linea,tipo="danado",piezas_afectadas=20,piezas_recuperadas=5,usuario=self.admin)
        self.p3.distribuir_incidencia(v["id_vinculo"],inc.pk,self.base["id_presentacion"],20,5,self.admin.pk)
        self.p3.confirmar(self.linea.pk,True,"Conversión de incidencia revisada",self.admin.pk)
        self.inventario.confirmar_apertura(AperturaDTO(self.producto["id_producto"],[],True,"apertura-p3",self.admin.pk))
        revision=self.p3.revisar_ingreso(v["id_vinculo"]);self.assertEqual(revision["cantidad_utilizable_base"],"85.000")
        uno=self.p3.confirmar_ingreso(v["id_vinculo"],[{"presentacion_id":self.base["id_presentacion"],"cantidad":85}],"","ingreso-p3",self.admin.pk)
        dos=self.p3.confirmar_ingreso(v["id_vinculo"],[{"presentacion_id":self.base["id_presentacion"],"cantidad":85}],"","otro-reintento",self.admin.pk)
        self.assertEqual(uno["id_ingreso"],dos["id_ingreso"]);self.assertEqual(ModeloOperacionInventario.objects.filter(tipo="ingreso_recepcion").count(),1);self.assertEqual(ModeloMovimientoInventario.objects.filter(operacion__tipo="ingreso_recepcion").get().cantidad_base,85)

    def test_no_ingresa_sin_recepcion_finalizada(self):
        v=self.catalogar();self.recepcion.estado="en_proceso";self.recepcion.save(update_fields=["estado"])
        with self.assertRaises(ReglaCatalogoError):self.p3.revisar_ingreso(v["id_vinculo"])

    def test_rechaza_cantidad_fraccionaria_antes_de_crear_movimientos(self):
        vinculo=self.catalogar()
        self.inventario.confirmar_apertura(AperturaDTO(
            self.producto["id_producto"],[],True,"apertura-fraccion",self.admin.pk
        ))

        with self.assertRaisesMessage(ReglaCatalogoError,"entero positivo"):
            self.p3.confirmar_ingreso(
                vinculo["id_vinculo"],
                [{"presentacion_id":self.base["id_presentacion"],"cantidad":Decimal("99.5")}],
                "",
                "ingreso-fraccionario",
                self.admin.pk,
            )

        self.assertFalse(ModeloOperacionInventario.objects.filter(
            tipo="ingreso_recepcion"
        ).exists())

    def test_historial_de_compras_usa_recepciones_confirmadas_y_es_solo_administracion(self):
        self.linea.precio_unitario_rmb=Decimal("2.5000")
        self.linea.precio_fob_usd=Decimal("0.3500")
        self.linea.save(update_fields=["precio_unitario_rmb","precio_fob_usd"])
        vinculo=self.catalogar()
        self.inventario.confirmar_apertura(AperturaDTO(self.producto["id_producto"],[],True,"apertura-compras",self.admin.pk))
        self.p3.confirmar_ingreso(vinculo["id_vinculo"],[{"presentacion_id":self.base["id_presentacion"],"cantidad":100}],"","ingreso-compras",self.admin.pk)

        pedido_nuevo=ModeloPedido.objects.create(numero_pedido="PED-P3-002",id_agente=self.pedido.id_agente,estado="confirmado")
        linea_nueva=ModeloLineaPedido.objects.create(id_pedido=pedido_nuevo,descripcion_nueva="Vasos rojos segunda compra",cantidad=Decimal("50"),precio_unitario_rmb=Decimal("3.1000"),precio_fob_usd=Decimal("0.4200"),codigo_item_excel="VR-2",estado_cumplimiento="embarcada",es_detalle_excel=True,estado_conciliacion="conciliada",unidad_texto="piezas")
        contenedor_nuevo=ModeloContenedor.objects.create(id_pedido=pedido_nuevo,codigo_contenedor="CONT-P3-2",numero_sello="S2",buque="Buque 2",puerto_origen="China",puerto_destino="Bolivia")
        ModeloRecepcionContenedor.objects.create(id_contenedor=contenedor_nuevo,estado="finalizada",cajas_contadas=1,fecha_finalizacion=self.recepcion.fecha_finalizacion+timedelta(days=10),usuario_finalizacion=self.admin)
        self.p3.iniciar(linea_nueva.pk,False,self.admin.pk)
        catalogacion_nueva=self.p3.agregar_vinculo(linea_nueva.pk,self.producto["id_producto"],self.base["id_presentacion"],Decimal("50"),{"unidad_original":"piezas","verificacion":"manual"},self.admin.pk)
        self.p3.confirmar(linea_nueva.pk,True,"Conversión revisada",self.admin.pk)
        vinculo_nuevo=catalogacion_nueva["vinculos"][0]
        self.p3.confirmar_ingreso(vinculo_nuevo["id_vinculo"],[{"presentacion_id":self.base["id_presentacion"],"cantidad":50}],"","ingreso-compras-2",self.admin.pk)

        url=f"/api/inventory/productos/{self.producto['id_producto']}/compras/"
        respuesta=self.client.get(url,**self.auth())
        denegada=self.client.get(url,**self.auth(self.encargado))

        self.assertEqual(respuesta.status_code,200)
        self.assertEqual(denegada.status_code,403)
        compras=respuesta.json()["compras"]
        self.assertEqual([c["numero_pedido"] for c in compras],[pedido_nuevo.numero_pedido,self.pedido.numero_pedido])
        self.assertEqual(Decimal(str(compras[0]["cantidad_ingresada_base"])),Decimal("50"))
        self.assertEqual(Decimal(str(compras[0]["precio_unitario_rmb"])),Decimal("3.1"))
        self.assertEqual(Decimal(str(compras[1]["precio_unitario_rmb"])),Decimal("2.5"))
        self.assertEqual(Decimal(str(compras[1]["precio_fob_usd"])),Decimal("0.35"))
        self.assertIsNotNone(compras[0]["fecha_recepcion"])

    def test_exige_redistribuir_si_recepcion_corrige_la_incidencia(self):
        v=self.catalogar()
        inc=ModeloIncidenciaRecepcion.objects.create(id_recepcion=self.recepcion,id_linea=self.linea,tipo="danado",piezas_afectadas=20,piezas_recuperadas=5,usuario=self.admin)
        self.p3.distribuir_incidencia(v["id_vinculo"],inc.pk,self.base["id_presentacion"],20,5,self.admin.pk)
        self.p3.confirmar(self.linea.pk,True,"Conversión de incidencia revisada",self.admin.pk)
        inc.piezas_afectadas=10;inc.piezas_recuperadas=2;inc.save(update_fields=["piezas_afectadas","piezas_recuperadas"])
        with self.assertRaisesMessage(ReglaCatalogoError,"Redistribuya la incidencia"):
            self.p3.revisar_ingreso(v["id_vinculo"])

    def test_reintento_de_ingreso_con_datos_distintos_es_conflicto(self):
        v=self.catalogar()
        self.inventario.confirmar_apertura(AperturaDTO(self.producto["id_producto"],[],True,"apertura-idempotencia",self.admin.pk))
        filas=[{"presentacion_id":self.base["id_presentacion"],"cantidad":100}]
        self.p3.confirmar_ingreso(v["id_vinculo"],filas,"","clave-ingreso",self.admin.pk)
        with self.assertRaises(ConflictoCatalogoError):
            self.p3.confirmar_ingreso(v["id_vinculo"],[{"presentacion_id":self.base["id_presentacion"],"cantidad":99}],"","clave-ingreso",self.admin.pk)

    def test_encargado_no_confirma_por_api(self):
        respuesta=self.client.post(f"/api/catalog/desde-pedido/lineas/{self.linea.pk}/",{"requiere_desglose":False},format="json",**self.auth(self.encargado));self.assertEqual(respuesta.status_code,403)

    def test_identificacion_pcs_usa_base_y_aplica_dano_automaticamente(self):
        self.linea.unidad_texto = "PCS"
        self.linea.cantidad = Decimal("400")
        self.linea.save(update_fields=["unidad_texto", "cantidad"])
        ModeloIncidenciaRecepcion.objects.create(
            id_recepcion=self.recepcion,
            id_linea=self.linea,
            tipo="danado",
            piezas_afectadas=Decimal("100"),
            piezas_recuperadas=Decimal("50"),
            usuario=self.admin,
        )

        catalogacion = self.p3.identificar_producto_pcs(
            self.linea.pk,
            self.producto["id_producto"],
            "Identificacion directa PCS a pieza",
            self.admin.pk,
        )

        self.assertEqual(catalogacion["estado"], "confirmada")
        vinculo = catalogacion["vinculos"][0]
        self.assertEqual(vinculo["presentacion_id"], self.base["id_presentacion"])
        self.assertEqual(vinculo["cantidad_referencia_base"], "400.000")
        revision = self.p3.revisar_ingreso(vinculo["id_vinculo"])
        self.assertEqual(revision["perdida_neta_base"], "50.000")
        self.assertEqual(revision["cantidad_utilizable_base"], "350.000")

    def test_api_identifica_sin_pedir_presentacion_ni_cantidad(self):
        self.linea.unidad_texto = "PCS"
        self.linea.save(update_fields=["unidad_texto"])

        respuesta = self.client.post(
            f"/api/catalog/desde-pedido/lineas/{self.linea.pk}/vinculos/",
            {
                "producto_id": self.producto["id_producto"],
                "observacion": "Identificacion revisada",
            },
            format="json",
            **self.auth(),
        )

        self.assertEqual(respuesta.status_code, 201, respuesta.json())
        self.assertEqual(respuesta.json()["estado"], "confirmada")
        self.assertEqual(
            respuesta.json()["vinculos"][0]["presentacion_id"],
            self.base["id_presentacion"],
        )

    def test_bandeja_solo_muestra_pedidos_confirmados(self):
        borrador = ModeloPedido.objects.create(
            numero_pedido="PED-P3-BORRADOR",
            id_agente=self.pedido.id_agente,
            estado="borrador",
        )
        ModeloLineaPedido.objects.create(
            id_pedido=borrador,
            descripcion_nueva="No disponible para catalogar",
            cantidad=Decimal("10"),
            estado_cumplimiento="embarcada",
            es_detalle_excel=True,
            estado_conciliacion="conciliada",
            unidad_texto="PCS",
        )

        ids = {pedido["id_pedido"] for pedido in self.p3.listar_pedidos()}

        self.assertIn(self.pedido.pk, ids)
        self.assertNotIn(borrador.pk, ids)

    def test_bandejas_separan_catalogacion_e_ingreso(self):
        por_catalogar = self.p3.listar_pedidos(marca="por_catalogar")
        self.assertEqual(por_catalogar[0]["total_detalles"], 1)
        self.assertEqual(
            self.p3.detalle_pedido(
                self.pedido.pk, marca="por_catalogar"
            )["detalles"][0]["id_linea"],
            self.linea.pk,
        )

        self.catalogar()

        self.assertEqual(self.p3.listar_pedidos(marca="por_catalogar"), [])
        pendientes = self.p3.listar_pedidos(marca="pendiente_ingreso")
        self.assertEqual(pendientes[0]["id_pedido"], self.pedido.pk)
        self.assertEqual(pendientes[0]["total_detalles"], 1)

        respuesta = self.client.get(
            "/api/catalog/desde-pedido/pedidos/?marca=pendiente_ingreso",
            **self.auth(),
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json()["pedidos"][0]["id_pedido"], self.pedido.pk)

        ingresos = self.p3.listar_ingresos_pendientes(
            self.producto["id_producto"]
        )
        self.assertEqual(len(ingresos), 1)
        self.assertEqual(ingresos[0]["numero_pedido"], self.pedido.numero_pedido)
        self.assertEqual(ingresos[0]["id_linea"], self.linea.pk)

        respuesta_ingresos = self.client.get(
            f"/api/catalog/desde-pedido/ingresos-pendientes/?producto_id={self.producto['id_producto']}",
            **self.auth(),
        )
        self.assertEqual(respuesta_ingresos.status_code, 200)
        self.assertEqual(len(respuesta_ingresos.json()["ingresos"]), 1)

        existencias = self.inventario.listar(con_ingresos_pendientes=True)
        self.assertEqual(existencias["total"], 1)
        self.assertEqual(existencias["resultados"][0]["ingresos_pendientes"], 1)

    def test_desde_pedido_exige_recepcion_finalizada(self):
        self.linea.unidad_texto = "PCS"
        self.linea.save(update_fields=["unidad_texto"])
        self.recepcion.estado = "en_proceso"
        self.recepcion.fecha_finalizacion = None
        self.recepcion.save(update_fields=["estado", "fecha_finalizacion"])

        self.assertEqual(self.p3.listar_pedidos(marca="por_catalogar"), [])
        self.assertEqual(
            self.p3.detalle_pedido(
                self.pedido.pk, marca="por_catalogar"
            )["detalles"],
            [],
        )
        with self.assertRaisesMessage(
            ReglaCatalogoError, "Finalice la recepción"
        ):
            self.p3.identificar_producto_pcs(
                self.linea.pk,
                self.producto["id_producto"],
                "Intento anticipado",
                self.admin.pk,
            )

    def test_revision_muestra_saldo_actual_y_resultante(self):
        self.linea.unidad_texto = "PCS"
        self.linea.cantidad = Decimal("450")
        self.linea.save(update_fields=["unidad_texto", "cantidad"])
        catalogacion = self.p3.identificar_producto_pcs(
            self.linea.pk,
            self.producto["id_producto"],
            "Producto registrado",
            self.admin.pk,
        )
        vinculo = catalogacion["vinculos"][0]
        self.inventario.confirmar_apertura(
            AperturaDTO(
                self.producto["id_producto"],
                [FilaMovimientoDTO(self.base["id_presentacion"], 20)],
                False,
                "apertura-20",
                self.admin.pk,
            )
        )

        revision = self.p3.revisar_ingreso(vinculo["id_vinculo"])

        self.assertEqual(revision["saldo_actual_base"], "20")
        self.assertEqual(revision["cantidad_utilizable_base"], "450.000")
        self.assertEqual(revision["saldo_resultante_base"], "470.000")
        self.p3.confirmar_ingreso(
            vinculo["id_vinculo"],
            [{"presentacion_id": self.base["id_presentacion"], "cantidad": 450}],
            "",
            "ingreso-450",
            self.admin.pk,
        )
        self.assertEqual(
            self.inventario.resumen(self.producto["id_producto"])["saldo_base"],
            470,
        )

    def test_no_entregada_no_admite_identificacion(self):
        self.linea.unidad_texto = "PCS"
        self.linea.estado_cumplimiento = "no_entregada"
        self.linea.save(update_fields=["unidad_texto", "estado_cumplimiento"])

        with self.assertRaisesMessage(
            ReglaCatalogoError, "no fue embarcada"
        ):
            self.p3.identificar_producto_pcs(
                self.linea.pk,
                self.producto["id_producto"],
                "No debe guardarse",
                self.admin.pk,
            )

        detalle = self.p3.detalle_linea(self.linea.pk)
        self.assertEqual(detalle["marca_catalogo"], "no_corresponde_ingreso")
        self.assertIsNone(detalle["catalogacion"])

    def test_api_rechaza_identificacion_de_linea_en_bodega(self):
        self.linea.unidad_texto = "PCS"
        self.linea.estado_cumplimiento = "en_bodega"
        self.linea.save(update_fields=["unidad_texto", "estado_cumplimiento"])

        respuesta = self.client.post(
            f"/api/catalog/desde-pedido/lineas/{self.linea.pk}/vinculos/",
            {"producto_id": self.producto["id_producto"]},
            format="json",
            **self.auth(),
        )

        self.assertEqual(respuesta.status_code, 422, respuesta.json())
        self.assertIn("no fue embarcada", str(respuesta.json()))

    def test_corrige_referencia_pcs_historica_y_deja_conciliacion(self):
        self.linea.unidad_texto = "PCS"
        self.linea.save(update_fields=["unidad_texto"])
        catalogacion = self.p3.identificar_producto_pcs(
            self.linea.pk,
            self.producto["id_producto"],
            "Identificacion inicial",
            self.admin.pk,
        )
        vinculo = catalogacion["vinculos"][0]
        self.inventario.confirmar_apertura(
            AperturaDTO(
                self.producto["id_producto"], [], True,
                "apertura-referencia-historica", self.admin.pk,
            )
        )
        self.p3.confirmar_ingreso(
            vinculo["id_vinculo"],
            [{"presentacion_id": self.base["id_presentacion"], "cantidad": 100}],
            "", "ingreso-referencia-historica", self.admin.pk,
        )
        ModeloVinculoCatalogoDetalle.objects.filter(
            pk=vinculo["id_vinculo"]
        ).update(cantidad_referencia_base=Decimal("100000"))

        corregida = self.p3.corregir_identificacion_pcs(
            vinculo["id_vinculo"],
            self.producto["id_producto"],
            "Aplicar la regla vigente PCS igual a base",
            "Referencia historica corregida",
            self.admin.pk,
        )

        self.assertEqual(
            corregida["vinculos"][0]["cantidad_referencia_base"], "100.000"
        )
        self.assertTrue(corregida["vinculos"][0]["tiene_ingreso"])
        self.assertEqual(
            self.p3.marcas_pedido(self.pedido.pk)[self.linea.pk],
            "requiere_conciliacion",
        )
