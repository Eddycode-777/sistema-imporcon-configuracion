from datetime import timedelta
from decimal import Decimal
from io import BytesIO

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from openpyxl import load_workbook

from apps.catalog.infrastructure.models import ModeloCategoria, ModeloPresentacion, ModeloProducto
from apps.catalog.tests.base import BaseCatalogoTest
from apps.clients.infrastructure.models import ModeloCliente
from apps.inventory.infrastructure.models import ModeloConfiguracionInventario, ModeloMovimientoInventario, ModeloOperacionInventario
from apps.sales.infrastructure.models import ModeloCuotaPlanPago, ModeloDetalleVenta, ModeloPlanPago, ModeloVenta
from apps.supply.infrastructure.models import ModeloAgenteCompra, ModeloContenedor, ModeloIncidenciaRecepcion, ModeloLineaPedido, ModeloPedido, ModeloRecepcionContenedor


class TestReportesAPI(BaseCatalogoTest):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.categoria = ModeloCategoria.objects.create(nombre="Fiestas")
        cls.producto = ModeloProducto.objects.create(codigo_interno="IMP-P-REPORT", nombre="Globo metalizado", categoria=cls.categoria)
        cls.presentacion = ModeloPresentacion.objects.create(producto=cls.producto, nombre="Pieza")
        cls.cliente = ModeloCliente.objects.create(
            nombre_completo="Cliente Reportes", ci="9988", ci_normalizada="9988",
            clasificacion_id="fijo", estado_credito="habilitado",
            creado_por=cls.admin, actualizado_por=cls.admin,
        )
        cls.operacion = ModeloOperacionInventario.objects.create(
            tipo="apertura", origen="inventario", referencia_origen="producto:reportes",
            clave_idempotencia="reportes-apertura", huella_solicitud="a" * 64,
            responsable=cls.admin,
        )
        ModeloConfiguracionInventario.objects.create(
            producto=cls.producto, stock_minimo_base=20, operacion_apertura=cls.operacion,
        )
        ModeloMovimientoInventario.objects.create(
            operacion=cls.operacion, producto=cls.producto, presentacion=cls.presentacion,
            direccion="entrada", cantidad_presentacion=15, factor_base_aplicado=1,
            cantidad_base=15, referencia_detalle_origen="apertura",
        )
        ahora = timezone.now().replace(microsecond=0)
        cls.venta = ModeloVenta.objects.create(
            codigo="NV-REP-0001", cliente=cls.cliente, estado="confirmada",
            condicion_pago="credito", descuento_habitual_snapshot=Decimal("20.00"),
            descuento_aplicado=Decimal("20.00"), subtotal_bruto=Decimal("125.00"),
            monto_descuento=Decimal("25.00"), total_neto=Decimal("100.00"),
            identidad_verificada=True, verificada_por=cls.admin, fecha_verificacion=ahora,
            confirmada_por=cls.admin, fecha_confirmacion=ahora,
            clave_idempotencia="reporte-venta", huella_solicitud="b" * 64,
        )
        ModeloDetalleVenta.objects.create(
            venta=cls.venta, presentacion=cls.presentacion,
            descripcion_snapshot=cls.producto.nombre, presentacion_snapshot="Pieza",
            factor_snapshot=1, precio_base_snapshot=Decimal("12.50"),
            cantidad_presentacion=10, cantidad_base=10,
            precio_presentacion=Decimal("12.50"), subtotal_bruto=Decimal("125.00"),
            monto_descuento=Decimal("25.00"), subtotal_neto=Decimal("100.00"),
        )
        cls.plan = ModeloPlanPago.objects.create(
            venta=cls.venta, frecuencia="mensual", numero_cuotas=1,
            fecha_primera_cuota=timezone.localdate() - timedelta(days=1),
            tasa_interes_mensual=Decimal("0.00"), capital_financiado=Decimal("100.00"),
            pagado_previo=Decimal("0.00"), interes_total=Decimal("0.00"),
            total_plan=Decimal("100.00"), creado_por=cls.admin,
        )
        ModeloCuotaPlanPago.objects.create(
            plan=cls.plan, numero=1, fecha_vencimiento=timezone.localdate() - timedelta(days=1),
            monto_capital=Decimal("100.00"), monto_interes=Decimal("0.00"),
            monto_total=Decimal("100.00"),
        )
        agente = ModeloAgenteCompra.objects.create(nombre="Agente Reportes")
        cls.pedido = ModeloPedido.objects.create(
            numero_pedido="PED-REP-0001", id_agente=agente, estado="confirmado",
            nota_destino="Temporada alta",
        )
        cls.linea = ModeloLineaPedido.objects.create(
            id_pedido=cls.pedido, producto_id=cls.producto.pk,
            descripcion_nueva=cls.producto.nombre, cantidad=Decimal("10.000"),
            cantidad_pedida=Decimal("10.000"), precio_unitario_rmb=Decimal("2.0000"),
            precio_fob_usd=Decimal("3.0000"), codigo_item_excel="REP-1",
            estado_cumplimiento="embarcada", estado_linea="activa",
            estado_planificacion="listo", es_detalle_excel=True, estado_conciliacion="conciliada", unidad_texto="PCS",
        )
        contenedor = ModeloContenedor.objects.create(
            id_pedido=cls.pedido, codigo_contenedor="CONT-REP-1", numero_sello="SELLO-1",
            buque="BUQUE REP", puerto_origen="China", puerto_destino="Chile",
            fecha_estimada_llegada=timezone.localdate() + timedelta(days=7),
        )
        recepcion = ModeloRecepcionContenedor.objects.create(id_contenedor=contenedor, estado="en_proceso")
        ModeloIncidenciaRecepcion.objects.create(
            id_recepcion=recepcion, id_linea=cls.linea, tipo="danado",
            piezas_afectadas=Decimal("2.000"), piezas_recuperadas=Decimal("1.000"),
            estado_resolucion="pendiente", estado_registro="vigente", usuario=cls.admin,
        )

    def test_reportes_son_exclusivos_del_administrador(self):
        for ruta in (
            "/api/reports/ventas/", "/api/reports/inventario/",
            "/api/reports/cuentas-por-cobrar/", "/api/reports/abastecimiento/",
        ):
            with self.subTest(ruta=ruta):
                self.assertEqual(self.client.get(ruta).status_code, 403)
                self.assertEqual(self.client.get(ruta, **self.auth(self.encargado)).status_code, 403)

    def test_reporte_ventas_resume_filtra_y_pagina(self):
        respuesta = self.client.get(
            "/api/reports/ventas/", {"condicion_pago": "credito", "tamano": 7},
            **self.auth(),
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.data["resumen"]["cantidad_ventas"], 1)
        self.assertEqual(Decimal(respuesta.data["resumen"]["total_neto"]), Decimal("100.00"))
        self.assertEqual(respuesta.data["resultados"][0]["codigo"], "NV-REP-0001")
        self.assertEqual(respuesta.data["paginacion"]["tamano_pagina"], 7)

    def test_reporte_inventario_separa_existencias_y_movimientos(self):
        existencias = self.client.get(
            "/api/reports/inventario/", {"estado_stock": "bajo_minimo"}, **self.auth()
        )
        movimientos = self.client.get(
            "/api/reports/inventario/", {"vista": "movimientos", "direccion": "entrada"}, **self.auth()
        )
        self.assertEqual(existencias.status_code, 200)
        self.assertEqual(existencias.data["resultados"][0]["saldo_base"], 15)
        self.assertEqual(existencias.data["resultados"][0]["estado_stock"], "bajo_minimo")
        self.assertEqual(movimientos.status_code, 200)
        self.assertEqual(movimientos.data["resumen"]["entradas_base"], 15)

        por_codigo = self.client.get(
            "/api/reports/inventario/", {"q": self.producto.codigo_interno.lower()},
            **self.auth(),
        )
        self.assertEqual(por_codigo.data["paginacion"]["total"], 1)
        self.assertEqual(
            por_codigo.data["resultados"][0]["codigo_interno"],
            self.producto.codigo_interno,
        )

    def test_reporte_cobranza_calcula_saldo_y_vencimiento_sin_duplicar(self):
        respuesta = self.client.get("/api/reports/cuentas-por-cobrar/", **self.auth())
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(Decimal(respuesta.data["resumen"]["deuda_total"]), Decimal("100.00"))
        self.assertEqual(Decimal(respuesta.data["resumen"]["deuda_vencida"]), Decimal("100.00"))
        self.assertEqual(respuesta.data["resultados"][0]["cuotas_vencidas"], 1)

        por_ci_formateado = self.client.get(
            "/api/reports/cuentas-por-cobrar/", {"q": "99-88"}, **self.auth()
        )
        self.assertEqual(por_ci_formateado.data["paginacion"]["total"], 1)

    def test_reporte_abastecimiento_distingue_planificado_embarcado_e_incidencias(self):
        respuesta = self.client.get("/api/reports/abastecimiento/", **self.auth())
        self.assertEqual(respuesta.status_code, 200)
        fila = respuesta.data["resultados"][0]
        self.assertEqual(fila["lineas_embarcadas"], 1)
        self.assertEqual(fila["incidencias_pendientes"], 1)
        self.assertEqual(Decimal(fila["total_rmb"]), Decimal("20.0000"))
        self.assertEqual(Decimal(fila["total_fob_usd"]), Decimal("30.0000"))

    def test_rango_invalido_se_rechaza_con_error_de_dominio(self):
        respuesta = self.client.get(
            "/api/reports/ventas/",
            {"fecha_desde": "2026-10-20", "fecha_hasta": "2026-10-01"},
            **self.auth(),
        )
        self.assertEqual(respuesta.status_code, 422)
        self.assertEqual(respuesta.data["codigo"], "ReglaReportes")

    def test_cantidad_de_consultas_es_constante_y_acotada(self):
        casos = (
            ("/api/reports/ventas/", {}, 6),
            ("/api/reports/inventario/", {}, 6),
            ("/api/reports/inventario/", {"vista": "movimientos"}, 5),
            ("/api/reports/cuentas-por-cobrar/", {}, 6),
            ("/api/reports/abastecimiento/", {}, 5),
        )
        for ruta, parametros, maximo in casos:
            with self.subTest(ruta=ruta, parametros=parametros):
                with CaptureQueriesContext(connection) as consultas:
                    respuesta = self.client.get(ruta, parametros, **self.auth())
                self.assertEqual(respuesta.status_code, 200)
                self.assertLessEqual(len(consultas), maximo, [q["sql"] for q in consultas])

    def test_los_cuatro_reportes_se_exportan_como_pdf(self):
        casos = (
            ("/api/reports/ventas/exportar/", {}),
            ("/api/reports/inventario/exportar/", {}),
            ("/api/reports/inventario/exportar/", {"vista": "movimientos"}),
            ("/api/reports/cuentas-por-cobrar/exportar/", {}),
            ("/api/reports/abastecimiento/exportar/", {}),
        )
        for ruta, parametros in casos:
            with self.subTest(ruta=ruta, parametros=parametros):
                respuesta = self.client.get(
                    ruta, {**parametros, "formato": "pdf"}, **self.auth()
                )
                self.assertEqual(respuesta.status_code, 200)
                self.assertEqual(respuesta["Content-Type"], "application/pdf")
                self.assertTrue(respuesta.content.startswith(b"%PDF-"))
                self.assertIn("attachment;", respuesta["Content-Disposition"])

    def test_excel_es_real_editable_y_con_encabezados(self):
        respuesta = self.client.get(
            "/api/reports/ventas/exportar/", {"formato": "excel"}, **self.auth()
        )
        self.assertEqual(respuesta.status_code, 200)
        libro = load_workbook(BytesIO(respuesta.content))
        hoja = libro["Reporte"]
        self.assertIn("Reporte de ventas", hoja["A1"].value)
        self.assertIn("Venta", [celda.value for fila in hoja.iter_rows() for celda in fila])
