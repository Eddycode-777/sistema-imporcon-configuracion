import re

from apps.catalog.application.dtos import (
    AsignarEAN13DTO,
    CategoriaDTO,
    CorregirCodigoDTO,
    EmitirEtiquetasDTO,
    ItemEmisionDTO,
    PresentacionDTO,
    ProductoDTO,
    RegistrarGtinsDTO,
)
from apps.catalog.domain.exceptions import (
    ConflictoCatalogoError,
    NoEncontradoError,
    ReglaCatalogoError,
)
from apps.catalog.infrastructure.models import (
    ModeloCodigoPresentacion,
    ModeloEmisionEtiqueta,
    ModeloGtinAutorizado,
)
from apps.catalog.tests.base import BaseCatalogoTest


EAN_VALIDO = "7791234567898"
EAN_VALIDO_2 = "7501031311309"


class BaseP2Test(BaseCatalogoTest):
    def setUp(self):
        super().setUp()
        categoria = self.servicio.crear_categoria(CategoriaDTO("Fiesta"))
        self.producto = self.servicio.crear_producto(
            ProductoDTO("Globo metalizado", categoria["id_categoria"], "Pieza")
        )
        self.base = self.producto["presentacion_base"]
        self.producto = self.servicio.crear_presentacion(
            self.producto["id_producto"],
            PresentacionDTO("Caja", self.base["id_presentacion"], 100),
        )
        self.caja = next(
            p for p in self.producto["presentaciones"] if p["nombre"] == "Caja"
        )

    def asignar_ean(self, presentacion_id=None, valor=EAN_VALIDO):
        gtin = self.servicio_codigos.registrar_gtins(RegistrarGtinsDTO(
            valores=[valor], referencia="Lote GS1 de prueba", usuario_id=self.admin.pk
        ))[0]
        return self.servicio_codigos.asignar_ean13(AsignarEAN13DTO(
            presentacion_id=presentacion_id or self.base["id_presentacion"],
            gtin_id=gtin["id_gtin"],
            usuario_id=self.admin.pk,
        ))


class TestReglasCodigosP2(BaseP2Test):
    def test_codigo_empresarial_identifica_producto_sin_ean(self):
        resultado = self.servicio_codigos.escanear(self.producto["codigo_interno"])
        self.assertEqual(resultado["tipo_identificacion"], "codigo_producto")
        self.assertEqual(resultado["producto_id"], self.producto["id_producto"])
        self.assertEqual(resultado["simbologia"], "interno")
        self.assertEqual(resultado["presentacion_id"], self.base["id_presentacion"])

    def test_ean13_exige_digito_control_y_registro_previo(self):
        with self.assertRaises(ReglaCatalogoError):
            self.asignar_ean(valor="7791234567895")
        with self.assertRaises(NoEncontradoError):
            self.servicio_codigos.asignar_ean13(AsignarEAN13DTO(
                self.base["id_presentacion"], 999999, self.admin.pk
            ))

    def test_valor_no_se_duplica_ni_se_reutiliza(self):
        codigo = self.asignar_ean()
        gtin_nuevo = self.servicio_codigos.registrar_gtins(RegistrarGtinsDTO(
            [EAN_VALIDO_2], "Segundo lote", self.admin.pk
        ))[0]
        with self.assertRaises(ConflictoCatalogoError):
            self.asignar_ean(self.caja["id_presentacion"])
        corregido = self.servicio_codigos.corregir_codigo(CorregirCodigoDTO(
            codigo_id=codigo["id_codigo"],
            motivo="GTIN digitado incorrectamente",
            usuario_id=self.admin.pk,
            gtin_id=gtin_nuevo["id_gtin"],
        ))
        self.assertEqual(corregido["valor"], EAN_VALIDO_2)
        self.assertEqual(ModeloGtinAutorizado.objects.get(valor=EAN_VALIDO).estado, "retirado")
        retirado = self.servicio_codigos.escanear(EAN_VALIDO)
        self.assertEqual(retirado["estado"], "retirado")
        self.assertIn("retirado", retirado["advertencia"].lower())

    def test_code128_es_estable_y_solo_para_presentacion_con_contenido(self):
        with self.assertRaises(ReglaCatalogoError):
            self.servicio_codigos.generar_code128(
                self.base["id_presentacion"], self.admin.pk
            )
        primero = self.servicio_codigos.generar_code128(
            self.caja["id_presentacion"], self.admin.pk
        )
        segundo = self.servicio_codigos.generar_code128(
            self.caja["id_presentacion"], self.admin.pk
        )
        self.assertEqual(primero["valor"], segundo["valor"])
        self.assertRegex(primero["valor"], r"^IMP-E\d{6,}$")
        self.assertEqual(ModeloCodigoPresentacion.objects.count(), 1)

    def test_presentacion_no_base_admite_code128_opcional_pero_no_ean13(self):
        producto = self.servicio.crear_presentacion(
            self.producto["id_producto"],
            PresentacionDTO("Paquete", self.base["id_presentacion"], 10),
        )
        bolsa = next(p for p in producto["presentaciones"] if p["nombre"] == "Paquete")
        gtin = self.servicio_codigos.registrar_gtins(RegistrarGtinsDTO(
            [EAN_VALIDO], "Lote", self.admin.pk
        ))[0]
        with self.assertRaises(ReglaCatalogoError):
            self.servicio_codigos.asignar_ean13(AsignarEAN13DTO(
                bolsa["id_presentacion"], gtin["id_gtin"], self.admin.pk
            ))
        codigo = self.servicio_codigos.generar_code128(
            bolsa["id_presentacion"], self.admin.pk
        )
        self.assertEqual(codigo["simbologia"], "code128")

    def test_ean13_solo_se_consulta_como_referencia_y_no_se_emite(self):
        codigo = self.asignar_ean()
        svg = self.servicio_codigos.vista_previa_svg(codigo["id_codigo"])
        self.assertIn(b"<svg", svg)
        self.assertEqual(ModeloEmisionEtiqueta.objects.count(), 0)
        with self.assertRaises(ReglaCatalogoError):
            self.servicio_codigos.emitir(EmitirEtiquetasDTO(
                [ItemEmisionDTO(codigo["id_codigo"], 1)],
                "descarga", "svg", self.admin.pk,
            ))
        registro = ModeloCodigoPresentacion.objects.get(pk=codigo["id_codigo"])
        self.assertIsNone(registro.fecha_primera_emision)
        self.assertEqual(ModeloEmisionEtiqueta.objects.count(), 0)

    def test_pdf_registra_copias_y_no_cambia_codigo(self):
        codigo = self.servicio_codigos.generar_code128(
            self.caja["id_presentacion"], self.admin.pk
        )
        pdf = self.servicio_codigos.emitir(EmitirEtiquetasDTO(
            [ItemEmisionDTO(codigo["id_codigo"], 10)],
            "impresion", "pdf", self.admin.pk,
        ))
        self.assertTrue(pdf.startswith(b"%PDF"))
        self.assertEqual(ModeloEmisionEtiqueta.objects.get().copias, 10)
        self.assertEqual(
            ModeloCodigoPresentacion.objects.get().valor, codigo["valor"]
        )
        self.assertEqual(len(re.findall(rb"/Type\s*/Page\b", pdf)), 2)

    def test_emision_bloquea_correccion_y_equivalencia_inferior(self):
        codigo = self.servicio_codigos.generar_code128(
            self.caja["id_presentacion"], self.admin.pk
        )
        self.servicio_codigos.emitir(EmitirEtiquetasDTO(
            [ItemEmisionDTO(codigo["id_codigo"], 1)],
            "descarga", "pdf", self.admin.pk,
        ))
        with self.assertRaises(ConflictoCatalogoError):
            self.servicio_codigos.corregir_codigo(CorregirCodigoDTO(
                codigo["id_codigo"], "Cambio", self.admin.pk, None,
            ))
        bolsa_producto = self.servicio.crear_presentacion(
            self.producto["id_producto"],
            PresentacionDTO("Paquete", self.base["id_presentacion"], 10),
        )
        # La caja emitida apunta directamente a la base; cambiar la base está
        # impedido por P1. Se verifica la propagación con una cadena nueva.
        bolsa = next(p for p in bolsa_producto["presentaciones"] if p["nombre"] == "Paquete")
        cadena = self.servicio.crear_presentacion(
            self.producto["id_producto"],
            PresentacionDTO("Cajón", bolsa["id_presentacion"], 5),
        )
        cajon = next(p for p in cadena["presentaciones"] if p["nombre"] == "Cajón")
        codigo_cajon = self.servicio_codigos.generar_code128(cajon["id_presentacion"], self.admin.pk)
        self.servicio_codigos.emitir(EmitirEtiquetasDTO(
            [ItemEmisionDTO(codigo_cajon["id_codigo"], 1)],
            "descarga", "pdf", self.admin.pk,
        ))
        from apps.catalog.application.dtos import ActualizarPresentacionDTO
        with self.assertRaises(ConflictoCatalogoError):
            self.servicio.actualizar_presentacion(
                bolsa["id_presentacion"],
                ActualizarPresentacionDTO(cantidad_contenida=12),
            )

    def test_codigo_desconocido_no_crea_nada(self):
        with self.assertRaises(NoEncontradoError):
            self.servicio_codigos.escanear("NO-EXISTE")
        self.assertEqual(ModeloCodigoPresentacion.objects.count(), 0)


class TestApiP2(BaseP2Test):
    def test_banco_gtin_se_registra_por_administracion_y_se_puede_consultar(self):
        denegado = self.client.post(
            "/api/catalog/gtins/",
            {"valores": [EAN_VALIDO], "referencia": "Compra GS1"},
            format="json", **self.auth(self.encargado),
        )
        creado = self.client.post(
            "/api/catalog/gtins/",
            {"valores": [EAN_VALIDO], "referencia": "Compra GS1"},
            format="json", **self.auth(),
        )
        consulta = self.client.get("/api/catalog/gtins/", **self.auth(self.encargado))
        self.assertEqual(denegado.status_code, 403)
        self.assertEqual(creado.status_code, 201)
        self.assertEqual(creado.json()["gtins"][0]["estado"], "disponible")
        self.assertEqual(consulta.status_code, 200)
        self.assertEqual(consulta.json()["gtins"][0]["valor"], EAN_VALIDO)

    def test_encargado_consulta_y_escanea_pero_no_asigna_ni_emite(self):
        codigo = self.asignar_ean()
        consulta = self.client.get(
            f"/api/catalog/codigos/escanear/?valor={EAN_VALIDO}",
            **self.auth(self.encargado),
        )
        preview = self.client.get(
            f"/api/catalog/codigos/{codigo['id_codigo']}/svg/",
            **self.auth(self.encargado),
        )
        asignar = self.client.post(
            f"/api/catalog/presentaciones/{self.caja['id_presentacion']}/codigo/code128/",
            {}, format="json", **self.auth(self.encargado),
        )
        emitir = self.client.post(
            "/api/catalog/etiquetas/emitir/",
            {"items": [{"codigo_id": codigo["id_codigo"], "copias": 1}],
             "accion": "descarga", "formato": "pdf"},
            format="json", **self.auth(self.encargado),
        )
        self.assertEqual(consulta.status_code, 200)
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(asignar.status_code, 403)
        self.assertEqual(emitir.status_code, 403)

    def test_busqueda_de_catalogo_encuentra_codigo(self):
        self.asignar_ean()
        respuesta = self.client.get(
            f"/api/catalog/productos/?q={EAN_VALIDO}", **self.auth(self.encargado)
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(len(respuesta.json()["productos"]), 1)
        presentacion = respuesta.json()["productos"][0]["presentacion_base"]
        self.assertEqual(presentacion["codigo_vigente"]["valor"], EAN_VALIDO)

    def test_administradora_descarga_pdf_y_registra_emision(self):
        codigo = self.servicio_codigos.generar_code128(
            self.caja["id_presentacion"], self.admin.pk
        )
        respuesta = self.client.post(
            "/api/catalog/etiquetas/emitir/",
            {
                "items": [{"codigo_id": codigo["id_codigo"], "copias": 3}],
                "accion": "descarga",
                "formato": "pdf",
            },
            format="json",
            **self.auth(),
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta["Content-Type"], "application/pdf")
        self.assertTrue(respuesta.content.startswith(b"%PDF"))
        self.assertEqual(ModeloEmisionEtiqueta.objects.get().copias, 3)

    def test_ean_se_consulta_pero_no_se_emite_como_etiqueta_interna(self):
        codigo = self.asignar_ean()
        respuesta = self.client.post(
            "/api/catalog/etiquetas/emitir/",
            {
                "items": [{"codigo_id": codigo["id_codigo"], "copias": 1}],
                "accion": "descarga",
                "formato": "pdf",
            },
            format="json",
            **self.auth(),
        )
        self.assertEqual(respuesta.status_code, 422)
        self.assertEqual(ModeloEmisionEtiqueta.objects.count(), 0)
