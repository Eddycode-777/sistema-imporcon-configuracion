"""
Pruebas de la capa de presentación: HTTP, de punta a punta.

Estas pruebas son las que contestan dos preguntas que las pruebas de servicio no pueden:

  1. ¿El JSON que devuelve la API es serializable? Los DTOs llevan `Decimal` y fechas,
     que `json.dumps` no sabe escribir. Si esto falla, el endpoint funciona en las
     pruebas de servicio y revienta en producción con un 500.

  2. ¿Los errores del dominio salen con el código HTTP correcto? El manejador global
     de `core/exceptions.py` traduce cada excepción a su código declarado. Si no
     reconoce una base de errores, todo sale 500 y el frontend no puede distinguir
     "esto ya no se puede" de "esto está mal escrito".

Ninguna de las dos se comprueba sin pasar por HTTP de verdad.
"""

from datetime import timedelta
from decimal import Decimal
from io import BytesIO
import base64
import json

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from openpyxl import load_workbook
from rest_framework.test import APITestCase

from apps.supply.infrastructure.models import ModeloLineaPedido, ModeloRondaCotizacion
from apps.supply.tests.base import BaseSupplyTest
from apps.supply.tests.base import BaseSupplyConServiciosTest


class TestAutenticacionYPermisos(BaseSupplyTest):
    """
    Sección 6 del spec: los permisos se validan en backend, no solo ocultando.

    Sin token válido la respuesta es 403 y no 401. No es un descuido: el módulo de
    Seguridad decodifica el JWT a mano dentro de un `BasePermission` (mismo patrón que
    estas pruebas), y cuando ningún autenticadorChallena 401 DRF responde 403. Es la
    convención del proyecto y las pruebas la fijan, para que nadie "arregle" un módulo
    y desincronice el otro.
    """

    def setUp(self):
        super().setUp()
        self.url = "/api/supply/pedidos/"

    def test_sin_token_no_se_puede_listar_pedidos(self):
        respuesta = self.client.get(self.url)

        self.assertEqual(respuesta.status_code, 403)

    def test_con_token_invalido_no_se_puede_listar_pedidos(self):
        respuesta = self.client.get(self.url, HTTP_AUTHORIZATION="Bearer no-es-un-jwt")

        self.assertEqual(respuesta.status_code, 403)

    def test_con_token_valido_si_se_puede_listar(self):
        respuesta = self.client.get(self.url, **self._auth())

        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("pedidos", respuesta.json())

    def test_crear_un_agente_es_exclusivo_del_administrador(self):
        """Un encargado de almacén no administra agentes de compra."""
        from apps.security.domain.constants import NombreRol
        import jwt
        from django.conf import settings

        payload = {
            "id_usuario": self.otro_usuario.id_usuario,
            "username": self.otro_usuario.username,
            "nombre_rol": NombreRol.ENCARGADO.value,
            "tipo": "access",
            "exp": timezone.now() + timedelta(hours=1),
        }
        token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm="HS256")

        respuesta = self.client.post(
            "/api/supply/agentes-compra/crear/",
            {"nombre": "Agente Nuevo"},
            format="json",
            HTTP_AUTHORIZATION="Bearer %s" % token,
        )

        self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(
            respuesta.json()["detail"],
            "No tiene permisos para realizar esta acción.",
        )

    def test_encargado_no_consulta_la_gestion_de_compras(self):
        from apps.security.domain.constants import NombreRol
        import jwt
        from django.conf import settings

        payload = {
            "id_usuario": self.otro_usuario.id_usuario,
            "username": self.otro_usuario.username,
            "nombre_rol": NombreRol.ENCARGADO.value,
            "tipo": "access",
            "exp": timezone.now() + timedelta(hours=1),
        }
        token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm="HS256")

        respuesta = self.client.get(
            self.url, HTTP_AUTHORIZATION=f"Bearer {token}"
        )

        self.assertEqual(respuesta.status_code, 403)


class TestCodigosDeError(BaseSupplyConServiciosTest):
    """
    Cada error del dominio tiene que salir con SU código, no con un 500 genérico.

    El frontend usa el código para decidir qué hacer: un 409 es "esperá", un 422 es
    "corregí esto". Si ambos llegaran como 500, la pantalla solo podría mostrar un
    cartel de error y la dueña perdería la explicación.
    """

    def setUp(self):
        super().setUp()
        self.id_agente = self._agente()
        self.servicio = self._servicio_pedido()

    def _crear_pedido_http(self) -> int:
        respuesta = self.client.post(
            "/api/supply/pedidos/",
            {"agente_compra_id": self.id_agente, "nota_destino": "Contenedor enero"},
            format="json",
            **self._auth()
        )
        self.assertEqual(respuesta.status_code, 201, respuesta.content)
        return respuesta.json()["id_pedido"]

    def test_un_pedido_inexistente_devuelve_404(self):
        respuesta = self.client.get("/api/supply/pedidos/999999/", **self._auth())

        self.assertEqual(respuesta.status_code, 404)
        self.assertEqual(respuesta.json()["codigo"], "PedidoNoEncontradoError")

    def test_un_agente_inexistente_devuelve_404(self):
        respuesta = self.client.post(
            "/api/supply/pedidos/", {"agente_compra_id": 99999}, format="json", **self._auth()
        )

        self.assertEqual(respuesta.status_code, 404)
        self.assertEqual(respuesta.json()["codigo"], "AgenteNoEncontradoError")

    def test_una_linea_vacia_devuelve_422_con_el_mensaje_del_dominio(self):
        """
        422 y no 400. El JSON está bien escrito; lo que falta es una decisión de
        negocio. Y el mensaje dice QUÉ hacer, no "campo inválido": la dueña necesita
        saber si elegir un producto del catálogo o escribir una descripción.
        """
        id_pedido = self._crear_pedido_http()

        respuesta = self.client.post(
            "/api/supply/pedidos/%d/lineas/" % id_pedido, {"cantidad": "500"},
            format="json", **self._auth()
        )

        self.assertEqual(respuesta.status_code, 422)
        self.assertIn("producto", respuesta.json()["error"].lower())

    def test_una_transicion_invalida_devuelve_409(self):
        """409 y no 400: el pedido no está mal escrito, ya no admite esa operación."""
        id_pedido = self._crear_pedido_http()
        creada = self.client.post(
            "/api/supply/pedidos/%d/lineas/" % id_pedido,
            {"descripcion_nueva": "Vasos", "cantidad": "1000", "precio_unitario_rmb": "3.5000"},
            format="json",
            **self._auth()
        )
        self.assertEqual(creada.status_code, 201, creada.content)
        id_linea = creada.json()["id_linea"]
        lista = self.client.patch(
            "/api/supply/lineas/%d/estado-planificacion/" % id_linea,
            {"estado_planificacion": "listo"}, format="json", **self._auth()
        )
        self.assertEqual(lista.status_code, 200, lista.content)

        # Se pasa a gestión y luego se intenta pasar otra vez.
        precios = {"precios": [{"id_linea": id_linea, "precio_unitario_rmb": "3.5000"}]}
        primera = self.client.post(
            "/api/supply/pedidos/%d/pasar-a-gestion/" % id_pedido,
            precios, format="json", **self._auth()
        )
        self.assertEqual(primera.status_code, 200, primera.content)

        respuesta = self.client.post(
            "/api/supply/pedidos/%d/pasar-a-gestion/" % id_pedido,
            precios, format="json", **self._auth()
        )

        self.assertEqual(respuesta.status_code, 409)
        self.assertEqual(respuesta.json()["codigo"], "TransicionInvalidaError")

    def test_un_error_de_validacion_devuelve_400_con_el_campo(self):
        """Acá sí es 400: el JSON está mal formado, no la situación de negocio."""
        respuesta = self.client.post(
            "/api/supply/pedidos/", {"agente_compra_id": "no-es-un-numero"},
            format="json", **self._auth()
        )

        self.assertEqual(respuesta.status_code, 400)
        self.assertIn("agente_compra_id", respuesta.json())

    def test_un_estado_invalido_en_el_filtro_devuelve_400(self):
        respuesta = self.client.get(
            "/api/supply/pedidos/?estado=inventado", **self._auth()
        )

        self.assertEqual(respuesta.status_code, 400)
        self.assertIn("estado", respuesta.json())

    def test_actualiza_el_estado_de_planificacion_de_una_linea(self):
        id_pedido = self._crear_pedido_http()
        creada = self.client.post(
            "/api/supply/pedidos/%d/lineas/" % id_pedido,
            {
                "descripcion_nueva": "Globos metalizados",
                "cantidad": "50",
                "precio_unitario_rmb": "2.7500",
                "indicaciones_compra": "Si no hay dorado, buscar plateado.",
            },
            format="json",
            **self._auth(),
        )
        self.assertEqual(creada.status_code, 201, creada.content)
        self.assertEqual(creada.json()["estado_planificacion"], "por_revisar")
        self.assertEqual(
            creada.json()["indicaciones_compra"],
            "Si no hay dorado, buscar plateado.",
        )

        respuesta = self.client.patch(
            "/api/supply/lineas/%d/estado-planificacion/"
            % creada.json()["id_linea"],
            {"estado_planificacion": "listo"},
            format="json",
            **self._auth(),
        )

        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        self.assertEqual(
            respuesta.json()["estado_planificacion"], "listo"
        )

        editada = self.client.patch(
            "/api/supply/lineas/%d/" % creada.json()["id_linea"],
            {"indicaciones_compra": "Revisar nuevamente el color."},
            format="json",
            **self._auth(),
        )
        self.assertEqual(editada.status_code, 200, editada.content)
        self.assertEqual(editada.json()["estado_planificacion"], "por_revisar")

    def test_no_permite_marcar_lista_una_linea_sin_cantidad(self):
        id_pedido = self._crear_pedido_http()
        creada = self.client.post(
            "/api/supply/pedidos/%d/lineas/" % id_pedido,
            {"descripcion_nueva": "Producto todavía sin cantidad"},
            format="json",
            **self._auth(),
        )
        respuesta = self.client.patch(
            "/api/supply/lineas/%d/estado-planificacion/"
            % creada.json()["id_linea"],
            {"estado_planificacion": "listo"},
            format="json",
            **self._auth(),
        )
        self.assertEqual(respuesta.status_code, 422, respuesta.content)

    def test_el_precio_editado_se_conserva_al_marcar_lista_la_linea(self):
        id_pedido = self._crear_pedido_http()
        creada = self.client.post(
            "/api/supply/pedidos/%d/lineas/" % id_pedido,
            {"descripcion_nueva": "Platos", "cantidad": "100"},
            format="json",
            **self._auth(),
        )
        id_linea = creada.json()["id_linea"]

        editada = self.client.patch(
            "/api/supply/lineas/%d/" % id_linea,
            {"precio_unitario_rmb": "4.2500"},
            format="json",
            **self._auth(),
        )
        self.assertEqual(editada.status_code, 200, editada.content)
        self.assertEqual(editada.json()["precio_unitario_rmb"], "4.2500")

        lista = self.client.patch(
            "/api/supply/lineas/%d/estado-planificacion/" % id_linea,
            {"estado_planificacion": "listo"},
            format="json",
            **self._auth(),
        )
        self.assertEqual(lista.status_code, 200, lista.content)
        self.assertEqual(
            ModeloLineaPedido.objects.get(id_linea=id_linea).precio_unitario_rmb,
            Decimal("4.2500"),
        )

    def test_no_permite_marcar_lista_una_linea_sin_precio_rmb(self):
        id_pedido = self._crear_pedido_http()
        creada = self.client.post(
            "/api/supply/pedidos/%d/lineas/" % id_pedido,
            {"descripcion_nueva": "Platos", "cantidad": "100"},
            format="json",
            **self._auth(),
        )

        respuesta = self.client.patch(
            "/api/supply/lineas/%d/estado-planificacion/" % creada.json()["id_linea"],
            {"estado_planificacion": "listo"},
            format="json",
            **self._auth(),
        )

        self.assertEqual(respuesta.status_code, 422, respuesta.content)
        self.assertIn("precio rmb", respuesta.json()["error"].lower())

    def test_exporta_la_planificacion_como_pdf_y_excel_reales(self):
        id_pedido = self._crear_pedido_http()
        creada = self.client.post(
            "/api/supply/pedidos/%d/lineas/" % id_pedido,
            {
                "descripcion_nueva": "Vasos de colores",
                "cantidad": "120",
                "indicaciones_compra": "Buscar un modelo similar si no hay.",
            },
            format="json",
            **self._auth(),
        )
        self.assertEqual(creada.status_code, 201, creada.content)

        pdf = self.client.get(
            "/api/supply/pedidos/%d/planificacion/pdf/" % id_pedido,
            **self._auth(),
        )
        self.assertEqual(pdf.status_code, 200, pdf.content)
        self.assertTrue(pdf.content.startswith(b"%PDF-"))
        self.assertEqual(pdf["Content-Type"], "application/pdf")

        excel = self.client.get(
            "/api/supply/pedidos/%d/planificacion/excel/" % id_pedido,
            **self._auth(),
        )
        self.assertEqual(excel.status_code, 200, excel.content)
        libro = load_workbook(BytesIO(excel.content))
        hoja = libro["Planificación"]
        self.assertEqual(hoja["B5"].value, "Vasos de colores")
        self.assertEqual(hoja["G5"].value, "Buscar un modelo similar si no hay.")


class TestCicloCompletoPorHttp(BaseSupplyConServiciosTest):
    """
    El recorrido entero por HTTP, del alta del agente a la aprobación del precio.

    Es la prueba que más se parece a lo que hace la dueña un martes cualquiera, y la
    que falla si alguna costura entre capas está mal. Va por HTTP real y no llamando
    a los servicios, a propósito: las costuras son justamente lo que se está probando.
    """

    def setUp(self):
        super().setUp()
        self.auth = self._auth()

    def _post(self, url, datos, **extra):
        return self.client.post(url, datos, format="json", **dict(self.auth, **extra))

    def _patch(self, url, datos):
        return self.client.patch(url, datos, format="json", **self.auth)

    def test_recorrido_completo_del_ciclo_de_cotizacion(self):
        # 1. Alta del agente de compra.
        respuesta = self._post(
            "/api/supply/agentes-compra/crear/",
            {
                "nombre": "Li Wei",
                "empresa": "Shanghai Sourcing",
                "telefono_wechat": "+8613800138000",
                "email": "liwei@china.test",
            },
        )
        self.assertEqual(respuesta.status_code, 201, respuesta.content)
        id_agente = respuesta.json()["id_agente"]

        # 2. Alta manual de dos proveedores de tiendas distintas.
        proveedor_a = self._post(
            "/api/supply/proveedores/",
            {"codigo_tienda": "SHOP-77", "nombre": "Yiwu Plastics",
             "telefono": "+8613900139000", "linea_producto": "desechables"},
        ).json()["id_proveedor"]
        proveedor_b = self._post(
            "/api/supply/proveedores/",
            {"codigo_tienda": "SHOP-91", "nombre": "Guangzhou Party",
             "telefono": "+8613900139001", "linea_producto": "decoracion"},
        ).json()["id_proveedor"]

        # 3. El pedido nace en preparación.
        respuesta = self._post(
            "/api/supply/pedidos/",
            {"agente_compra_id": id_agente, "nota_destino": "Contenedor enero",
             "etiqueta_avance": "avanzado"},
        )
        self.assertEqual(respuesta.status_code, 201, respuesta.content)
        id_pedido = respuesta.json()["id_pedido"]
        self.assertEqual(respuesta.json()["estado"], "en_preparacion")
        self.assertEqual(respuesta.json()["numero_pedido"], "PED-0001")

        # 4. Armado con líneas de dos proveedores distintos.
        respuesta = self._post(
            "/api/supply/pedidos/%d/lineas/" % id_pedido,
            {"descripcion_nueva": "Vasos descartables 500ml", "cantidad": "5000",
             "precio_unitario_rmb": "3.5000",
             "proveedor_id": proveedor_a},
        )
        self.assertEqual(respuesta.status_code, 201, respuesta.content)
        id_linea_vasos = respuesta.json()["id_linea"]
        # El proveedor queda vinculado DE VERDAD en la base, no solo en la respuesta.
        self.assertEqual(
            ModeloLineaPedido.objects.get(id_linea=id_linea_vasos).id_proveedor_id,
            proveedor_a,
        )

        respuesta = self._post(
            "/api/supply/pedidos/%d/lineas/" % id_pedido,
            {"descripcion_nueva": "Guantes de nitrilo", "cantidad": "2000",
             "precio_unitario_rmb": "12.0000",
             "proveedor_id": proveedor_b},
        )
        id_linea_guantes = respuesta.json()["id_linea"]

        # 5. Las líneas nacen por revisar y, una vez comprobadas, se marcan listas.
        detalle = self.client.get(
            "/api/supply/pedidos/%d/" % id_pedido, **self.auth
        ).json()
        self.assertTrue(detalle["hay_lineas_en_revision"])
        self.assertEqual(len(detalle["lineas_en_revision"]), 2)
        for id_linea in (id_linea_vasos, id_linea_guantes):
            respuesta = self._patch(
                "/api/supply/lineas/%d/estado-planificacion/" % id_linea,
                {"estado_planificacion": "listo"},
            )
            self.assertEqual(respuesta.status_code, 200, respuesta.content)

        # 6. Consulta informal de precio: informativa, no fija el precio real.
        respuesta = self._post(
            "/api/supply/lineas/%d/consulta-referencia/" % id_linea_vasos,
            {"precio_referencia_rmb": "4.1000", "nota": "Me dijo por WeChat"},
        )
        self.assertEqual(respuesta.status_code, 201, respuesta.content)
        self.assertEqual(respuesta.json()["precio_referencia_rmb"], "4.1000")

        # 7. Paso a gestión con el agente: se registran los precios reales.
        respuesta = self._post(
            "/api/supply/pedidos/%d/pasar-a-gestion/" % id_pedido,
            {"precios": [
                {"id_linea": id_linea_vasos, "precio_unitario_rmb": "3.5000",
                 "proveedor_id": proveedor_a},
                {"id_linea": id_linea_guantes, "precio_unitario_rmb": "12.0000",
                 "proveedor_id": proveedor_b},
            ]},
        )
        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        cuerpo = respuesta.json()
        self.assertEqual(cuerpo["pedido"]["estado"], "en_gestion_con_agente")
        self.assertEqual(cuerpo["items_registro_directo"], 2)
        self.assertEqual(cuerpo["lineas_armado_original"], 2)
        self.assertTrue(cuerpo["url_documento"])

        # 8. Se agrega una línea nueva en gestión: nace separada del armado original.
        respuesta = self._post(
            "/api/supply/pedidos/%d/lineas/" % id_pedido,
            {"descripcion_nueva": "Cintas de embalar", "cantidad": "800"},
        )
        id_linea_cintas = respuesta.json()["id_linea"]
        self.assertTrue(respuesta.json()["agregada_post_gestion"])
        self.assertIsNone(respuesta.json()["precio_unitario_rmb"])

        # 10. Solicitud de cotización para esa línea.
        respuesta = self._post(
            "/api/supply/solicitudes/", {"id_pedido": id_pedido}
        )
        self.assertEqual(respuesta.status_code, 201, respuesta.content)
        id_solicitud = respuesta.json()["id_solicitud"]

        respuesta = self._post(
            "/api/supply/solicitudes/%d/items/" % id_solicitud,
            {"id_linea": id_linea_cintas, "tipo": "nuevo_producto"},
        )
        self.assertEqual(respuesta.status_code, 201, respuesta.content)
        id_item = respuesta.json()["id_item"]

        # 11. Un aumento de cantidad sin incremento se rechaza con el mensaje del dominio.
        respuesta = self._post(
            "/api/supply/solicitudes/%d/items/" % id_solicitud,
            {"id_linea": id_linea_vasos, "tipo": "aumento_cantidad"},
        )
        self.assertEqual(respuesta.status_code, 422)

        # 12. Envío al agente: se genera el token de un solo uso.
        respuesta = self._post(
            "/api/supply/solicitudes/%d/enviar/" % id_solicitud, {"metodo": "link_manual"}
        )
        self.assertEqual(respuesta.status_code, 201, respuesta.content)
        token = respuesta.json()["token_formulario"]

        # 13. El agente abre el formulario SIN sesión. Es un endpoint público.
        from rest_framework.test import APIClient
        anonimo = APIClient()
        respuesta = anonimo.get("/api/supply/publico/formulario/%s/" % token)
        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        self.assertEqual(respuesta.json()["numero_pedido"], "PED-0001")
        self.assertEqual(len(respuesta.json()["items"]), 1)

        # 14. Responde con precio, proveedor y una fotografía seleccionada.
        foto = SimpleUploadedFile(
            "producto.png",
            base64.b64decode(
                "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
            ),
            content_type="image/png",
        )
        respuesta = anonimo.post(
            "/api/supply/publico/formulario/%s/responder/" % token,
            {"respuestas": json.dumps([{
                "id_item": id_item,
                "precio_unitario_rmb": "5.2500",
                "proveedor_id": proveedor_b,
                "proveedor_texto": "Tienda de cintas, Guangzhou",
            }]), "foto_%s" % id_item: foto},
            format="multipart",
        )
        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        self.assertEqual(respuesta.json()["rondas_registradas"], 1)
        self.assertTrue(
            ModeloRondaCotizacion.objects.get(id_item_id=id_item).foto_producto_archivo
        )

        # 15. El token queda consumido: el mismo enlace ya no sirve.
        respuesta = anonimo.post(
            "/api/supply/publico/formulario/%s/responder/" % token,
            {"respuestas": [{"id_item": id_item, "precio_unitario_rmb": "1.0000"}]},
            format="json",
        )
        self.assertEqual(respuesta.status_code, 404)
        self.assertEqual(respuesta.json()["codigo"], "TokenInvalidoError")

        # 16. La cola de la dueña muestra el ítem pendiente con la última ronda.
        respuesta = self.client.get(
            "/api/supply/pedidos/%d/items-pendientes/" % id_pedido, **self.auth
        ).json()
        self.assertEqual(respuesta["total_pendientes"], 1)
        self.assertEqual(respuesta["items"][0]["ultima_ronda"]["precio_unitario_rmb"], "5.2500")

        # 17. Aprueba: el precio y el proveedor llegan a la línea.
        respuesta = self._post(
            "/api/supply/items/%d/decidir/" % id_item, {"aprobar": True}
        )
        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        self.assertEqual(respuesta.json()["estado_item"], "aprobado")

        linea = ModeloLineaPedido.objects.get(id_linea=id_linea_cintas)
        self.assertEqual(linea.precio_unitario_rmb, Decimal("5.2500"))
        self.assertEqual(linea.id_proveedor_id, proveedor_b)

        # 18. Ya no queda nada por decidir.
        respuesta = self.client.get(
            "/api/supply/pedidos/%d/items-pendientes/" % id_pedido, **self.auth
        ).json()
        self.assertEqual(respuesta["total_pendientes"], 0)

        # 19. El detalle del pedido trae todo junto y en los formatos que el
        #     frontend puede usar sin transformar.
        detalle = self.client.get("/api/supply/pedidos/%d/" % id_pedido, **self.auth).json()
        self.assertEqual(len(detalle["armado_original"]), 2)
        self.assertEqual(len(detalle["agregadas_post_gestion"]), 1)
        # La línea agregada después de pasar a gestión también nace por revisar;
        # resolver su cotización no sustituye la validación manual del producto.
        self.assertTrue(detalle["hay_lineas_en_revision"])
        # Los Decimals viajan como texto: 12.3456 no puede llegar redondeado a 12.35.
        self.assertIsInstance(detalle["lineas"][0]["cantidad"], str)

        # 20. El historial cuenta qué pasó y quién lo hizo.
        historial = self.client.get(
            "/api/supply/pedidos/%d/historial/" % id_pedido, **self.auth
        ).json()["historial"]
        self.assertGreaterEqual(len(historial), 2)
        self.assertTrue(all(h["usuario_id"] == self.usuario.id_usuario for h in historial))

        # 21. El documento generado quedó registrado.
        documentos = self.client.get(
            "/api/supply/pedidos/%d/documentos/" % id_pedido, **self.auth
        ).json()["documentos"]
        self.assertEqual(len(documentos), 1)
        self.assertIn("PED-0001", documentos[0]["archivo_url"])

    def test_el_formulario_publico_no_exige_sesion_pero_su_token_si_se_valida(self):
        """
        El enlace sin token válido responde 404, no 403 ni 401. Está escrito así en
        `TokenInvalidoError`: el agente nunca va a tener sesión, así que un 401 le
        pediría algo que no puede dar. "Este enlace ya no funciona" es la respuesta
        honesta.
        """
        from rest_framework.test import APIClient
        anonimo = APIClient()

        respuesta = anonimo.get("/api/supply/publico/formulario/token-inventado/")

        self.assertEqual(respuesta.status_code, 404)
        self.assertEqual(respuesta.json()["codigo"], "TokenInvalidoError")
        # Y el mensaje no filtra nada del pedido: no dice si el token existió.
        self.assertNotIn("PED-", respuesta.json()["error"])

    def test_los_filtros_de_la_lista_aceptan_texto_y_lo_convierten(self):
        """
        Los `query_params` llegan como texto. Sin convertirlos, el filtro por
        `id_pedido` compararía contra una cadena y fallaría de forma inconsistente
        según la base de datos.
        """
        id_agente = self._agente()
        servicio = self._servicio_pedido()
        from apps.supply.application.dtos.pedido_dto import CrearPedidoDTO
        servicio.crear_pedido(CrearPedidoDTO(agente_compra_id=id_agente))

        respuesta = self.client.get(
            "/api/supply/pedidos/?agente_compra_id=%d&estado=en_preparacion" % id_agente,
            **self.auth
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(len(respuesta.json()["pedidos"]), 1)

        respuesta = self.client.get(
            "/api/supply/pedidos/?agente_compra_id=99999", **self.auth
        )
        self.assertEqual(respuesta.json()["pedidos"], [])
