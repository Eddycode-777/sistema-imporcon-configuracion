from datetime import date
from decimal import Decimal

from django.test import SimpleTestCase

from apps.forecasting.application.dtos import (
    DistribucionManualFamiliaDTO,
    ParticipacionProductoDTO,
    SolicitudNecesidadCompraDTO,
)
from apps.forecasting.application.services import CalcularNecesidadCompraService
from apps.forecasting.domain.entities import (
    EstadoProductoPlanificacion,
    IngresoTransitoProducto,
    PresentacionCompraProducto,
    PronosticoFamiliaPlanificacion,
    ResultadoPlanificacionPronostico,
)
from apps.forecasting.domain.exceptions import PeriodoPronosticoInvalido


class ServicioPronosticoPlanificacionFalso:
    def ejecutar(self, solicitud):
        return ResultadoPlanificacionPronostico(
            fecha_estimada_llegada=solicitud.fecha_estimada_llegada,
            fecha_inicio_pronostico=date(2026, 11, 30),
            fecha_inicio_cobertura=date(2027, 2, 15),
            semanas_hasta_llegada=11,
            semanas_cobertura=solicitud.semanas_cobertura,
            resultados=tuple(
                PronosticoFamiliaPlanificacion(
                    familia=familia,
                    demanda_hasta_llegada=100,
                    demanda_cobertura=80,
                    limite_inferior=60,
                    limite_superior=110,
                    estado_modelo="favorable",
                    transformacion="original",
                    advertencias=(),
                    pronosticos_hasta_llegada=(),
                    pronosticos_cobertura=(),
                )
                for familia in solicitud.familias
            ),
        )


class RepositorioDatosPlanificacionFalso:
    def __init__(self, productos):
        self.productos = tuple(productos)

    def consultar(self, familias, fecha_inicio_cobertura, semanas_cobertura):
        return tuple(producto for producto in self.productos if producto.familia in familias)


def producto(
    producto_id,
    *,
    stock,
    reservado,
    minimo,
    ventas,
    factor,
    ingresos=(),
):
    return EstadoProductoPlanificacion(
        producto_id=producto_id,
        codigo_interno=f"PROD-{producto_id}",
        nombre=f"Producto {producto_id}",
        familia="GLOBOS_LATEX",
        stock_fisico=stock,
        cantidad_reservada=reservado,
        stock_minimo=minimo,
        ventas_comparables=ventas,
        ingresos_transito=tuple(ingresos),
        presentacion_compra=PresentacionCompraProducto(
            id_presentacion=producto_id,
            nombre=f"Caja x{factor}",
            factor_base=factor,
        ),
    )


class CalcularNecesidadCompraServiceTests(SimpleTestCase):
    def solicitud(self, manuales=()):
        return SolicitudNecesidadCompraDTO(
            fecha_estimada_llegada=date(2027, 2, 10),
            semanas_cobertura=4,
            familias=("GLOBOS_LATEX",),
            distribuciones_manuales=manuales,
        )

    def servicio(self, productos):
        return CalcularNecesidadCompraService(
            ServicioPronosticoPlanificacionFalso(),
            RepositorioDatosPlanificacionFalso(productos),
        )

    def test_calcula_stock_proyectado_necesidad_y_distribucion_historica(self):
        productos = (
            producto(
                1,
                stock=100,
                reservado=20,
                minimo=10,
                ventas=80,
                factor=10,
                ingresos=(
                    IngresoTransitoProducto(date(2027, 2, 10), 30),
                    IngresoTransitoProducto(date(2027, 2, 20), 5),
                ),
            ),
            producto(
                2,
                stock=50,
                reservado=10,
                minimo=5,
                ventas=20,
                factor=2,
                ingresos=(
                    IngresoTransitoProducto(date(2027, 2, 1), 20),
                    IngresoTransitoProducto(date(2027, 3, 1), 5),
                ),
            ),
        )

        resultado = self.servicio(productos).ejecutar(self.solicitud())
        recomendacion = resultado.recomendaciones[0]

        self.assertEqual(recomendacion.stock_fisico, 150)
        self.assertEqual(recomendacion.cantidad_reservada, 30)
        self.assertEqual(recomendacion.stock_disponible, 120)
        self.assertEqual(recomendacion.ingresos_antes_llegada, 50)
        self.assertEqual(recomendacion.stock_proyectado_llegada, 70)
        self.assertEqual(recomendacion.ingresos_durante_cobertura, 10)
        self.assertEqual(recomendacion.necesidad_recomendada_base, 15)
        self.assertEqual(recomendacion.origen_distribucion, "historial_ventas")
        self.assertEqual(recomendacion.suma_participacion, Decimal("100.0000"))

        primero, segundo = recomendacion.productos
        self.assertEqual(primero.participacion_porcentual, Decimal("80.0000"))
        self.assertEqual(primero.cantidad_objetivo_base, 12)
        self.assertEqual(primero.cantidad_presentaciones, 2)
        self.assertEqual(primero.cantidad_compra_base, 20)
        self.assertEqual(primero.excedente_empaque_base, 8)
        self.assertEqual(segundo.participacion_porcentual, Decimal("20.0000"))
        self.assertEqual(segundo.cantidad_objetivo_base, 3)
        self.assertEqual(segundo.cantidad_presentaciones, 2)
        self.assertEqual(segundo.cantidad_compra_base, 4)

    def test_incluye_producto_nuevo_con_participacion_cero(self):
        resultado = self.servicio(
            (
                producto(1, stock=0, reservado=0, minimo=0, ventas=10, factor=1),
                producto(2, stock=0, reservado=0, minimo=0, ventas=0, factor=1),
            )
        ).ejecutar(self.solicitud())

        nuevo = resultado.recomendaciones[0].productos[1]
        self.assertTrue(nuevo.producto_nuevo_sin_historial)
        self.assertEqual(nuevo.participacion_porcentual, Decimal("0.0000"))
        self.assertEqual(nuevo.cantidad_objetivo_base, 0)

    def test_exige_distribucion_manual_si_no_hay_historial_suficiente(self):
        productos = (
            producto(1, stock=0, reservado=0, minimo=0, ventas=0, factor=10),
            producto(2, stock=0, reservado=0, minimo=0, ventas=0, factor=5),
        )

        recomendacion = self.servicio(productos).ejecutar(
            self.solicitud()
        ).recomendaciones[0]

        self.assertEqual(recomendacion.estado_calculo, "requiere_distribucion_manual")
        self.assertEqual(recomendacion.origen_distribucion, "pendiente_manual")
        self.assertEqual(recomendacion.suma_participacion, Decimal("0"))
        self.assertIsNone(recomendacion.productos[0].participacion_porcentual)
        self.assertIsNone(recomendacion.productos[0].cantidad_objetivo_base)

    def test_acepta_distribucion_manual_que_suma_cien(self):
        productos = (
            producto(1, stock=0, reservado=0, minimo=0, ventas=0, factor=10),
            producto(2, stock=0, reservado=0, minimo=0, ventas=0, factor=5),
        )
        manual = DistribucionManualFamiliaDTO(
            familia="GLOBOS_LATEX",
            participaciones=(
                ParticipacionProductoDTO(1, Decimal("60")),
                ParticipacionProductoDTO(2, Decimal("40")),
            ),
        )

        recomendacion = self.servicio(productos).ejecutar(
            self.solicitud((manual,))
        ).recomendaciones[0]

        self.assertEqual(recomendacion.estado_calculo, "calculada")
        self.assertEqual(recomendacion.origen_distribucion, "manual")
        self.assertEqual(recomendacion.suma_participacion, Decimal("100"))
        self.assertEqual(
            [item.cantidad_objetivo_base for item in recomendacion.productos],
            [48, 32],
        )

    def test_deficit_pronosticado_previo_es_alerta_y_no_aumenta_la_compra(self):
        recomendacion = self.servicio(
            (producto(1, stock=20, reservado=0, minimo=5, ventas=10, factor=1),)
        ).ejecutar(self.solicitud()).recomendaciones[0]

        self.assertEqual(recomendacion.stock_proyectado_llegada, -80)
        self.assertEqual(recomendacion.necesidad_recomendada_base, 85)
        self.assertTrue(
            any(
                "posible demanda no atendida" in item.lower()
                and "no se suma" in item.lower()
                for item in recomendacion.advertencias
            )
        )

    def test_no_inventa_stock_si_falta_apertura_de_inventario(self):
        recomendacion = self.servicio(
            (producto(1, stock=None, reservado=3, minimo=None, ventas=10, factor=1),)
        ).ejecutar(self.solicitud()).recomendaciones[0]

        self.assertEqual(recomendacion.estado_calculo, "datos_incompletos")
        self.assertIsNone(recomendacion.stock_fisico)
        self.assertIsNone(recomendacion.stock_disponible)
        self.assertIsNone(recomendacion.stock_proyectado_llegada)
        self.assertIsNone(recomendacion.necesidad_recomendada_base)
        self.assertTrue(any("sin apertura" in item.lower() for item in recomendacion.advertencias))

    def test_rechaza_porcentajes_que_no_suman_cien(self):
        manual = DistribucionManualFamiliaDTO(
            familia="GLOBOS_LATEX",
            participaciones=(ParticipacionProductoDTO(1, Decimal("99")),),
        )

        with self.assertRaises(PeriodoPronosticoInvalido):
            self.servicio(
                (producto(1, stock=0, reservado=0, minimo=0, ventas=0, factor=1),)
            ).ejecutar(self.solicitud((manual,)))

    def test_rechaza_distribucion_de_familia_no_solicitada(self):
        manual = DistribucionManualFamiliaDTO(
            familia="MESA_DESECHABLE",
            participaciones=(ParticipacionProductoDTO(1, Decimal("100")),),
        )

        with self.assertRaises(PeriodoPronosticoInvalido):
            self.servicio(
                (producto(1, stock=0, reservado=0, minimo=0, ventas=0, factor=1),)
            ).ejecutar(self.solicitud((manual,)))
