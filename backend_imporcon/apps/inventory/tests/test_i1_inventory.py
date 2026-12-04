from apps.catalog.application.dtos import CategoriaDTO, PresentacionDTO, ProductoDTO
from apps.catalog.infrastructure.models import ModeloCatalogacionLinea, ModeloVinculoCatalogoDetalle
from apps.catalog.infrastructure.repositories import RepositorioCatalogo
from apps.catalog.tests.base import BaseCatalogoTest
from apps.inventory.application.dtos import AperturaDTO, FilaMovimientoDTO, FilaSalidaDTO, SalidaVentaDTO, UbicacionDTO
from apps.inventory.application.services import InventarioService
from apps.inventory.domain.exceptions import ConflictoInventario, ErrorInventario
from apps.inventory.infrastructure.models import ModeloConfiguracionInventario, ModeloMovimientoInventario, ModeloOperacionInventario
from apps.inventory.infrastructure.repositories import RepositorioInventario
from apps.supply.infrastructure.models import ModeloAgenteCompra, ModeloLineaPedido, ModeloPedido, ModeloProveedor
from django.utils import timezone
from django.db import connection
from django.test.utils import CaptureQueriesContext


class TestInventarioI1(BaseCatalogoTest):
    def setUp(self):
        super().setUp();self.repo=RepositorioInventario();self.inventario=InventarioService(self.repo,RepositorioCatalogo())
        categoria=self.servicio.crear_categoria(CategoriaDTO("Inventario"))
        self.producto=self.servicio.crear_producto(ProductoDTO("Bolsas rojas",categoria["id_categoria"],"Bolsa"))
        self.base=self.producto["presentacion_base"]
        self.producto=self.servicio.crear_presentacion(self.producto["id_producto"],PresentacionDTO("Caja",self.base["id_presentacion"],100))
        self.caja=next(p for p in self.producto["presentaciones"] if p["nombre"]=="Caja")

    def abrir(self,cantidad=0,clave="apertura"):
        filas=[] if cantidad==0 else [FilaMovimientoDTO(self.base["id_presentacion"],cantidad)]
        return self.inventario.confirmar_apertura(AperturaDTO(self.producto["id_producto"],filas,cantidad==0,clave,self.admin.pk))

    def test_producto_pendiente_no_muestra_cero_confirmado(self):
        detalle=self.inventario.detalle(self.producto["id_producto"])
        self.assertFalse(detalle["apertura_confirmada"]);self.assertIsNone(detalle["saldo_base"])
        self.assertFalse(ModeloConfiguracionInventario.objects.filter(producto_id=self.producto["id_producto"]).exists())

    def test_listado_pagina_en_base_de_datos(self):
        for numero in range(3):
            self.servicio.crear_producto(ProductoDTO(f"Producto {numero}", self.producto["categoria_id"], "Unidad"))
        pagina = self.inventario.listar(pagina=1, tamano=2)
        self.assertEqual(len(pagina["resultados"]), 2)
        self.assertEqual(pagina["total"], 4)
        self.assertEqual(pagina["total_paginas"], 2)

    def test_listado_busca_por_codigo_empresarial(self):
        pagina = self.inventario.listar(texto=self.producto["codigo_interno"])
        self.assertEqual(pagina["total"], 1)
        self.assertEqual(
            pagina["resultados"][0]["codigo_interno"],
            self.producto["codigo_interno"],
        )

    def test_listado_no_genera_consultas_por_producto(self):
        for numero in range(5):
            self.servicio.crear_producto(ProductoDTO(f"Consulta {numero}", self.producto["categoria_id"], "Unidad"))
        with CaptureQueriesContext(connection) as consultas:
            pagina = self.inventario.listar(pagina=1, tamano=6)
        self.assertEqual(len(pagina["resultados"]), 6)
        self.assertLessEqual(len(consultas), 8)

    def test_listado_informa_ultimo_proveedor_usado_como_referencia(self):
        agente=ModeloAgenteCompra.objects.create(nombre="Agente de prueba")
        proveedor=ModeloProveedor.objects.create(codigo_tienda="T-101",nombre="Fiestas China")
        pedido=ModeloPedido.objects.create(numero_pedido="PED-PROVEEDOR-01",id_agente=agente)
        ModeloLineaPedido.objects.create(id_pedido=pedido,producto_id=self.producto["id_producto"],descripcion_nueva=self.producto["nombre"],id_proveedor=proveedor)

        producto=next(f for f in self.repo.listar_existencias() if f["producto_id"]==self.producto["id_producto"])

        self.assertEqual(producto["proveedor_referencia_id"],proveedor.pk)
        self.assertEqual(producto["proveedor_referencia_nombre"],"T-101 · Fiestas China")

    def test_listado_recupera_proveedor_de_producto_vinculado_en_catalogacion(self):
        agente=ModeloAgenteCompra.objects.create(nombre="Agente de catalogación")
        pedido=ModeloPedido.objects.create(numero_pedido="PED-CATALOGACION-01",id_agente=agente)
        linea=ModeloLineaPedido.objects.create(id_pedido=pedido,descripcion_nueva="Descripción importada",proveedor_texto="Mercado Yiwu")
        catalogacion=ModeloCatalogacionLinea.objects.create(
            linea_pedido=linea,
            estado="confirmada",
            responsable_confirmacion=self.admin,
            fecha_confirmacion=timezone.now(),
        )
        ModeloVinculoCatalogoDetalle.objects.create(catalogacion=catalogacion,presentacion_id=self.base["id_presentacion"],contexto_conversion={},creado_por=self.admin)

        producto=next(f for f in self.repo.listar_existencias() if f["producto_id"]==self.producto["id_producto"])

        self.assertIsNone(producto["proveedor_referencia_id"])
        self.assertEqual(producto["proveedor_referencia_nombre"],"Mercado Yiwu")

    def test_apertura_solo_admite_la_presentacion_base(self):
        with self.assertRaisesMessage(ErrorInventario, "presentación base"):
            self.inventario.confirmar_apertura(AperturaDTO(self.producto["id_producto"],[FilaMovimientoDTO(self.caja["id_presentacion"],2)],False,"apertura-caja",self.admin.pk))
        self.inventario.confirmar_apertura(AperturaDTO(self.producto["id_producto"],[FilaMovimientoDTO(self.base["id_presentacion"],215)],False,"apertura-215",self.admin.pk))
        detalle=self.inventario.detalle(self.producto["id_producto"])
        self.assertEqual(detalle["saldo_base"],215)
        movimiento=ModeloMovimientoInventario.objects.get(presentacion_id=self.base["id_presentacion"])
        self.assertEqual(movimiento.factor_base_aplicado,1);self.assertEqual(movimiento.cantidad_base,215)

    def test_apertura_cero_es_idempotente_y_unica(self):
        uno=self.abrir();dos=self.inventario.confirmar_apertura(AperturaDTO(self.producto["id_producto"],[],True,"apertura",self.admin.pk))
        self.assertEqual(uno["id_operacion"],dos["id_operacion"]);self.assertEqual(ModeloMovimientoInventario.objects.count(),0)
        with self.assertRaises(ConflictoInventario):self.inventario.confirmar_apertura(AperturaDTO(self.producto["id_producto"],[],True,"otra",self.admin.pk))

    def test_ubicaciones_y_minimo_no_generan_movimientos(self):
        zona=self.inventario.crear_ubicacion(UbicacionDTO("zona",1,"Galpón principal"))
        estructura=self.inventario.crear_ubicacion(UbicacionDTO("estructura",1,"Lado norte",padre_id=zona["id_ubicacion"]))
        posicion=self.inventario.crear_ubicacion(UbicacionDTO("posicion",1,"Nivel inferior",padre_id=estructura["id_ubicacion"]))
        self.assertEqual((zona["codigo"],zona["nombre"]),("Z01","Almacén 1"))
        self.assertEqual((estructura["codigo"],estructura["nombre"]),("E01","Estante 1"))
        self.assertEqual((posicion["codigo"],posicion["nombre"]),("P01","Nivel 1"))
        with self.assertRaises(ErrorInventario):self.inventario.configurar(self.producto["id_producto"],10,[estructura["id_ubicacion"],posicion["id_ubicacion"]])
        detalle=self.inventario.configurar(self.producto["id_producto"],10,[posicion["id_ubicacion"]])
        self.assertEqual(detalle["stock_minimo_base"],10);self.assertEqual(detalle["ubicaciones"][0]["referencia"],"Z01-E01-P01");self.assertEqual(ModeloMovimientoInventario.objects.count(),0)

    def test_salida_multi_producto_es_atomica_y_no_deja_stock_negativo(self):
        categoria_id=self.producto["categoria_id"]
        segundo=self.servicio.crear_producto(ProductoDTO("Bolsas azules",categoria_id,"Bolsa"));base2=segundo["presentacion_base"]
        self.abrir(10);self.inventario.confirmar_apertura(AperturaDTO(segundo["id_producto"],[FilaMovimientoDTO(base2["id_presentacion"],5)],False,"abrir-2",self.admin.pk))
        with self.assertRaises(ConflictoInventario):self.inventario.registrar_salida_venta(SalidaVentaDTO([FilaSalidaDTO(self.producto["id_producto"],self.base["id_presentacion"],3),FilaSalidaDTO(segundo["id_producto"],base2["id_presentacion"],6)],"venta:1","venta-clave-1",self.admin.pk))
        self.assertEqual(ModeloOperacionInventario.objects.filter(tipo="salida_venta").count(),0)
        dto=SalidaVentaDTO([FilaSalidaDTO(self.producto["id_producto"],self.base["id_presentacion"],3),FilaSalidaDTO(segundo["id_producto"],base2["id_presentacion"],4)],"venta:1","venta-clave-2",self.admin.pk)
        uno=self.inventario.registrar_salida_venta(dto);dos=self.inventario.registrar_salida_venta(SalidaVentaDTO(dto.filas,"venta:1","otra-clave",self.admin.pk))
        self.assertEqual(uno["id_operacion"],dos["id_operacion"]);self.assertEqual(self.inventario.resumen(self.producto["id_producto"])["saldo_base"],7);self.assertEqual(self.inventario.resumen(segundo["id_producto"])["saldo_base"],1)

    def test_api_permite_consulta_y_restringe_escritura_al_encargado(self):
        consulta=self.client.get("/api/inventory/productos/",**self.auth(self.encargado))
        apertura=self.client.post(f"/api/inventory/productos/{self.producto['id_producto']}/apertura/",{"filas":[],"confirma_cero":True,"clave_idempotencia":"api"},format="json",**self.auth(self.encargado))
        ubicacion=self.client.post("/api/inventory/ubicaciones/",{"tipo":"zona","numero":1},format="json",**self.auth(self.encargado))
        self.assertEqual(consulta.status_code,200);self.assertEqual(apertura.status_code,403);self.assertEqual(ubicacion.status_code,403)
