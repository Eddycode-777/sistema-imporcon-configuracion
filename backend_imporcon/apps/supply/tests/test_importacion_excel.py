from io import BytesIO
from types import SimpleNamespace

from openpyxl import Workbook

from apps.supply.application.services.importacion_excel_service import ImportacionExcelService
from apps.supply.infrastructure.importacion_excel_gateway import ImportacionExcelGateway
from apps.supply.infrastructure.excel_parser import analizar_excel, extraer_filas
from apps.supply.infrastructure.models import ModeloAgenteCompra, ModeloLineaPedido, ModeloPedido
from apps.supply.infrastructure.servicios_infraestructura import RelojSistema
from apps.supply.presentation.views import MAX_TAMANO_EXCEL_BYTES, _validar_archivo_excel
from apps.supply.tests.base import BaseSupplyConServiciosTest


def archivo_excel():
    libro = Workbook()
    hoja = libro.active
    hoja.title = "PL FINAL"
    hoja.append(["Item", "Description", "Quantity", "Cartons", "CBM"])
    hoja.append(["1848-1", "Vasos", 12, 2, 0.5])
    hoja.append(["1848-1", "Vasos repetidos", 3, 1, 0.2])
    salida = BytesIO()
    libro.save(salida)
    salida.seek(0)
    salida.name = "cierre.xlsx"
    return salida


def archivo_formato_real():
    libro = Workbook()
    interna = libro.active
    interna.title = "2026-G1"
    interna.append(["P.O. N°", "Customer", "Shop N°", "Tel. N°", "ITEM N°", "FOTO", "DESCRIPTION", "", "Meas Unit", "PCS/CTN", "Total CTNS.", "Total PCS", "Unit Price RMB", "Amount RMB", "Deposit", "CBM/CTN", "Total CBM"])
    interna.append([])
    interna.append([1848, "G", "ZHENG YANG", "1", "1848-1", None, "ALAS", "wing", "PCS", 60, 1, 60, 3.5, 210, None, .146, .146])
    packing = libro.create_sheet("paking list")
    packing["D2"] = "Invoice N°& Date"; packing["D3"] = "202601013 Jan 2026"
    packing["A16"] = "Vessel/Flight N°"; packing["A17"] = "MSC OLIA-GY602A"
    packing["C16"] = "Port of Loading"; packing["C17"] = "NINGBO,CHINA"
    packing["A18"] = "Port of Discharge"; packing["A19"] = "IQUIQUE,CHILE"
    packing["H20"] = "Container N°& Seal N°"; packing["H21"] = "MSNU7084385/FX45357351"
    for col, value in enumerate(["ITEM NO", "UNITS", "DESCRIPTION", "PCS/CTN", "CTNS", "Quantity/Units", "CBM/CTN", "CBM TOTAL"], 1): packing.cell(23, col, value)
    for col, value in enumerate(["1848-1", "PCS", "wing", 60, 1, 60, .146, .146], 1): packing.cell(24, col, value)
    invoice = libro.create_sheet("invoice")
    for col, value in enumerate(["ITEM NO", "UNITS", "DESCRIPTION", "", "PCS/CTN", "CTNS", "Quantity/Units", "Price(FOB US$)"], 1): invoice.cell(1, col, value)
    for col, value in enumerate(["1848-1", "PCS", "wing", None, 60, 1, 60, .089], 1): invoice.cell(2, col, value)
    estado = libro.create_sheet(" NO ENTREGA")
    for col, value in enumerate(["P.O. N°", "Customer", "Shop N°", "Tel. N°", "ITEM N°", "FOTO", "DESCRIPTION", "", "Meas Unit", "PCS/CTN", "Total CTNS.", "Total PCS", "Unit Price RMB", "Amount RMB", "Deposit", "CBM/CTN", "Total CBM"], 1): estado.cell(1, col, value)
    estado.cell(3, 5, "1854-119"); estado.cell(3, 7, "GLOBO"); estado.cell(3, 9, "PCS"); estado.cell(3, 12, 4000)
    salida=BytesIO(); libro.save(salida); salida.seek(0); salida.name="real.xlsx"; return salida


class TestValidacionArchivoExcel(BaseSupplyConServiciosTest):
    def test_admite_un_excel_de_hasta_20_mb(self):
        archivo = SimpleNamespace(name="pedido.xlsx", size=MAX_TAMANO_EXCEL_BYTES)
        self.assertIsNone(_validar_archivo_excel(archivo))

    def test_rechaza_un_excel_mayor_a_20_mb(self):
        archivo = SimpleNamespace(name="pedido.xlsx", size=MAX_TAMANO_EXCEL_BYTES + 1)
        self.assertEqual(
            _validar_archivo_excel(archivo),
            "El archivo Excel supera el tamaño máximo permitido de 20 MB.",
        )


class TestImportacionExcel(BaseSupplyConServiciosTest):
    def setUp(self):
        super().setUp()
        self.agente = ModeloAgenteCompra.objects.create(nombre="Agente")
        self.pedido = ModeloPedido.objects.create(id_agente=self.agente, numero_pedido="PED-X", estado="en_gestion_con_agente")
        self.linea = ModeloLineaPedido.objects.create(id_pedido=self.pedido, descripcion_nueva="Vasos", cantidad=12, precio_unitario_rmb=5)

    @staticmethod
    def _servicio_importacion():
        return ImportacionExcelService(ImportacionExcelGateway(RelojSistema()))

    def test_analizar_no_escribe_y_clasifica_por_columnas(self):
        resultado = analizar_excel(archivo_excel())
        self.assertEqual(resultado["pestanas"][0]["tipo_sugerido"], "packing_list")
        self.assertEqual(self.pedido.staging_excel.count(), 0)

    def test_no_consolida_codigos_repetidos(self):
        filas = extraer_filas(archivo_excel(), {"PL FINAL": {"incluir": True, "tipo": "packing_list"}})
        self.assertEqual(len(filas), 2)
        self.assertEqual([f["numero_fila_origen"] for f in filas], [2, 3])

    def test_reconoce_encabezados_y_contenedor_del_formato_real(self):
        resultado=analizar_excel(archivo_formato_real())
        tipos={p["nombre"]:(p["tipo_sugerido"],p["estado_sugerido"]) for p in resultado["pestanas"]}
        self.assertEqual(tipos["2026-G1"],("cotizacion_interna",None))
        self.assertEqual(tipos["paking list"],("packing_list",None))
        self.assertEqual(tipos["invoice"],("invoice",None))
        self.assertEqual(tipos[" NO ENTREGA"],("estado","no_entregada"))
        self.assertEqual(resultado["encabezado_sugerido"],{
            "numero_invoice":"202601013","buque":"MSC OLIA-GY602A","puerto_origen":"NINGBO,CHINA",
            "puerto_destino":"IQUIQUE,CHILE","codigo_contenedor":"MSNU7084385","numero_sello":"FX45357351"})

    def test_confirmar_crea_detalle_y_cierra_en_una_transaccion(self):
        servicio = self._servicio_importacion()
        sesion = servicio.preparar(self.pedido.pk, archivo_excel(), {"PL FINAL": {"incluir": True, "tipo": "packing_list"}}, {
            "codigo_contenedor": "CONT-1", "numero_sello": "S-1", "buque": "BUQUE A",
            "puerto_origen": "Shenzhen", "puerto_destino": "Arica"})
        decisiones = [{"id_staging": f["id_staging"], "decision": "conciliada",
                       "detalle_temporal": f["detalle_temporal"], "incluir": True} for f in sesion["filas"]]
        servicio.conciliar(sesion["sesion_importacion_id"], decisiones)
        primer_resultado = servicio.confirmar(sesion["sesion_importacion_id"])
        segundo_resultado = servicio.confirmar(sesion["sesion_importacion_id"])
        self.pedido.refresh_from_db()
        self.assertEqual(segundo_resultado, primer_resultado)
        self.assertEqual(self.pedido.estado, "confirmado")
        self.assertEqual(self.pedido.lineas.filter(es_detalle_excel=True).count(), 2)
        self.assertEqual(self.pedido.contenedor.recepcion.estado, "pendiente")

    def test_confirmacion_manual_guarda_estado_sin_vincular_lineas_formales(self):
        servicio = self._servicio_importacion()
        sesion = servicio.preparar(self.pedido.pk, archivo_excel(), {"PL FINAL": {"incluir": True, "tipo": "packing_list"}}, {
            "codigo_contenedor": "CONT-2", "numero_sello": "S-2", "buque": "BUQUE B",
            "puerto_origen": "Shenzhen", "puerto_destino": "Arica"})
        decisiones = [{
            "id_staging": f["id_staging"], "decision": "conciliada",
            "detalle_temporal": f["detalle_temporal"], "incluir": True
        } for f in sesion["filas"]]
        servicio.conciliar(sesion["sesion_importacion_id"], decisiones)
        servicio.confirmar(sesion["sesion_importacion_id"])
        self.linea.refresh_from_db()
        detalles = self.pedido.lineas.filter(es_detalle_excel=True)
        self.assertEqual(self.linea.cantidad, 12)
        self.assertTrue(all(detalle.estado_conciliacion == "conciliada" for detalle in detalles))

    def test_no_conciliada_se_conserva_en_la_linea_importada(self):
        servicio = self._servicio_importacion()
        sesion = servicio.preparar(self.pedido.pk, archivo_excel(), {"PL FINAL": {"incluir": True, "tipo": "packing_list"}}, {
            "codigo_contenedor": "CONT-NC", "numero_sello": "S-NC", "buque": "BUQUE NC",
            "puerto_origen": "Shenzhen", "puerto_destino": "Arica"})
        decisiones = [{
            "id_staging": f["id_staging"], "decision": "no_conciliada",
            "detalle_temporal": f["detalle_temporal"], "incluir": True,
        } for f in sesion["filas"]]

        servicio.conciliar(sesion["sesion_importacion_id"], decisiones)
        servicio.confirmar(sesion["sesion_importacion_id"])

        detalles = self.pedido.lineas.filter(es_detalle_excel=True)
        self.assertTrue(all(detalle.estado_conciliacion == "no_conciliada" for detalle in detalles))
        self.assertTrue(all(detalle.requiere_revision for detalle in detalles))

    def test_detalle_del_pedido_separa_armado_original_de_detalles_excel(self):
        servicio = self._servicio_importacion()
        sesion = servicio.preparar(self.pedido.pk, archivo_excel(), {"PL FINAL": {"incluir": True, "tipo": "packing_list"}}, {
            "codigo_contenedor": "CONT-3", "numero_sello": "S-3", "buque": "BUQUE C",
            "puerto_origen": "Shenzhen", "puerto_destino": "Arica"})
        decisiones = [{
            "id_staging": f["id_staging"], "decision": "conciliada",
            "detalle_temporal": f["detalle_temporal"], "incluir": True
        } for f in sesion["filas"]]
        servicio.conciliar(sesion["sesion_importacion_id"], decisiones)
        servicio.confirmar(sesion["sesion_importacion_id"])

        detalle = self._servicio_pedido().obtener_detalle(self.pedido.pk)

        self.assertEqual([l.id_linea for l in detalle.armado_original], [self.linea.pk])
        self.assertEqual(len(detalle.detalles_excel), 2)
        self.assertEqual(len(detalle.detalles_embarcados), 2)
        self.assertTrue(all(l.es_detalle_excel for l in detalle.detalles_excel))

    def test_agrupa_fuentes_complementarias_y_separa_no_entregada(self):
        self.linea.codigo_item_excel = "1848-1"
        self.linea.cantidad = 60
        self.linea.precio_unitario_rmb = 3.5
        self.linea.save(update_fields=["codigo_item_excel", "cantidad", "precio_unitario_rmb"])
        servicio = self._servicio_importacion()
        sesion = servicio.preparar(self.pedido.pk, archivo_formato_real(), {
            "2026-G1": {"incluir": True, "tipo": "cotizacion_interna"},
            "paking list": {"incluir": True, "tipo": "packing_list"},
            "invoice": {"incluir": True, "tipo": "invoice"},
            " NO ENTREGA": {"incluir": True, "tipo": "estado", "estado": "no_entregada"},
        }, {
            "codigo_contenedor": "MSNU7084385", "numero_sello": "FX45357351",
            "buque": "MSC OLIA-GY602A", "puerto_origen": "NINGBO,CHINA",
            "puerto_destino": "IQUIQUE,CHILE",
        })

        embarcadas = [f for f in sesion["filas"] if f["codigo_item_excel"] == "1848-1"]
        no_entregada = next(f for f in sesion["filas"] if f["codigo_item_excel"] == "1854-119")
        self.assertEqual(len({f["detalle_temporal"] for f in embarcadas}), 1)
        self.assertEqual({f["tipo_fuente"] for f in embarcadas}, {"cotizacion_interna", "packing_list", "invoice"})
        self.assertNotEqual(embarcadas[0]["detalle_temporal"], no_entregada["detalle_temporal"])
        self.assertTrue(all("linea_sugerida_id" not in f for f in embarcadas))

    def test_detalle_excel_no_duplica_cantidad_pedida(self):
        servicio = self._servicio_importacion()
        sesion = servicio.preparar(self.pedido.pk, archivo_excel(), {"PL FINAL": {"incluir": True, "tipo": "packing_list"}}, {
            "codigo_contenedor": "CONT-4", "numero_sello": "S-4", "buque": "BUQUE D",
            "puerto_origen": "Shenzhen", "puerto_destino": "Arica"})
        servicio.conciliar(sesion["sesion_importacion_id"], [{
            "id_staging": f["id_staging"], "decision": "conciliada",
            "detalle_temporal": f["detalle_temporal"], "incluir": True,
        } for f in sesion["filas"]])
        servicio.confirmar(sesion["sesion_importacion_id"])

        self.linea.refresh_from_db()
        detalles = self.pedido.lineas.filter(es_detalle_excel=True)
        self.assertEqual(self.linea.cantidad_pedida, self.linea.cantidad)
        self.assertTrue(all(detalle.cantidad_pedida is None for detalle in detalles))

    def test_confirmar_prioriza_descripcion_proveedor_y_precios_de_su_fuente(self):
        servicio = self._servicio_importacion()
        sesion = servicio.preparar(self.pedido.pk, archivo_formato_real(), {
            "2026-G1": {"incluir": True, "tipo": "cotizacion_interna"},
            "paking list": {"incluir": True, "tipo": "packing_list"},
            "invoice": {"incluir": True, "tipo": "invoice"},
            " NO ENTREGA": {"incluir": True, "tipo": "estado", "estado": "no_entregada"},
        }, {
            "codigo_contenedor": "MSNU7084385", "numero_sello": "FX45357351",
            "buque": "MSC OLIA-GY602A", "puerto_origen": "NINGBO,CHINA",
            "puerto_destino": "IQUIQUE,CHILE",
        })
        servicio.conciliar(sesion["sesion_importacion_id"], [{
            "id_staging": fila["id_staging"], "decision": "conciliada",
            "detalle_temporal": fila["detalle_temporal"], "incluir": True,
        } for fila in sesion["filas"]])
        servicio.confirmar(sesion["sesion_importacion_id"])

        detalle = self.pedido.lineas.get(es_detalle_excel=True, codigo_item_excel="1848-1")
        self.assertEqual(detalle.descripcion_nueva, "ALAS")
        self.assertEqual(detalle.proveedor_texto, "ZHENG YANG")
        self.assertEqual(str(detalle.precio_unitario_rmb), "3.5000")
        self.assertEqual(str(detalle.precio_fob_usd), "0.0890")
        self.assertEqual(detalle.origenes_excel.count(), 3)
