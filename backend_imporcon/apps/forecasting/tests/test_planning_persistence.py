from datetime import date
from decimal import Decimal

from apps.catalog.application.dtos import CategoriaDTO, PresentacionDTO, ProductoDTO
from apps.catalog.infrastructure.models import ModeloProducto
from apps.catalog.tests.base import BaseCatalogoTest
from apps.forecasting.domain.entities import (
    DistribucionProductoCompra,
    RecomendacionCompraFamilia,
    ResultadoNecesidadCompra,
)
from apps.forecasting.infrastructure.models import (
    ModeloEjecucionPredictiva,
    ModeloFamiliaPredictiva,
    ModeloPlanificacionCompra,
    ModeloPlanificacionFamilia,
    ModeloPlanificacionProducto,
)
from apps.forecasting.domain.exceptions import PlanificacionCompraIncompleta
from apps.forecasting.infrastructure.planning_persistence import _servicio_pedidos
from apps.forecasting.infrastructure.planning_persistence import (
    CreadorBorradorPedidoAbastecimiento,
    RepositorioPlanificacionesCompra,
)
from apps.supply.infrastructure.models import (
    ModeloAgenteCompra,
    ModeloLineaPedido,
    ModeloPedido,
)


class PersistenciaPlanificacionPredictivaTests(BaseCatalogoTest):
    def setUp(self):
        super().setUp()
        self.familia, _ = ModeloFamiliaPredictiva.objects.get_or_create(
            codigo="GLOBOS_LATEX",
            defaults={"nombre": "Globos de latex", "activa": True},
        )
        categoria = self.servicio.crear_categoria(CategoriaDTO("Planificación"))
        producto = self.servicio.crear_producto(
            ProductoDTO("Globo azul", categoria["id_categoria"], "Bolsa")
        )
        self.producto_id = producto["id_producto"]
        self.base_id = producto["presentacion_base"]["id_presentacion"]
        ModeloProducto.objects.filter(pk=self.producto_id).update(
            familia_predictiva=self.familia
        )
        actualizado = self.servicio.crear_presentacion(
            self.producto_id,
            PresentacionDTO("Caja", self.base_id, 10),
        )
        self.caja_id = next(
            item["id_presentacion"]
            for item in actualizado["presentaciones"]
            if item["nombre"] == "Caja"
        )
        self.agente = ModeloAgenteCompra.objects.create(nombre="Agente predictivo")

    def resultado(self):
        producto = ModeloProducto.objects.get(pk=self.producto_id)
        return ResultadoNecesidadCompra(
            fecha_estimada_llegada=date(2027, 2, 10),
            fecha_inicio_pronostico=date(2026, 11, 30),
            fecha_inicio_cobertura=date(2027, 2, 15),
            semanas_cobertura=4,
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
                    advertencias=("Datos sintéticos de demostración.",),
                    productos=(
                        DistribucionProductoCompra(
                            producto_id=producto.pk,
                            codigo_interno=producto.codigo_interno,
                            nombre=producto.nombre,
                            ventas_comparables=0,
                            producto_nuevo_sin_historial=True,
                            participacion_porcentual=Decimal("100"),
                            cantidad_objetivo_base=15,
                            presentacion_id=self.caja_id,
                            presentacion_nombre="Caja",
                            factor_base=10,
                            cantidad_presentaciones=2,
                            cantidad_compra_base=20,
                            excedente_empaque_base=5,
                        ),
                    ),
                ),
            ),
        )

    @staticmethod
    def trazabilidad():
        return {
            "identificador_paquete": "a" * 64,
            "version_dataset": "demanda_demo_v2",
            "origen_datos": "sintetico_demo",
            "fecha_corte": date(2026, 11, 23),
            "fecha_entrenamiento": "2026-11-13T15:00:20-04:00",
            "parametros": {"GLOBOS_LATEX": {"transformacion": "original"}},
            "metricas": {"GLOBOS_LATEX": {"WAPE": 49.6}},
            "artefactos": {"modelos": {"GLOBOS_LATEX": {"sha256_modelo": "b" * 64}}},
        }

    def test_guarda_estructura_normalizada_y_recupera_snapshot(self):
        guardada = RepositorioPlanificacionesCompra().guardar(
            self.resultado(), "esperado", self.admin.pk, self.trazabilidad()
        )

        self.assertEqual(ModeloPlanificacionCompra.objects.count(), 1)
        self.assertEqual(ModeloPlanificacionFamilia.objects.count(), 1)
        self.assertEqual(ModeloPlanificacionProducto.objects.count(), 1)
        self.assertEqual(guardada.resultado.recomendaciones[0].necesidad_recomendada_base, 15)
        self.assertEqual(guardada.resultado.recomendaciones[0].productos[0].factor_base, 10)

    def test_guarda_trazabilidad_del_paquete_sin_cambiar_respuesta_publica(self):
        guardada = RepositorioPlanificacionesCompra().guardar(
            self.resultado(), "esperado", self.admin.pk, self.trazabilidad()
        )

        ejecucion = ModeloEjecucionPredictiva.objects.get()
        planificacion = ModeloPlanificacionCompra.objects.get(pk=guardada.id_planificacion)
        self.assertEqual(planificacion.ejecucion_predictiva_id, ejecucion.pk)
        self.assertEqual(ejecucion.version_dataset, "demanda_demo_v2")
        self.assertEqual(ejecucion.configuracion["GLOBOS_LATEX"]["transformacion"], "original")
        self.assertEqual(ejecucion.parametros_ejecucion["escenario"], "esperado")

    def test_rechaza_presentacion_que_no_pertenece_al_producto_planificado(self):
        categoria = self.servicio.crear_categoria(CategoriaDTO("Otra familia visual"))
        otro = self.servicio.crear_producto(
            ProductoDTO("Plato incompatible", categoria["id_categoria"], "Pieza")
        )
        resultado = self.resultado()
        producto = resultado.recomendaciones[0].productos[0]
        producto_invalido = DistribucionProductoCompra(
            producto_id=producto.producto_id,
            codigo_interno=producto.codigo_interno,
            nombre=producto.nombre,
            ventas_comparables=producto.ventas_comparables,
            producto_nuevo_sin_historial=producto.producto_nuevo_sin_historial,
            participacion_porcentual=producto.participacion_porcentual,
            cantidad_objetivo_base=producto.cantidad_objetivo_base,
            presentacion_id=otro["presentacion_base"]["id_presentacion"],
            presentacion_nombre=otro["presentacion_base"]["nombre"],
            factor_base=producto.factor_base,
            cantidad_presentaciones=producto.cantidad_presentaciones,
            cantidad_compra_base=producto.cantidad_compra_base,
            excedente_empaque_base=producto.excedente_empaque_base,
        )
        recomendacion = resultado.recomendaciones[0]
        invalido = ResultadoNecesidadCompra(
            fecha_estimada_llegada=resultado.fecha_estimada_llegada,
            fecha_inicio_pronostico=resultado.fecha_inicio_pronostico,
            fecha_inicio_cobertura=resultado.fecha_inicio_cobertura,
            semanas_cobertura=resultado.semanas_cobertura,
            recomendaciones=(RecomendacionCompraFamilia(
                familia=recomendacion.familia,
                demanda_hasta_llegada=recomendacion.demanda_hasta_llegada,
                demanda_cobertura=recomendacion.demanda_cobertura,
                stock_fisico=recomendacion.stock_fisico,
                cantidad_reservada=recomendacion.cantidad_reservada,
                stock_disponible=recomendacion.stock_disponible,
                stock_minimo=recomendacion.stock_minimo,
                ingresos_antes_llegada=recomendacion.ingresos_antes_llegada,
                ingresos_durante_cobertura=recomendacion.ingresos_durante_cobertura,
                stock_proyectado_llegada=recomendacion.stock_proyectado_llegada,
                necesidad_recomendada_base=recomendacion.necesidad_recomendada_base,
                estado_modelo=recomendacion.estado_modelo,
                estado_calculo=recomendacion.estado_calculo,
                origen_distribucion=recomendacion.origen_distribucion,
                suma_participacion=recomendacion.suma_participacion,
                advertencias=recomendacion.advertencias,
                productos=(producto_invalido,),
            ),),
        )

        with self.assertRaisesMessage(PlanificacionCompraIncompleta,"no pertenece"):
            RepositorioPlanificacionesCompra().guardar(
                invalido,"esperado",self.admin.pk,self.trazabilidad()
            )
        self.assertFalse(ModeloPlanificacionCompra.objects.exists())

    def test_crea_borrador_editable_una_sola_vez_por_doble_click(self):
        guardada = RepositorioPlanificacionesCompra().guardar(
            self.resultado(), "esperado", self.admin.pk, self.trazabilidad()
        )
        creador = CreadorBorradorPedidoAbastecimiento()

        primero = creador.crear(
            guardada.id_planificacion,
            self.agente.pk,
            "clic-planificacion-0001",
            self.admin.pk,
        )
        segundo = creador.crear(
            guardada.id_planificacion,
            self.agente.pk,
            "clic-planificacion-0001",
            self.admin.pk,
        )

        self.assertTrue(primero.creado_ahora)
        self.assertFalse(segundo.creado_ahora)
        self.assertEqual(primero.id_pedido, segundo.id_pedido)
        self.assertEqual(ModeloPedido.objects.count(), 1)
        self.assertEqual(ModeloLineaPedido.objects.count(), 1)
        pedido = ModeloPedido.objects.get()
        linea = ModeloLineaPedido.objects.get()
        self.assertEqual(pedido.estado, "en_preparacion")
        self.assertEqual(pedido.origen, "planificacion_predictiva")
        self.assertEqual(linea.producto_id, self.producto_id)
        self.assertEqual(linea.cantidad, Decimal("2"))
        self.assertEqual(linea.unidad_texto, "Caja")
        self.assertIsNone(linea.id_proveedor_id)
        self.assertIsNone(linea.precio_unitario_rmb)
        self.assertEqual(
            ModeloPlanificacionCompra.objects.get().pedido_borrador_id,
            pedido.pk,
        )

    def test_borrador_predictivo_permite_eliminar_linea_y_conserva_snapshot(self):
        guardada = RepositorioPlanificacionesCompra().guardar(
            self.resultado(), "esperado", self.admin.pk, self.trazabilidad()
        )
        creado = CreadorBorradorPedidoAbastecimiento().crear(
            guardada.id_planificacion,
            self.agente.pk,
            "eliminar-linea-predictiva-0001",
            self.admin.pk,
        )
        linea = ModeloLineaPedido.objects.get(id_pedido_id=creado.id_pedido)

        _servicio_pedidos().eliminar_linea(linea.pk)

        self.assertFalse(ModeloLineaPedido.objects.filter(pk=linea.pk).exists())
        snapshot = ModeloPlanificacionProducto.objects.get()
        self.assertIsNone(snapshot.linea_pedido_id)
        self.assertEqual(snapshot.cantidad_compra_base, 20)
