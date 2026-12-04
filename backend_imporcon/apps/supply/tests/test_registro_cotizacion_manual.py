"""Pruebas del atajo para acuerdos que la propietaria ya confirmó."""

from decimal import Decimal

from apps.supply.application.dtos.cotizacion_dto import RegistrarCotizacionManualDTO
from apps.supply.application.services.registro_cotizacion_manual_service import (
    RegistroCotizacionManualService,
)
from apps.supply.domain.exceptions import OperacionNoPermitidaError
from apps.supply.infrastructure.models import (
    ModeloEnvioSolicitudCotizacion,
    ModeloItemCotizacion,
    ModeloLineaPedido,
    ModeloSolicitudCotizacion,
)
from apps.supply.infrastructure.servicios_infraestructura import UnitOfWorkDjango
from apps.supply.tests.test_ciclo_cotizacion import BaseCotizacionTest
from apps.catalog.infrastructure.models import ModeloCategoria, ModeloProducto


class TestRegistroCotizacionManual(BaseCotizacionTest):

    def setUp(self):
        super().setUp()
        self.registro = RegistroCotizacionManualService(
            pedido_service=self.servicio_pedido,
            cotizacion_service=self.servicio,
            uow=UnitOfWorkDjango(),
        )

    def test_producto_nuevo_queda_aprobado_en_agregados_y_sin_envio(self):
        resultado = self.registro.registrar(
            RegistrarCotizacionManualDTO(
                id_pedido=self.pedido.id_pedido,
                tipo="nuevo_producto",
                descripcion_nueva="Abridor metálico",
                cantidad=Decimal("25"),
                unidad="unidades",
                precio_unitario_rmb=Decimal("8.5000"),
                proveedor_texto="D3-7966",
                observacion="Modelo grande",
            ),
            usuario_id=self.usuario.id_usuario,
        )

        self.assertEqual(resultado.solicitud.estado, "cerrada")
        linea = ModeloLineaPedido.objects.get(descripcion_nueva="Abridor metálico")
        self.assertTrue(linea.agregada_post_gestion)
        self.assertEqual(linea.estado_incorporacion, "aprobada")
        self.assertEqual(linea.cantidad, Decimal("25"))
        self.assertEqual(linea.precio_unitario_rmb, Decimal("8.5000"))
        self.assertEqual(linea.proveedor_texto, "D3-7966")
        self.assertFalse(ModeloEnvioSolicitudCotizacion.objects.exists())

    def test_compra_separada_copia_identidad_de_producto_existente(self):
        categoria = ModeloCategoria.objects.create(nombre="Descartables")
        producto = ModeloProducto.objects.create(
            codigo_interno="IMP-P-SUPPLY",
            nombre="Vasos descartables",
            categoria=categoria,
        )
        ModeloLineaPedido.objects.filter(
            id_linea=self.linea_vasos.id_linea
        ).update(producto_id=producto.id_producto)

        self.registro.registrar(
            RegistrarCotizacionManualDTO(
                id_pedido=self.pedido.id_pedido,
                tipo="nuevo_producto",
                id_linea=self.linea_vasos.id_linea,
                descripcion_nueva="No debe reemplazar al producto elegido",
                producto_id=999,
                cantidad=Decimal("20"),
                unidad="cajas",
                precio_unitario_rmb=Decimal("2.7500"),
                proveedor_texto="Proveedor alternativo",
            ),
            usuario_id=self.usuario.id_usuario,
        )

        original = ModeloLineaPedido.objects.get(id_linea=self.linea_vasos.id_linea)
        separada = ModeloLineaPedido.objects.exclude(
            id_linea=self.linea_vasos.id_linea
        ).get(producto_id=producto.id_producto)
        self.assertEqual(original.cantidad, Decimal("5000"))
        self.assertEqual(original.precio_unitario_rmb, Decimal("3.5000"))
        self.assertEqual(separada.descripcion_nueva, "Vasos descartables 500ml")
        self.assertEqual(separada.cantidad, Decimal("20"))
        self.assertEqual(separada.precio_unitario_rmb, Decimal("2.7500"))
        self.assertEqual(separada.proveedor_texto, "Proveedor alternativo")
        self.assertTrue(separada.agregada_post_gestion)
        self.assertEqual(separada.estado_incorporacion, "aprobada")

    def test_aumento_suma_en_la_misma_linea_y_no_crea_producto_agregado(self):
        cantidad_inicial = self.linea_vasos.cantidad
        resultado = self.registro.registrar(
            RegistrarCotizacionManualDTO(
                id_pedido=self.pedido.id_pedido,
                tipo="aumento_cantidad",
                id_linea=self.linea_vasos.id_linea,
                cantidad=Decimal("250"),
                unidad="unidades",
                precio_unitario_rmb=Decimal("3.5000"),
            ),
            usuario_id=self.usuario.id_usuario,
        )

        linea = ModeloLineaPedido.objects.get(id_linea=self.linea_vasos.id_linea)
        self.assertEqual(linea.cantidad, cantidad_inicial + Decimal("250"))
        self.assertEqual(
            ModeloItemCotizacion.objects.get(
                id_solicitud_id=resultado.solicitud.id_solicitud
            ).tipo,
            "aumento_cantidad",
        )
        self.assertEqual(
            ModeloLineaPedido.objects.filter(
                id_pedido_id=self.pedido.id_pedido,
                agregada_post_gestion=True,
            ).count(),
            1,
        )

    def test_precio_distinto_no_fusiona_el_aumento(self):
        cantidad_inicial = ModeloLineaPedido.objects.get(
            id_linea=self.linea_vasos.id_linea
        ).cantidad
        solicitudes_iniciales = ModeloSolicitudCotizacion.objects.count()

        with self.assertRaises(OperacionNoPermitidaError):
            self.registro.registrar(
                RegistrarCotizacionManualDTO(
                    id_pedido=self.pedido.id_pedido,
                    tipo="aumento_cantidad",
                    id_linea=self.linea_vasos.id_linea,
                    cantidad=Decimal("250"),
                    unidad="unidades",
                    precio_unitario_rmb=Decimal("3.6000"),
                ),
                usuario_id=self.usuario.id_usuario,
            )

        linea = ModeloLineaPedido.objects.get(id_linea=self.linea_vasos.id_linea)
        self.assertEqual(linea.cantidad, cantidad_inicial)
        self.assertEqual(linea.precio_unitario_rmb, Decimal("3.5000"))
        self.assertEqual(ModeloSolicitudCotizacion.objects.count(), solicitudes_iniciales)

    def test_endpoint_registra_el_acuerdo_sin_pedir_medio_de_negociacion(self):
        respuesta = self.client.post(
            f"/api/supply/pedidos/{self.pedido.id_pedido}/cotizacion-manual/",
            {
                "tipo": "nuevo_producto",
                "descripcion_nueva": "Globo cromado",
                "cantidad": "100.000",
                "unidad": "unidades",
                "precio_unitario_rmb": "1.2500",
                "proveedor_texto": "Tienda 88",
                "observacion": "Color dorado",
            },
            format="json",
            **self._cabecera_admin,
        )

        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        self.assertEqual(respuesta.data["solicitud"]["estado"], "cerrada")
        self.assertNotIn("medio_negociacion", respuesta.data)
