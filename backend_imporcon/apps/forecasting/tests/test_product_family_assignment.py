from apps.catalog.infrastructure.models import ModeloCategoria
from apps.catalog.tests.base import BaseCatalogoTest
from apps.forecasting.infrastructure.models import ModeloFamiliaPredictiva


class ClasificacionPredictivaProductoTests(BaseCatalogoTest):
    def setUp(self):
        super().setUp()
        self.categoria = ModeloCategoria.objects.create(nombre="Productos predictivos")
        self.familia = ModeloFamiliaPredictiva.objects.get(codigo="GLOBOS_LATEX")

    def test_administrador_lista_las_familias_maestras(self):
        respuesta = self.client.get("/api/forecasting/familias/", **self.auth())

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(len(respuesta.data["familias"]), 13)
        self.assertEqual(
            respuesta.data["familias"][0].keys(),
            {"id_familia_predictiva", "codigo", "nombre", "descripcion", "activa"},
        )

    def test_producto_puede_asignarse_y_quedar_sin_familia(self):
        creado = self.client.post(
            "/api/catalog/productos/",
            {
                "nombre": "Globo de prueba",
                "categoria_id": self.categoria.pk,
                "presentacion_base": "Pieza",
                "familia_predictiva_id": self.familia.pk,
            },
            format="json",
            **self.auth(),
        )

        self.assertEqual(creado.status_code, 201)
        self.assertEqual(creado.data["familia_predictiva_codigo"], "GLOBOS_LATEX")

        actualizado = self.client.patch(
            f"/api/catalog/productos/{creado.data['id_producto']}/",
            {"familia_predictiva_id": None},
            format="json",
            **self.auth(),
        )
        self.assertEqual(actualizado.status_code, 200)
        self.assertIsNone(actualizado.data["familia_predictiva_id"])

    def test_no_permite_asignar_una_familia_inexistente(self):
        respuesta = self.client.post(
            "/api/catalog/productos/",
            {
                "nombre": "Producto inválido",
                "categoria_id": self.categoria.pk,
                "presentacion_base": "Pieza",
                "familia_predictiva_id": 999999,
            },
            format="json",
            **self.auth(),
        )

        self.assertEqual(respuesta.status_code, 404)
