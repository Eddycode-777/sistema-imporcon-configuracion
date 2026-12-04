from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

import jwt
from django.conf import settings
from django.utils import timezone

from apps.supply.application.services.recepcion_service import RecepcionService
from apps.supply.domain.recepcion_exceptions import DatoRecepcionInvalidoError, RecepcionNoEditableError
from apps.supply.infrastructure.models import (
    ModeloAgenteCompra, ModeloContenedor, ModeloGrupoCarton, ModeloHistorialRecepcion,
    ModeloLineaPedido, ModeloPedido, ModeloRecepcionContenedor,
)
from apps.supply.infrastructure.recepcion_repository import RepositorioRecepcion
from apps.supply.infrastructure.servicios_infraestructura import UnitOfWorkDjango
from apps.supply.tests.base import BaseSupplyTest
from apps.security.infrastructure.audit_logger import RegistradorAuditoriaDual
from apps.security.infrastructure.models import ModeloAuditoriaAcceso


class TestRecepcion(BaseSupplyTest):
    def setUp(self):
        agente=ModeloAgenteCompra.objects.create(nombre="Agente")
        self.pedido=ModeloPedido.objects.create(id_agente=agente,numero_pedido="PED-R",estado="confirmado")
        self.contenedor=ModeloContenedor.objects.create(id_pedido=self.pedido,codigo_contenedor="C-1",numero_sello="S-1",buque="Buque",puerto_origen="China",puerto_destino="Arica",fecha_estimada_llegada=date.today()+timedelta(days=3))
        self.recepcion=ModeloRecepcionContenedor.objects.create(id_contenedor=self.contenedor)
        self.reloj=self._reloj_en(timezone.now().replace(microsecond=0))
        self.servicio=RecepcionService(RepositorioRecepcion(),self.reloj,UnitOfWorkDjango())

    def linea(self,cartones=None,grupo=None,estado="embarcada"):
        return ModeloLineaPedido.objects.create(id_pedido=self.pedido,descripcion_nueva="Vasos",cantidad=10,
            es_detalle_excel=True,estado_conciliacion="conciliada",estado_cumplimiento=estado,cartones=cartones,id_grupo_carton=grupo)

    def test_cajas_esperadas_cuenta_grupo_una_sola_vez(self):
        grupo=ModeloGrupoCarton.objects.create(id_pedido=self.pedido,cartones=5,pestana_origen="PL")
        self.linea(grupo=grupo); self.linea(grupo=grupo); self.linea(cartones=2)
        detalle=self.servicio.obtener(self.recepcion.pk)
        self.assertEqual(detalle["cajas_esperadas"],"7.00")

    def test_cartones_desconocidos_dejan_total_y_diferencia_incompletos(self):
        self.linea(cartones=None)
        self.servicio.registrar_conteo(self.recepcion.pk,4,self.usuario.pk)
        detalle=self.servicio.obtener(self.recepcion.pk)
        self.assertIsNone(detalle["cajas_esperadas"]); self.assertIsNone(detalle["diferencia_cajas"])

    def test_primer_conteo_inicia_y_correccion_conserva_historial(self):
        self.servicio.registrar_conteo(self.recepcion.pk,0,self.usuario.pk)
        self.recepcion.refresh_from_db(); self.assertEqual(self.recepcion.estado,"en_proceso")
        self.servicio.registrar_conteo(self.recepcion.pk,1,self.usuario.pk)
        self.assertEqual(ModeloHistorialRecepcion.objects.filter(accion="correccion_conteo").count(),1)

    def test_finalizacion_y_rectificacion_generan_auditoria_transaccional(self):
        servicio = RecepcionService(
            RepositorioRecepcion(), self.reloj, UnitOfWorkDjango(),
            RegistradorAuditoriaDual(),
        )
        linea = self.linea(cartones=1)
        servicio.registrar_conteo(self.recepcion.pk, 1, self.usuario.pk)
        incidencia = servicio.crear_incidencia(
            self.recepcion.pk,
            {"tipo": "danado", "id_linea_id": linea.pk, "piezas_afectadas": 2, "piezas_recuperadas": 1},
            self.usuario.pk,
        )
        servicio.finalizar(self.recepcion.pk, self.usuario.pk)
        servicio.rectificar_incidencia_finalizada(
            self.recepcion.pk, incidencia["id_incidencia"], {"nota": "Verificado"},
            self.usuario.pk, "Corrección documental",
        )
        eventos = ModeloAuditoriaAcceso.objects.filter(
            modulo="ABASTECIMIENTO", objeto_id=str(self.recepcion.pk),
        )
        self.assertEqual(eventos.filter(tipo_evento="RECEPCION_REGISTRADA").count(), 1)
        correccion = eventos.get(tipo_evento="RECEPCION_CORREGIDA")
        self.assertEqual(correccion.motivo, "Corrección documental")
        self.assertEqual(correccion.id_usuario_id, self.usuario.pk)

    def test_faltante_identificado_registra_unidades_no_utilizables(self):
        linea=self.linea(cartones=1)
        incidencia=self.servicio.crear_incidencia(self.recepcion.pk,{"tipo":"faltante","id_linea_id":linea.pk,"piezas_afectadas":3},self.usuario.pk)
        self.assertEqual(incidencia["piezas_recuperadas"],"0.000"); self.assertEqual(incidencia["piezas_perdidas"],"3.000")

    def test_incidencia_exige_producto_y_unidades(self):
        with self.assertRaises(DatoRecepcionInvalidoError):
            self.servicio.crear_incidencia(self.recepcion.pk,{"tipo":"danado"},self.usuario.pk)

    def test_incidencias_no_superan_cantidad_embarcada(self):
        linea=self.linea(cartones=1)
        self.servicio.crear_incidencia(self.recepcion.pk,{"tipo":"danado","id_linea_id":linea.pk,"piezas_afectadas":6,"piezas_recuperadas":1},self.usuario.pk)
        with self.assertRaisesMessage(DatoRecepcionInvalidoError,"no pueden superar"):
            self.servicio.crear_incidencia(self.recepcion.pk,{"tipo":"faltante","id_linea_id":linea.pk,"piezas_afectadas":5},self.usuario.pk)

    def test_solo_admite_detalle_embarcado_del_mismo_pedido(self):
        no_entregada=self.linea(estado="no_entregada")
        with self.assertRaises(DatoRecepcionInvalidoError):
            self.servicio.crear_incidencia(self.recepcion.pk,{"tipo":"danado","id_linea_id":no_entregada.pk},self.usuario.pk)

    def test_finalizada_bloquea_edicion_de_incidencias(self):
        linea=self.linea(cartones=1)
        self.servicio.registrar_conteo(self.recepcion.pk,1,self.usuario.pk)
        incidencia=self.servicio.crear_incidencia(self.recepcion.pk,{"tipo":"danado","id_linea_id":linea.pk,"piezas_afectadas":3,"piezas_recuperadas":1},self.usuario.pk)
        self.servicio.finalizar(self.recepcion.pk,self.usuario.pk)
        with self.assertRaises(RecepcionNoEditableError): self.servicio.actualizar_incidencia(self.recepcion.pk,incidencia["id_incidencia"],{"piezas_afectadas":4},self.usuario.pk,"corrección")
        with self.assertRaises(RecepcionNoEditableError):
            self.servicio.actualizar_incidencia(self.recepcion.pk,incidencia["id_incidencia"],{"nota":"Atendido"},self.usuario.pk)

    def test_recepcion_finalizada_no_se_reabre(self):
        self.servicio.registrar_conteo(self.recepcion.pk,0,self.usuario.pk)
        self.servicio.finalizar(self.recepcion.pk,self.usuario.pk)
        with self.assertRaisesMessage(RecepcionNoEditableError,"no se reabre"):
            self.servicio.reabrir(self.recepcion.pk,"Reconteo",self.usuario.pk)
        self.recepcion.refresh_from_db()
        self.assertEqual(self.recepcion.estado,"finalizada")
        self.assertIsNotNone(self.recepcion.fecha_finalizacion)
        self.assertFalse(ModeloHistorialRecepcion.objects.filter(accion="reapertura").exists())

    def test_finalizar_repetido_es_idempotente(self):
        self.servicio.registrar_conteo(self.recepcion.pk, 0, self.usuario.pk)
        primera = self.servicio.finalizar(self.recepcion.pk, self.usuario.pk)
        segunda = self.servicio.finalizar(self.recepcion.pk, self.usuario.pk)

        self.assertEqual(primera["estado"], "finalizada")
        self.assertEqual(segunda["estado"], "finalizada")
        self.assertEqual(
            ModeloHistorialRecepcion.objects.filter(accion="finalizacion").count(), 1
        )

    def test_propietaria_rectifica_incidencia_finalizada_sin_ingreso(self):
        linea=self.linea(cartones=1)
        self.servicio.registrar_conteo(self.recepcion.pk,1,self.usuario.pk)
        incidencia=self.servicio.crear_incidencia(self.recepcion.pk,{"tipo":"danado","id_linea_id":linea.pk,"piezas_afectadas":Decimal("10"),"piezas_recuperadas":Decimal("0")},self.usuario.pk)
        self.servicio.finalizar(self.recepcion.pk,self.usuario.pk)

        resultado=self.servicio.rectificar_incidencia_finalizada(
            self.recepcion.pk,incidencia["id_incidencia"],
            {"piezas_afectadas":Decimal("3"),"piezas_recuperadas":Decimal("1"),"nota":"Error de digitacion"},
            self.usuario.pk,"Se escribieron diez en lugar de tres.",
        )

        corregida=next(i for i in resultado["incidencias"] if i["id_incidencia"]==incidencia["id_incidencia"])
        self.assertEqual(corregida["piezas_afectadas"],"3.000")
        self.assertEqual(corregida["piezas_recuperadas"],"1.000")
        self.assertEqual(resultado["estado"],"finalizada")
        historial=ModeloHistorialRecepcion.objects.filter(accion="correccion_incidencia").latest("id_historial")
        self.assertEqual(historial.motivo,"Se escribieron diez en lugar de tres.")

    def test_rectificacion_se_bloquea_si_la_linea_ya_ingreso(self):
        linea=self.linea(cartones=1)
        self.servicio.registrar_conteo(self.recepcion.pk,1,self.usuario.pk)
        incidencia=self.servicio.crear_incidencia(self.recepcion.pk,{"tipo":"danado","id_linea_id":linea.pk,"piezas_afectadas":3,"piezas_recuperadas":0},self.usuario.pk)
        self.servicio.finalizar(self.recepcion.pk,self.usuario.pk)
        with patch.object(self.servicio.repo,"linea_tiene_ingreso",return_value=True):
            with self.assertRaisesMessage(RecepcionNoEditableError,"ya ingreso al inventario"):
                self.servicio.rectificar_incidencia_finalizada(
                    self.recepcion.pk,incidencia["id_incidencia"],
                    {"piezas_afectadas":2,"piezas_recuperadas":0},
                    self.usuario.pk,"Error detectado despues del ingreso.",
                )

    def test_encargado_no_puede_finalizar_por_api(self):
        self.servicio.registrar_conteo(self.recepcion.pk,0,self.usuario.pk)
        payload={"id_usuario":self.otro_usuario.pk,"username":self.otro_usuario.username,"nombre_rol":"ENCARGADO","tipo":"access","exp":timezone.now()+timedelta(hours=1)}
        token=jwt.encode(payload,settings.JWT_SECRET_KEY,algorithm="HS256")
        respuesta=self.client.post(f"/api/supply/recepciones/{self.recepcion.pk}/finalizar/",{},format="json",HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(respuesta.status_code,403)

    def test_encargado_puede_registrar_conteo_por_api(self):
        payload={"id_usuario":self.otro_usuario.pk,"username":self.otro_usuario.username,"nombre_rol":"ENCARGADO","tipo":"access","exp":timezone.now()+timedelta(hours=1)}
        token=jwt.encode(payload,settings.JWT_SECRET_KEY,algorithm="HS256")

        respuesta=self.client.patch(
            f"/api/supply/recepciones/{self.recepcion.pk}/conteo/",
            {"cajas_contadas": 3}, format="json",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )

        self.assertEqual(respuesta.status_code,200)
        self.recepcion.refresh_from_db()
        self.assertEqual(self.recepcion.cajas_contadas,3)
