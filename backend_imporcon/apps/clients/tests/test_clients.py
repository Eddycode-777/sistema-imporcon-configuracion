from datetime import timedelta
from decimal import Decimal

import jwt
from django.conf import settings
from django.db import connection, IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.clients.infrastructure.models import ModeloClasificacionCliente, ModeloCliente
from apps.security.infrastructure.models import ModeloAuditoriaAcceso, ModeloRol, ModeloUsuario


class TestClientes(TestCase):
    client_class = APIClient

    @classmethod
    def setUpTestData(cls):
        admin_rol = ModeloRol.objects.create(nombre_rol="ADMINISTRADOR", descripcion="Admin")
        encargado_rol = ModeloRol.objects.create(nombre_rol="ENCARGADO", descripcion="Consulta")
        cls.admin = ModeloUsuario.objects.create(
            username="admin_clientes", nombre_completo="Admin Clientes",
            email="admin.clientes@test.local", email_verificado=True,
            id_rol=admin_rol, estado_usuario="ACTIVO", usa_2fa=False,
        )
        cls.encargado = ModeloUsuario.objects.create(
            username="encargado_clientes", nombre_completo="Encargado Clientes",
            email="encargado.clientes@test.local", email_verificado=True,
            id_rol=encargado_rol, estado_usuario="ACTIVO", usa_2fa=False,
        )

    def auth(self, usuario=None):
        usuario = usuario or self.admin
        token = jwt.encode({
            "id_usuario": usuario.pk,
            "username": usuario.username,
            "nombre_rol": usuario.id_rol.nombre_rol,
            "tipo": "access",
            "exp": timezone.now() + timedelta(hours=1),
        }, settings.JWT_SECRET_KEY, algorithm="HS256")
        return {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    def crear(self, **cambios):
        datos = {
            "nombre_completo": "María Quispe",
            "nombre_negocio": "Cotillón María",
            "ci": "1234567-1A",
            "telefono": "70000001",
            "correo": "familia@test.local",
            "clasificacion": "nuevo",
            "estado_credito": "suspendido",
            "observaciones": "",
        }
        datos.update(cambios)
        return self.client.post("/api/clients/clientes/", datos, format="json", **self.auth())

    def test_descuentos_iniciales_son_dos_y_tienen_valores_definidos(self):
        valores = dict(ModeloClasificacionCliente.objects.values_list("codigo", "porcentaje_descuento"))
        self.assertEqual(valores, {"nuevo": Decimal("10.00"), "fijo": Decimal("20.00")})

    def test_cliente_exige_clasificacion_existente_por_clave_foranea(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            ModeloCliente.objects.create(
                nombre_completo="Clasificación inexistente",
                clasificacion_id="vip",
                creado_por=self.admin,
                actualizado_por=self.admin,
            )
            connection.check_constraints()

    def test_crear_cliente_no_crea_usuario_y_muestra_integraciones_no_disponibles(self):
        usuarios = ModeloUsuario.objects.count()
        respuesta = self.crear()
        self.assertEqual(respuesta.status_code, 201)
        self.assertEqual(ModeloUsuario.objects.count(), usuarios)
        self.assertEqual(respuesta.data["nombre_negocio"], "Cotillón María")
        cliente_id = respuesta.data["id_cliente"]
        detalle = self.client.get(f"/api/clients/clientes/{cliente_id}/", **self.auth())
        self.assertEqual(detalle.status_code, 200)
        self.assertEqual(detalle.data["integraciones"]["saldo"]["mensaje"], "Información no disponible")
        self.assertTrue(ModeloAuditoriaAcceso.objects.filter(tipo_evento="CREACION_CLIENTE").exists())

    def test_limites_crediticios_tienen_valores_estandar_y_cambio_auditado(self):
        creado = self.crear(
            estado_credito="habilitado", limite_creditos_activos=8, limite_credito_bs="9000.00"
        )
        cliente_id = creado.data["id_cliente"]
        self.assertEqual(creado.data["estado_credito"], "suspendido")
        self.assertEqual(creado.data["limite_creditos_activos"], 2)
        self.assertEqual(creado.data["limite_credito_bs"], "5000.00")

        actualizado = self.client.patch(
            f"/api/clients/clientes/{cliente_id}/limites-credito/",
            {"limite_creditos_activos": 3, "limite_credito_bs": "7500.00", "motivo": "Buen historial de pagos"},
            format="json", **self.auth(),
        )
        self.assertEqual(actualizado.status_code, 200)
        self.assertEqual(actualizado.data["limite_creditos_activos"], 3)
        self.assertEqual(actualizado.data["limite_credito_bs"], "7500.00")
        self.assertTrue(ModeloAuditoriaAcceso.objects.filter(
            tipo_evento="CREDITO_CLIENTE", detalle__contains="Buen historial de pagos"
        ).exists())

        fuera = self.client.patch(
            f"/api/clients/clientes/{cliente_id}/limites-credito/",
            {"limite_creditos_activos": 4, "limite_credito_bs": "10000.01", "motivo": "Solicitud especial"},
            format="json", **self.auth(),
        )
        self.assertEqual(fuera.status_code, 400)

    def test_ci_normalizada_evitar_duplicado_incluso_inactivo_y_contactos_pueden_repetirse(self):
        primero = self.crear()
        cliente_id = primero.data["id_cliente"]
        desactivar = self.client.patch(
            f"/api/clients/clientes/{cliente_id}/estado/",
            {"activo": False, "motivo": "Ficha duplicada encontrada"},
            format="json", **self.auth(),
        )
        repetido = self.crear(nombre_completo="Otra persona", ci="1 234 567 / 1a")
        compartido = self.crear(nombre_completo="Ana Quispe", ci="", telefono="70000001")
        self.assertEqual(desactivar.status_code, 200)
        self.assertEqual(repetido.status_code, 409)
        self.assertEqual(compartido.status_code, 201)

    def test_referencia_exige_nombre_y_telefono(self):
        incompleta = self.crear(ci="7654321", referencia_nombre="Juan", referencia_telefono="")
        completa = self.crear(
            nombre_completo="Pedro Flores", ci="7654322",
            referencia_nombre="Juan", referencia_telefono="71000000",
        )
        self.assertEqual(incompleta.status_code, 422)
        self.assertEqual(completa.status_code, 201)

    def test_descuentos_aceptan_limites_rechazan_fuera_y_controlan_concurrencia(self):
        actual = self.client.get("/api/clients/clientes/descuentos/", **self.auth())
        version = actual.data["version"]
        limites = self.client.put(
            "/api/clients/clientes/descuentos/",
            {"nuevo": "0.00", "fijo": "50.00", "version": version},
            format="json", **self.auth(),
        )
        fuera = self.client.put(
            "/api/clients/clientes/descuentos/",
            {"nuevo": "50.01", "fijo": "20.00", "version": limites.data["version"]},
            format="json", **self.auth(),
        )
        obsoleto = self.client.put(
            "/api/clients/clientes/descuentos/",
            {"nuevo": "10.00", "fijo": "20.00", "version": version},
            format="json", **self.auth(),
        )
        self.assertEqual(limites.status_code, 200)
        self.assertEqual(fuera.status_code, 400)
        self.assertEqual(obsoleto.status_code, 409)

    def test_busqueda_permisos_y_cambio_credito_auditado(self):
        creado = self.crear(nombre_completo="Carlos Mendoza", ci="998877", telefono="76543210")
        cliente_id = creado.data["id_cliente"]
        buscar = self.client.get("/api/clients/clientes/?q=76543210", **self.auth())
        denegado = self.client.get("/api/clients/clientes/", **self.auth(self.encargado))
        credito = self.client.patch(
            f"/api/clients/clientes/{cliente_id}/credito/",
            {"estado_credito": "habilitado", "motivo": "Autorización de la propietaria"},
            format="json", **self.auth(),
        )
        self.assertEqual(buscar.status_code, 200)
        self.assertEqual(buscar.data["total"], 1)
        self.assertEqual(denegado.status_code, 403)
        self.assertEqual(credito.status_code, 200)
        self.assertEqual(credito.data["estado_credito"], "habilitado")
        self.assertTrue(ModeloAuditoriaAcceso.objects.filter(tipo_evento="CREDITO_CLIENTE").exists())

    def test_busqueda_encuentra_nombre_del_negocio_y_permite_cliente_sin_negocio(self):
        con_negocio = self.crear(
            nombre_completo="Andrea Flores",
            nombre_negocio="Decoraciones Andrea",
            ci="778899",
        )
        sin_negocio = self.crear(
            nombre_completo="Mateo Terrazas",
            nombre_negocio="",
            ci="778900",
        )

        listado = self.client.get(
            "/api/clients/clientes/?q=Decoraciones%20Andrea",
            **self.auth(),
        )
        coincidencias = self.client.get(
            "/api/clients/clientes/coincidencias/?q=Decoraciones%20Andrea",
            **self.auth(),
        )
        actualizado = self.client.patch(
            f"/api/clients/clientes/{con_negocio.data['id_cliente']}/",
            {"nombre_negocio": "Cotillón Andrea"},
            format="json",
            **self.auth(),
        )
        detalle = self.client.get(
            f"/api/clients/clientes/{con_negocio.data['id_cliente']}/",
            **self.auth(),
        )

        self.assertEqual(con_negocio.status_code, 201)
        self.assertEqual(sin_negocio.status_code, 201)
        self.assertEqual(sin_negocio.data["nombre_negocio"], "")
        self.assertEqual(listado.data["total"], 1)
        self.assertEqual(listado.data["resultados"][0]["nombre_completo"], "Andrea Flores")
        self.assertEqual(coincidencias.data["coincidencias"][0]["nombre_negocio"], "Decoraciones Andrea")
        self.assertEqual(actualizado.status_code, 200)
        self.assertEqual(detalle.data["nombre_negocio"], "Cotillón Andrea")

    def test_busqueda_normaliza_ci_y_metricas_se_calculan_correctamente(self):
        self.crear(nombre_completo="Cliente con complemento", ci="1234567-1A")
        respuesta = self.client.get(
            "/api/clients/clientes/?q=1%20234%20567%20%2F%201a",
            **self.auth(),
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.data["total"], 1)
        self.assertEqual(respuesta.data["metricas"]["activos"], 1)

    def test_cambio_credito_repetido_es_idempotente_y_no_duplica_auditoria(self):
        creado = self.crear(ci="445566")
        cliente_id = creado.data["id_cliente"]
        url = f"/api/clients/clientes/{cliente_id}/credito/"
        datos = {
            "estado_credito": "habilitado",
            "motivo": "Autorizado por administración",
        }

        primero = self.client.patch(url, datos, format="json", **self.auth())
        segundo = self.client.patch(url, datos, format="json", **self.auth())

        self.assertEqual(primero.status_code, 200)
        self.assertEqual(segundo.status_code, 200)
        self.assertEqual(segundo.data["estado_credito"], "habilitado")
        self.assertEqual(
            ModeloAuditoriaAcceso.objects.filter(
                tipo_evento="CREDITO_CLIENTE",
                detalle__contains=f"Cliente #{cliente_id}",
            ).count(),
            1,
        )
