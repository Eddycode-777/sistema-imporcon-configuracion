from decimal import Decimal
from io import BytesIO
import os
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from apps.catalog.application.dtos import (
    ActualizarPresentacionDTO,
    ActualizarProductoDTO,
    CategoriaDTO,
    CrearFotoProductoDTO,
    PresentacionDTO,
    ProductoDTO,
)
from apps.catalog.domain.exceptions import ConflictoCatalogoError, ReglaCatalogoError
from apps.catalog.infrastructure.models import ModeloProducto, ModeloPresentacion
from apps.catalog.infrastructure.repositories import RepositorioCatalogo, UnitOfWorkCatalogoDjango
from apps.catalog.application.services import CatalogoService
from apps.catalog.tests.base import BaseCatalogoTest
from apps.security.infrastructure.audit_logger import RegistradorAuditoriaDual
from apps.security.infrastructure.models import ModeloAuditoriaAcceso


class TestCategoriasP1(BaseCatalogoTest):
    def test_jerarquia_se_limita_a_dos_niveles(self):
        principal = self.servicio.crear_categoria(CategoriaDTO("Fiestas"))
        secundaria = self.servicio.crear_categoria(
            CategoriaDTO("Cumpleaños", principal["id_categoria"])
        )
        with self.assertRaises(ReglaCatalogoError):
            self.servicio.crear_categoria(
                CategoriaDTO("Infantil", secundaria["id_categoria"])
            )

    def test_nombre_no_se_repite_en_el_mismo_nivel(self):
        self.servicio.crear_categoria(CategoriaDTO("Globos"))
        with self.assertRaises(ConflictoCatalogoError):
            self.servicio.crear_categoria(CategoriaDTO("globos"))

    def test_categoria_con_hijas_activas_no_se_desactiva(self):
        principal = self.servicio.crear_categoria(CategoriaDTO("Decoración"))
        self.servicio.crear_categoria(
            CategoriaDTO("Mesa", principal["id_categoria"])
        )
        with self.assertRaises(ConflictoCatalogoError):
            self.servicio.desactivar_categoria(principal["id_categoria"])


class TestProductosYPresentacionesP1(BaseCatalogoTest):
    def setUp(self):
        super().setUp()
        self.categoria = self.servicio.crear_categoria(CategoriaDTO("Cotillón"))

    def crear_producto(self):
        return self.servicio.crear_producto(
            ProductoDTO(
                nombre="Peineta chica 9 cm",
                categoria_id=self.categoria["id_categoria"],
                presentacion_base="Pieza",
                precio_base_bs=None,
                etiquetas=["Carnaval", " carnaval "],
            )
        )

    def test_crear_producto_crea_una_sola_base_sin_precio(self):
        producto = self.crear_producto()
        self.assertRegex(producto["codigo_interno"], r"^IMP-P\d{6,}$")
        self.assertEqual(len(producto["presentaciones"]), 1)
        base = producto["presentaciones"][0]
        self.assertTrue(base["es_base"])
        self.assertEqual(base["cantidad_contenida"], 1)
        self.assertEqual(base["equivalencia_base"], 1)
        self.assertIsNone(base["precio_lista_bs"])
        self.assertEqual(producto["etiquetas"], ["Carnaval"])

    def test_auditoria_producto_registra_actor_objeto_y_cambios_sin_duplicar(self):
        servicio = CatalogoService(
            RepositorioCatalogo(), UnitOfWorkCatalogoDjango(),
            auditoria=RegistradorAuditoriaDual(),
        )
        producto = servicio.crear_producto(ProductoDTO(
            "Producto auditable", self.categoria["id_categoria"], "Pieza",
            usuario_id=self.admin.pk,
        ))
        servicio.actualizar_producto(producto["id_producto"], ActualizarProductoDTO(
            descripcion="Descripción controlada", usuario_id=self.admin.pk,
        ))
        servicio.desactivar_producto(producto["id_producto"], self.admin.pk)

        eventos = ModeloAuditoriaAcceso.objects.filter(
            modulo="PRODUCTOS", objeto_id=str(producto["id_producto"]),
        ).order_by("fecha_hora")
        self.assertEqual(list(eventos.values_list("tipo_evento", flat=True)), [
            "PRODUCTO_CREADO", "PRODUCTO_MODIFICADO", "PRODUCTO_DESACTIVADO",
        ])
        self.assertTrue(all(e.id_usuario_id == self.admin.pk for e in eventos))
        self.assertNotIn("password", str(eventos[1].cambios).lower())

    def test_codigo_interno_es_unico_y_permite_buscar_producto(self):
        producto = self.crear_producto()
        encontrado = self.servicio.listar_productos(texto=producto["codigo_interno"])
        self.assertEqual([p["id_producto"] for p in encontrado], [producto["id_producto"]])
        self.assertEqual(
            ModeloProducto.objects.get(pk=producto["id_producto"]).codigo_interno,
            producto["codigo_interno"],
        )

    def test_no_duplica_producto_por_diferencias_de_mayusculas(self):
        self.crear_producto()

        with self.assertRaises(ConflictoCatalogoError):
            self.servicio.crear_producto(
                ProductoDTO(
                    "peineta CHICA 9 CM",
                    self.categoria["id_categoria"],
                    "Pieza",
                )
            )

    def test_listado_evitar_consultas_n_mas_uno(self):
        self.crear_producto()
        self.servicio.crear_producto(
            ProductoDTO("Vaso", self.categoria["id_categoria"], "Pieza")
        )

        with self.assertNumQueries(6):
            productos = self.servicio.listar_productos()

        self.assertEqual(len(productos), 2)

    def test_eliminar_foto_tambien_limpia_el_archivo_almacenado(self):
        class AlmacenPrueba:
            def __init__(self):
                self.eliminadas = []

            def eliminar(self, referencia):
                self.eliminadas.append(referencia)

        almacen = AlmacenPrueba()
        servicio = CatalogoService(
            RepositorioCatalogo(),
            UnitOfWorkCatalogoDjango(),
            almacen,
        )
        producto = servicio.crear_producto(
            ProductoDTO(
                "Producto con foto",
                self.categoria["id_categoria"],
                "Pieza",
                foto_principal_url="/media/catalogo/productos/foto.jpg",
            )
        )

        servicio.eliminar_foto(producto["id_producto"], producto["fotos"][0]["id_foto"])

        self.assertEqual(
            almacen.eliminadas,
            ["/media/catalogo/productos/foto.jpg"],
        )

    def test_rechaza_unidad_base_no_estandarizada(self):
        with self.assertRaises(ReglaCatalogoError):
            self.servicio.crear_producto(
                ProductoDTO("Producto ambiguo", self.categoria["id_categoria"], "Pza")
            )

    def test_cadena_de_empaques_calcula_equivalencia_sin_guardarla(self):
        producto = self.crear_producto()
        base_id = producto["presentacion_base"]["id_presentacion"]
        producto = self.servicio.crear_presentacion(
            producto["id_producto"],
            PresentacionDTO("Paquete", base_id, 100),
        )
        paquete = next(p for p in producto["presentaciones"] if p["nombre"] == "Paquete")
        producto = self.servicio.crear_presentacion(
            producto["id_producto"],
            PresentacionDTO("Caja", paquete["id_presentacion"], 10),
        )
        caja = next(p for p in producto["presentaciones"] if p["nombre"] == "Caja")
        self.assertEqual(caja["equivalencia_base"], 1000)

    def test_precios_de_empaques_se_derivan_del_precio_base(self):
        producto = self.crear_producto()
        base_id = producto["presentacion_base"]["id_presentacion"]
        producto = self.servicio.actualizar_presentacion(
            base_id,
            ActualizarPresentacionDTO(
                precio_lista_bs=Decimal("2.00"), cambiar_precio=True
            ),
        )
        producto = self.servicio.crear_presentacion(
            producto["id_producto"], PresentacionDTO("Paquete", base_id, 10)
        )
        paquete = next(p for p in producto["presentaciones"] if p["nombre"] == "Paquete")
        producto = self.servicio.crear_presentacion(
            producto["id_producto"],
            PresentacionDTO("Caja máster", paquete["id_presentacion"], 2),
        )
        precios = {p["nombre"]: p["precio_lista_bs"] for p in producto["presentaciones"]}
        self.assertEqual(precios["Paquete"], "20.00")
        self.assertEqual(precios["Caja máster"], "40.00")

        producto = self.servicio.actualizar_presentacion(
            base_id,
            ActualizarPresentacionDTO(
                precio_lista_bs=Decimal("3.00"), cambiar_precio=True
            ),
        )
        precios = {p["nombre"]: p["precio_lista_bs"] for p in producto["presentaciones"]}
        self.assertEqual(precios["Paquete"], "30.00")
        self.assertEqual(precios["Caja máster"], "60.00")

    def test_rechaza_precio_manual_y_empaque_de_una_sola_unidad(self):
        producto = self.crear_producto()
        base_id = producto["presentacion_base"]["id_presentacion"]
        with self.assertRaises(ReglaCatalogoError):
            self.servicio.crear_presentacion(
                producto["id_producto"],
                PresentacionDTO("Paquete", base_id, 10, Decimal("15.00")),
            )
        with self.assertRaises(ReglaCatalogoError):
            self.servicio.crear_presentacion(
                producto["id_producto"], PresentacionDTO("Paquete", base_id, 1)
            )

    def test_rechaza_tipo_no_estandarizado_y_jerarquia_invertida(self):
        producto = self.crear_producto()
        base_id = producto["presentacion_base"]["id_presentacion"]
        with self.assertRaises(ReglaCatalogoError):
            self.servicio.crear_presentacion(
                producto["id_producto"], PresentacionDTO("Bolsita", base_id, 10)
            )
        producto = self.servicio.crear_presentacion(
            producto["id_producto"], PresentacionDTO("Caja", base_id, 10)
        )
        caja = next(p for p in producto["presentaciones"] if p["nombre"] == "Caja")
        with self.assertRaises(ReglaCatalogoError):
            self.servicio.crear_presentacion(
                producto["id_producto"],
                PresentacionDTO("Paquete", caja["id_presentacion"], 2),
            )

    def test_presentacion_no_puede_contener_otra_de_distinto_producto(self):
        uno = self.crear_producto()
        dos = self.servicio.crear_producto(
            ProductoDTO("Vaso", self.categoria["id_categoria"], "Pieza")
        )
        with self.assertRaises(ReglaCatalogoError):
            self.servicio.crear_presentacion(
                uno["id_producto"],
                PresentacionDTO(
                    "Caja", dos["presentacion_base"]["id_presentacion"], 10
                ),
            )

    def test_nueva_presentacion_no_usa_un_contenido_desactivado(self):
        producto = self.crear_producto()
        base_id = producto["presentacion_base"]["id_presentacion"]
        producto = self.servicio.crear_presentacion(
            producto["id_producto"], PresentacionDTO("Paquete", base_id, 50)
        )
        bolsa = next(p for p in producto["presentaciones"] if p["nombre"] == "Paquete")
        self.servicio.desactivar_presentacion(bolsa["id_presentacion"])
        with self.assertRaises(ReglaCatalogoError):
            self.servicio.crear_presentacion(
                producto["id_producto"],
                PresentacionDTO("Caja", bolsa["id_presentacion"], 10),
            )

    def test_no_permite_ciclos_en_presentaciones(self):
        producto = self.crear_producto()
        base_id = producto["presentacion_base"]["id_presentacion"]
        producto = self.servicio.crear_presentacion(
            producto["id_producto"], PresentacionDTO("Paquete", base_id, 50)
        )
        bolsa = next(p for p in producto["presentaciones"] if p["nombre"] == "Paquete")
        producto = self.servicio.crear_presentacion(
            producto["id_producto"],
            PresentacionDTO("Caja", bolsa["id_presentacion"], 10),
        )
        caja = next(p for p in producto["presentaciones"] if p["nombre"] == "Caja")
        with self.assertRaises(ReglaCatalogoError):
            self.servicio.actualizar_presentacion(
                bolsa["id_presentacion"],
                ActualizarPresentacionDTO(
                    presentacion_contenida_id=caja["id_presentacion"],
                    cambiar_contenida=True,
                ),
            )

    def test_desactivar_no_borra_producto_ni_presentaciones(self):
        producto = self.crear_producto()
        self.servicio.desactivar_producto(producto["id_producto"])
        self.assertTrue(ModeloProducto.objects.filter(pk=producto["id_producto"]).exists())
        self.assertTrue(ModeloPresentacion.objects.filter(producto_id=producto["id_producto"]).exists())
        self.assertFalse(ModeloProducto.objects.get(pk=producto["id_producto"]).activo)

    def test_galeria_conserva_una_sola_foto_principal(self):
        producto = self.crear_producto()
        producto = self.servicio.agregar_foto(
            producto["id_producto"], CrearFotoProductoDTO("/media/a.jpg")
        )
        producto = self.servicio.agregar_foto(
            producto["id_producto"],
            CrearFotoProductoDTO("/media/b.jpg", es_principal=True),
        )
        principales = [f for f in producto["fotos"] if f["es_principal"]]
        self.assertEqual(len(principales), 1)
        self.assertEqual(principales[0]["archivo_url"], "/media/b.jpg")


class TestApiCatalogoP1(BaseCatalogoTest):
    @staticmethod
    def imagen(nombre):
        contenido=BytesIO();Image.new("RGB",(24,24),(37,99,235)).save(contenido,format="PNG")
        return SimpleUploadedFile(nombre,contenido.getvalue(),content_type="image/png")

    def test_encargado_consulta_pero_no_modifica(self):
        consulta = self.client.get("/api/catalog/productos/", **self.auth(self.encargado))
        escritura = self.client.post(
            "/api/catalog/categorias/",
            {"nombre": "Prohibida"},
            format="json",
            **self.auth(self.encargado),
        )
        self.assertEqual(consulta.status_code, 200)
        self.assertEqual(escritura.status_code, 403)

    def test_auxiliar_no_accede_directamente_al_modulo_catalogo(self):
        respuesta = self.client.get(
            "/api/catalog/productos/",
            **self.auth(self.auxiliar),
        )

        self.assertEqual(respuesta.status_code, 403)

    def test_creacion_api_y_busqueda_por_etiqueta(self):
        categoria = self.client.post(
            "/api/catalog/categorias/",
            {"nombre": "Máscaras"},
            format="json",
            **self.auth(),
        ).json()
        creado = self.client.post(
            "/api/catalog/productos/",
            {
                "nombre": "Máscara veneciana dorada",
                "categoria_id": categoria["id_categoria"],
                "presentacion_base": "Pieza",
                "etiquetas": ["Halloween"],
            },
            format="json",
            **self.auth(),
        )
        respuesta = self.client.get(
            "/api/catalog/productos/?q=halloween", **self.auth(self.encargado)
        )
        self.assertEqual(creado.status_code, 201)
        self.assertEqual(len(respuesta.json()["productos"]), 1)

    def test_creacion_api_admite_precio_pendiente_y_galeria(self):
        categoria = self.client.post(
            "/api/catalog/categorias/",
            {"nombre": "Galería"},
            format="json",
            **self.auth(),
        ).json()
        respuesta = self.client.post(
            "/api/catalog/productos/",
            {
                "nombre": "Producto con imágenes",
                "categoria_id": categoria["id_categoria"],
                "presentacion_base": "Unidad",
                "precio_base_bs": None,
                "foto_principal_url": "/media/principal.jpg",
                "fotos_galeria": ["/media/detalle-1.jpg", "/media/detalle-2.jpg"],
            },
            format="json",
            **self.auth(),
        )
        self.assertEqual(respuesta.status_code, 201)
        self.assertIsNone(respuesta.json()["presentacion_base"]["precio_lista_bs"])
        self.assertEqual(len(respuesta.json()["fotos"]), 3)

    def test_creacion_api_recibe_archivos_de_imagen(self):
        categoria = self.client.post(
            "/api/catalog/categorias/", {"nombre": "Con archivos"},
            format="json", **self.auth(),
        ).json()
        with tempfile.TemporaryDirectory() as media_temporal, self.settings(MEDIA_ROOT=media_temporal):
            respuesta = self.client.post(
                "/api/catalog/productos/",
                {
                    "nombre": "Producto fotografiado",
                    "categoria_id": categoria["id_categoria"],
                    "presentacion_base": "Pieza",
                    "foto_principal_archivo": self.imagen("principal.png"),
                    "fotos_galeria_archivos": [self.imagen("uno.png"), self.imagen("dos.png")],
                },
                format="multipart", **self.auth(),
            )
            self.assertEqual(respuesta.status_code, 201, respuesta.json())
            fotos = respuesta.json()["fotos"]
            self.assertEqual(len(fotos), 3)
            self.assertTrue(fotos[0]["es_principal"])
            for foto in fotos:
                self.assertTrue(foto["archivo_url"].startswith("/media/catalogo/productos/"))
                self.assertTrue(os.path.exists(os.path.join(media_temporal, foto["archivo_url"].removeprefix("/media/"))))

    def test_edicion_api_permite_agregar_fotografia_principal(self):
        categoria = self.client.post(
            "/api/catalog/categorias/", {"nombre": "Fotografía posterior"},
            format="json", **self.auth(),
        ).json()
        producto = self.client.post(
            "/api/catalog/productos/",
            {
                "nombre": "Producto inicialmente sin foto",
                "categoria_id": categoria["id_categoria"],
                "presentacion_base": "Pieza",
            },
            format="json", **self.auth(),
        ).json()
        self.assertEqual(producto["fotos"], [])

        with tempfile.TemporaryDirectory() as media_temporal, self.settings(MEDIA_ROOT=media_temporal):
            respuesta = self.client.patch(
                f"/api/catalog/productos/{producto['id_producto']}/",
                {
                    "nombre": producto["nombre"],
                    "categoria_id": categoria["id_categoria"],
                    "descripcion": "",
                    "foto_principal_archivo": self.imagen("foto-edicion.png"),
                },
                format="multipart", **self.auth(),
            )
            self.assertEqual(respuesta.status_code, 200, respuesta.json())
            fotos = respuesta.json()["fotos"]
            self.assertEqual(len(fotos), 1)
            self.assertTrue(fotos[0]["es_principal"])
            self.assertTrue(os.path.exists(os.path.join(
                media_temporal, fotos[0]["archivo_url"].removeprefix("/media/")
            )))

    def test_patch_parcial_no_exige_reenviar_toda_la_ficha(self):
        categoria = self.servicio.crear_categoria(CategoriaDTO("Desechables"))
        producto = self.servicio.crear_producto(
            ProductoDTO("Plato rojo", categoria["id_categoria"], "Pieza")
        )
        respuesta = self.client.patch(
            f"/api/catalog/productos/{producto['id_producto']}/",
            {"descripcion": "Plato de fiesta"},
            format="json",
            **self.auth(),
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json()["descripcion"], "Plato de fiesta")

    def test_listado_incluye_presentaciones_para_selector_de_tarjeta(self):
        producto = self.crear_producto_api("Serpentina")
        base_id = producto["presentacion_base"]["id_presentacion"]
        self.client.post(
            f"/api/catalog/productos/{producto['id_producto']}/presentaciones/",
            {
                "nombre": "Caja",
                "presentacion_contenida_id": base_id,
                "cantidad_contenida": 24,
            },
            format="json",
            **self.auth(),
        )
        respuesta = self.client.get(
            "/api/catalog/productos/", **self.auth(self.encargado)
        )
        self.assertEqual(len(respuesta.json()["productos"][0]["presentaciones"]), 2)

    def test_crear_producto_deja_la_cantidad_pendiente_en_inventario(self):
        categoria = self.servicio.crear_categoria(CategoriaDTO("Cotillón"))
        respuesta = self.client.post(
            "/api/catalog/productos/",
            {
                "nombre": "Antifaz",
                "categoria_id": categoria["id_categoria"],
                "presentacion_base": "Pieza",
            },
            format="json",
            **self.auth(),
        )
        self.assertEqual(respuesta.status_code, 201)
        inventario = self.client.get(
            f"/api/inventory/productos/{respuesta.json()['id_producto']}/",
            **self.auth(),
        )
        self.assertEqual(inventario.status_code, 200)
        self.assertFalse(inventario.json()["apertura_confirmada"])
        self.assertIsNone(inventario.json()["saldo_base"])

    def crear_producto_api(self, nombre):
        categoria = self.servicio.crear_categoria(CategoriaDTO("Accesorios"))
        respuesta = self.client.post(
            "/api/catalog/productos/",
            {
                "nombre": nombre,
                "categoria_id": categoria["id_categoria"],
                "presentacion_base": "Pieza",
            },
            format="json",
            **self.auth(),
        )
        self.assertEqual(respuesta.status_code, 201)
        return respuesta.json()
