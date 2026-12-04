from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch

import jwt
from django.conf import settings
from django.test import SimpleTestCase
from rest_framework.test import APIClient

from apps.forecasting.domain.entities import (
    BorradorPedidoCreado,
    DistribucionProductoCompra,
    PlanificacionCompraGuardada,
    PronosticoFamiliaPlanificacion,
    PronosticoSemanal,
    RecomendacionCompraFamilia,
    ResultadoNecesidadCompra,
    ResultadoPlanificacionPronostico,
    ResultadoPronostico,
)
from decimal import Decimal


class ServicioPronosticoFalso:
    def ejecutar(self, solicitud):
        return ResultadoPronostico(
            familia=solicitud.familia,
            transformacion="original",
            estado_modelo="cautela",
            origen_datos="sintetico_demo",
            fecha_corte_modelo=date(2026, 11, 23),
            total_demanda_estimada=42000,
            advertencias=("Modelo demostrativo.",),
            pronosticos=(
                PronosticoSemanal(date(2026, 11, 30), 42000, 28000, 57000),
            ),
        )


class ServicioPlanificacionFalso:
    def ejecutar(self, solicitud):
        semana = PronosticoSemanal(date(2027, 2, 15), 25000, 19000, 33000)
        return ResultadoPlanificacionPronostico(
            fecha_estimada_llegada=solicitud.fecha_estimada_llegada,
            fecha_inicio_pronostico=date(2026, 11, 30),
            fecha_inicio_cobertura=date(2027, 2, 15),
            semanas_hasta_llegada=11,
            semanas_cobertura=solicitud.semanas_cobertura,
            resultados=(
                PronosticoFamiliaPlanificacion(
                    familia="GLOBOS_LATEX",
                    demanda_hasta_llegada=42000,
                    demanda_cobertura=25000,
                    limite_inferior=19000,
                    limite_superior=33000,
                    estado_modelo="favorable",
                    transformacion="original",
                    advertencias=(),
                    pronosticos_hasta_llegada=(),
                    pronosticos_cobertura=(semana,),
                ),
            ),
        )


class ServicioNecesidadCompraFalso:
    def ejecutar(self, solicitud):
        return ResultadoNecesidadCompra(
            fecha_estimada_llegada=solicitud.fecha_estimada_llegada,
            fecha_inicio_pronostico=date(2026, 11, 30),
            fecha_inicio_cobertura=date(2027, 2, 15),
            semanas_cobertura=solicitud.semanas_cobertura,
            recomendaciones=(
                RecomendacionCompraFamilia(
                    familia="GLOBOS_LATEX",
                    demanda_hasta_llegada=100,
                    demanda_cobertura=80,
                    stock_fisico=150,
                    cantidad_reservada=30,
                    stock_disponible=120,
                    stock_minimo=15,
                    ingresos_antes_llegada=50,
                    ingresos_durante_cobertura=10,
                    stock_proyectado_llegada=70,
                    necesidad_recomendada_base=15,
                    estado_modelo="favorable",
                    estado_calculo="calculada",
                    origen_distribucion="manual",
                    suma_participacion=Decimal("100"),
                    advertencias=(),
                    productos=(
                        DistribucionProductoCompra(
                            producto_id=1,
                            codigo_interno="PROD-1",
                            nombre="Globo rojo",
                            ventas_comparables=0,
                            producto_nuevo_sin_historial=True,
                            participacion_porcentual=Decimal("100"),
                            cantidad_objetivo_base=15,
                            presentacion_id=2,
                            presentacion_nombre="Bolsa x10",
                            factor_base=10,
                            cantidad_presentaciones=2,
                            cantidad_compra_base=20,
                            excedente_empaque_base=5,
                        ),
                    ),
                ),
            ),
        )


class ServicioGuardarPlanificacionFalso:
    def ejecutar(self, solicitud):
        resultado = ServicioNecesidadCompraFalso().ejecutar(solicitud)
        return PlanificacionCompraGuardada(
            id_planificacion=9,
            escenario=solicitud.escenario,
            estado="guardada",
            creada_en="2026-11-13T16:00:00-04:00",
            pedido_borrador_id=None,
            resultado=resultado,
        )


class ServicioCrearBorradorFalso:
    def ejecutar(self, solicitud):
        return BorradorPedidoCreado(
            id_planificacion=solicitud.planificacion_id,
            id_pedido=44,
            numero_pedido="PED-0044",
            estado="en_preparacion",
            origen="planificacion_predictiva",
            creado_ahora=True,
        )


class PronosticoAPITests(SimpleTestCase):
    def setUp(self):
        self.client = APIClient()

    @staticmethod
    def auth():
        token = jwt.encode(
            {
                "id_usuario": 1,
                "nombre_rol": "ADMINISTRADOR",
                "tipo": "access",
                "exp": datetime.now(timezone.utc) + timedelta(hours=1),
            },
            settings.JWT_SECRET_KEY,
            algorithm="HS256",
        )
        return {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    def test_endpoint_es_autenticado(self):
        respuesta = self.client.post(
            "/api/forecasting/pronosticos/",
            {"familia": "GLOBOS_LATEX", "fecha_desde": "2026-11-30", "semanas": 1},
            format="json",
        )
        self.assertEqual(respuesta.status_code, 403)

    def test_listado_modelos_expone_wape_y_sesgo_del_paquete(self):
        respuesta = self.client.get(
            "/api/forecasting/modelos/",
            **self.auth(),
        )

        self.assertEqual(respuesta.status_code, 200)
        globos = next(
            item for item in respuesta.data if item["familia"] == "GLOBOS_LATEX"
        )
        self.assertAlmostEqual(float(globos["wape"]), 26.7560, places=3)
        self.assertAlmostEqual(float(globos["sesgo"]), 9.4596, places=3)

    @patch(
        "apps.forecasting.presentation.views.servicio_generar_pronostico",
        return_value=ServicioPronosticoFalso(),
    )
    def test_endpoint_devuelve_el_contrato_para_angular(self, _servicio):
        respuesta = self.client.post(
            "/api/forecasting/pronosticos/",
            {"familia": "GLOBOS_LATEX", "fecha_desde": "2026-11-30", "semanas": 1},
            format="json",
            **self.auth(),
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.data["familia"], "GLOBOS_LATEX")
        self.assertEqual(respuesta.data["total_demanda_estimada"], 42000)
        self.assertEqual(respuesta.data["pronosticos"][0]["limite_superior"], 57000)

    def test_serializer_rechaza_horizonte_excesivo(self):
        respuesta = self.client.post(
            "/api/forecasting/pronosticos/",
            {"familia": "GLOBOS_LATEX", "fecha_desde": "2026-11-30", "semanas": 53},
            format="json",
            **self.auth(),
        )
        self.assertEqual(respuesta.status_code, 400)

    @patch(
        "apps.forecasting.presentation.views.servicio_generar_planificacion",
        return_value=ServicioPlanificacionFalso(),
    )
    def test_endpoint_planificacion_devuelve_demanda_e_intervalos(self, _servicio):
        respuesta = self.client.post(
            "/api/forecasting/pronosticos/planificacion/",
            {
                "fecha_estimada_llegada": "2027-02-10",
                "semanas_cobertura": 4,
                "familias": ["GLOBOS_LATEX"],
            },
            format="json",
            **self.auth(),
        )

        self.assertEqual(respuesta.status_code, 200)
        familia = respuesta.data["resultados"][0]
        self.assertEqual(familia["demanda_hasta_llegada"], 42000)
        self.assertEqual(familia["demanda_cobertura"], 25000)
        self.assertEqual(familia["limite_superior"], 33000)
        self.assertEqual(familia["estado_modelo"], "favorable")

    def test_endpoint_necesidad_compra_es_autenticado(self):
        respuesta = self.client.post(
            "/api/forecasting/necesidades-compra/",
            {
                "fecha_estimada_llegada": "2027-02-10",
                "semanas_cobertura": 4,
                "familias": ["GLOBOS_LATEX"],
            },
            format="json",
        )

        self.assertEqual(respuesta.status_code, 403)

    @patch(
        "apps.forecasting.presentation.views.servicio_calcular_necesidad_compra",
        return_value=ServicioNecesidadCompraFalso(),
    )
    def test_endpoint_necesidad_compra_devuelve_lista_editable(self, _servicio):
        respuesta = self.client.post(
            "/api/forecasting/necesidades-compra/",
            {
                "fecha_estimada_llegada": "2027-02-10",
                "semanas_cobertura": 4,
                "familias": ["GLOBOS_LATEX"],
                "distribuciones_manuales": [
                    {
                        "familia": "GLOBOS_LATEX",
                        "participaciones": [{"producto_id": 1, "porcentaje": "100.0000"}],
                    }
                ],
            },
            format="json",
            **self.auth(),
        )

        self.assertEqual(respuesta.status_code, 200)
        recomendacion = respuesta.data["recomendaciones"][0]
        self.assertEqual(recomendacion["necesidad_recomendada_base"], 15)
        self.assertEqual(recomendacion["origen_distribucion"], "manual")
        self.assertEqual(recomendacion["suma_participacion"], "100.0000")
        self.assertEqual(recomendacion["productos"][0]["cantidad_presentaciones"], 2)
        self.assertEqual(recomendacion["productos"][0]["cantidad_compra_base"], 20)
    PlanificacionCompraGuardada,

    @patch(
        "apps.forecasting.presentation.views.servicio_guardar_planificacion",
        return_value=ServicioGuardarPlanificacionFalso(),
    )
    def test_guarda_planificacion_con_escenario(self, _servicio):
        respuesta = self.client.post(
            "/api/forecasting/planificaciones/",
            {
                "fecha_estimada_llegada": "2027-02-10",
                "semanas_cobertura": 4,
                "familias": ["GLOBOS_LATEX"],
                "escenario": "esperado",
            },
            format="json",
            **self.auth(),
        )

        self.assertEqual(respuesta.status_code, 201)
        self.assertEqual(respuesta.data["id_planificacion"], 9)
        self.assertEqual(respuesta.data["estado"], "guardada")

    @patch(
        "apps.forecasting.presentation.views.servicio_crear_borrador_pedido",
        return_value=ServicioCrearBorradorFalso(),
    )
    def test_crea_borrador_en_preparacion_desde_planificacion(self, _servicio):
        respuesta = self.client.post(
            "/api/forecasting/planificaciones/9/crear-borrador-pedido/",
            {
                "agente_compra_id": 3,
                "clave_idempotencia": "doble-clic-plan-0009",
            },
            format="json",
            **self.auth(),
        )

        self.assertEqual(respuesta.status_code, 201)
        self.assertEqual(respuesta.data["estado"], "en_preparacion")
        self.assertEqual(respuesta.data["origen"], "planificacion_predictiva")
        self.assertEqual(respuesta.data["id_pedido"], 44)

    def test_crear_borrador_requiere_autenticacion(self):
        respuesta = self.client.post(
            "/api/forecasting/planificaciones/9/crear-borrador-pedido/",
            {
                "agente_compra_id": 3,
                "clave_idempotencia": "borrador-sin-autenticacion",
            },
            format="json",
        )

        self.assertEqual(respuesta.status_code, 403)
