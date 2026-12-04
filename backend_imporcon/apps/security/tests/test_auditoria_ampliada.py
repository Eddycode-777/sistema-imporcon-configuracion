from datetime import timedelta

import jwt
from django.conf import settings
from django.db import transaction
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.security.application.dtos.audit_dto import RegistrarEventoDTO
from apps.security.domain.constants import ResultadoEvento, SeveridadEvento, TipoEvento
from apps.security.infrastructure.audit_logger import RegistradorAuditoriaDual
from apps.security.infrastructure.models import ModeloAuditoriaAcceso, ModeloRol, ModeloUsuario


class AuditoriaAmpliadaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        admin_rol = ModeloRol.objects.create(nombre_rol="ADMINISTRADOR")
        encargado_rol = ModeloRol.objects.create(nombre_rol="ENCARGADO")
        cls.auxiliar_rol = ModeloRol.objects.get(nombre_rol="AUXILIAR")
        cls.admin = ModeloUsuario.objects.create(
            username="admin_auditoria", nombre_completo="Administradora",
            email="admin.audit@test.local", id_rol=admin_rol,
            estado_usuario="ACTIVO", email_verificado=True,
        )
        cls.encargado = ModeloUsuario.objects.create(
            username="encargado_auditoria", nombre_completo="Encargado",
            email="encargado.audit@test.local", id_rol=encargado_rol,
            estado_usuario="ACTIVO", email_verificado=True,
        )
        cls.auxiliar = ModeloUsuario.objects.create(
            username="auxiliar_auditoria", nombre_completo="Auxiliar",
            email="auxiliar.audit@test.local", id_rol=cls.auxiliar_rol,
            estado_usuario="ACTIVO", email_verificado=True,
        )

    def setUp(self):
        self.client = APIClient()

    @staticmethod
    def auth(usuario):
        token = jwt.encode({
            "id_usuario": usuario.pk,
            "username": usuario.username,
            "nombre_rol": usuario.id_rol.nombre_rol,
            "tipo": "access",
            "exp": timezone.now() + timedelta(hours=1),
        }, settings.JWT_SECRET_KEY, algorithm="HS256")
        return {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    def crear_evento(self, **cambios):
        datos = dict(
            tipo_evento=TipoEvento.PRODUCTO_MODIFICADO,
            severidad=SeveridadEvento.MEDIA,
            resultado=ResultadoEvento.EXITO,
            ip_origen="127.0.0.1",
            id_usuario=self.admin.pk,
            detalle="Producto modificado.",
            modulo="PRODUCTOS",
            tipo_objeto="PRODUCTO",
            objeto_id="42",
            cambios={"antes": {"nombre": "A"}, "despues": {"nombre": "B"}},
        )
        datos.update(cambios)
        RegistradorAuditoriaDual().registrar(RegistrarEventoDTO(**datos))

    def test_consulta_filtra_y_pagina_solo_para_administrador(self):
        self.crear_evento()
        self.crear_evento(objeto_id="43")
        respuesta = self.client.get(
            "/api/security/auditoria/?modulo=PRODUCTOS&objeto_id=42&pagina=1&por_pagina=1",
            **self.auth(self.admin),
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.data["total"], 1)
        self.assertEqual(respuesta.data["eventos"][0]["objeto_id"], "42")
        self.assertEqual(
            self.client.get("/api/security/auditoria/", **self.auth(self.encargado)).status_code,
            403,
        )
        self.assertEqual(
            self.client.get("/api/security/auditoria/", **self.auth(self.auxiliar)).status_code,
            403,
        )

    def test_api_de_auditoria_no_permite_crear_editar_ni_eliminar(self):
        cabeceras = self.auth(self.admin)
        self.assertEqual(self.client.post("/api/security/auditoria/", {}, format="json", **cabeceras).status_code, 405)
        self.assertEqual(self.client.put("/api/security/auditoria/", {}, format="json", **cabeceras).status_code, 405)
        self.assertEqual(self.client.patch("/api/security/auditoria/", {}, format="json", **cabeceras).status_code, 405)
        self.assertEqual(self.client.delete("/api/security/auditoria/", **cabeceras).status_code, 405)

    def test_filtro_por_rango_de_fechas_excluye_eventos_anteriores(self):
        self.crear_evento(objeto_id="historico")
        self.crear_evento(objeto_id="reciente")
        hace_diez_dias = timezone.now() - timedelta(days=10)
        ModeloAuditoriaAcceso.objects.filter(objeto_id="historico").update(
            fecha_hora=hace_diez_dias,
        )

        respuesta = self.client.get(
            "/api/security/auditoria/",
            {
                "fecha_desde": (timezone.now() - timedelta(days=1)).isoformat(),
                "fecha_hasta": (timezone.now() + timedelta(minutes=1)).isoformat(),
            },
            **self.auth(self.admin),
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.data["total"], 1)
        self.assertEqual(respuesta.data["eventos"][0]["objeto_id"], "reciente")

    def test_cambio_de_rol_identifica_actor_usuario_y_roles(self):
        respuesta = self.client.patch(
            f"/api/security/usuarios/{self.encargado.pk}/",
            {"id_rol": self.auxiliar_rol.pk}, format="json", **self.auth(self.admin),
        )
        self.assertEqual(respuesta.status_code, 200)
        evento = ModeloAuditoriaAcceso.objects.get(tipo_evento="CAMBIO_ROL")
        self.assertEqual(evento.id_usuario_id, self.admin.pk)
        self.assertEqual(evento.objeto_id, str(self.encargado.pk))
        self.assertEqual(evento.cambios["antes"]["id_rol"], self.encargado.id_rol_id)
        self.assertEqual(evento.cambios["despues"]["id_rol"], self.auxiliar_rol.pk)

    def test_evento_estricto_se_revierte_con_la_operacion(self):
        try:
            with transaction.atomic():
                self.crear_evento(exigir_persistencia=True, objeto_id="rollback")
                raise RuntimeError("operación revertida")
        except RuntimeError:
            pass
        self.assertFalse(ModeloAuditoriaAcceso.objects.filter(objeto_id="rollback").exists())

    def test_campos_estructurados_excluyen_secretos(self):
        self.crear_evento(cambios={
            "nombre": "Visible", "password": "no-guardar",
            "anidado": {"codigo_otp": "123456", "estado": "ACTIVO"},
        })
        evento = ModeloAuditoriaAcceso.objects.get(objeto_id="42")
        self.assertEqual(evento.cambios, {"nombre": "Visible", "anidado": {"estado": "ACTIVO"}})

    def test_evento_anterior_sin_campos_ampliados_sigue_consultable(self):
        evento = ModeloAuditoriaAcceso.objects.create(
            id_usuario=self.admin, tipo_evento="LOGIN", severidad="BAJA",
            resultado="EXITO", detalle="Evento anterior.",
        )
        respuesta = self.client.get("/api/security/auditoria/", **self.auth(self.admin))
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn(evento.pk, [item["id_evento"] for item in respuesta.data["eventos"]])
