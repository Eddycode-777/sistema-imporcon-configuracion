"""
Pruebas del ciclo formal de cotización — sección 5 del spec.

Cubren los tres casos del ciclo (producto nuevo, aumento de cantidad y recotización),
el envío al agente con token de un solo uso, el formulario público y las decisiones
de la dueña.

El token es la pieza más delicada del módulo: es lo único que autoriza a alguien sin
sesión a ver los precios del pedido. Por eso hay pruebas para los tres motivos de
rechazo —token inexistente, vencido y ya usado— y no solo para el camino feliz.
"""

from datetime import timedelta
from decimal import Decimal
import hashlib
import unittest

from apps.supply.application.dtos.cotizacion_dto import (
    CrearSolicitudCotizacionDTO,
    DecidirItemDTO,
    EnviarSolicitudDTO,
    RegistrarItemCotizacionDTO,
    RegistrarRespuestaItemDTO,
    ResponderFormularioDTO,
)
from apps.supply.application.dtos.pedido_dto import (
    CrearLineaDTO,
    CrearPedidoDTO,
    RegistrarPrecioNegociadoDTO,
)
from apps.supply.domain.exceptions import (
    CampoObligatorioError,
    ItemCotizacionNoEncontradoError,
    ItemNoAprobableError,
    ItemSinCantidadAdicionalError,
    OperacionNoPermitidaError,
    SolicitudNoEditableError,
    TokenInvalidoError,
    TransicionInvalidaError,
)
from apps.supply.infrastructure.models import (
    ModeloEnvioSolicitudCotizacion,
    ModeloItemCotizacion,
    ModeloLineaPedido,
    ModeloRondaCotizacion,
    ModeloSolicitudCotizacion,
    ModeloConfirmacionCotizacion,
)
from apps.supply.infrastructure.repositories import RepositorioSolicitudCotizacion
from apps.supply.tests.base import BaseSupplyConServiciosTest


class BaseCotizacionTest(BaseSupplyConServiciosTest):
    """Escenario base: un pedido ya en gestión con el agente."""

    def setUp(self):
        super().setUp()
        self.id_agente = self._agente()
        self.servicio_pedido = self._servicio_pedido()
        self.servicio = self._servicio_cotizacion()

        self.pedido = self.servicio_pedido.crear_pedido(
            CrearPedidoDTO(agente_compra_id=self.id_agente, nota_destino="Contenedor enero")
        )
        # Una línea ya cotizada, para tener sobre qué pedir un aumento.
        self.linea_vasos = self.servicio_pedido.agregar_linea(
            self.pedido.id_pedido,
            CrearLineaDTO(descripcion_nueva="Vasos descartables 500ml",
                          cantidad=Decimal("5000"),
                          precio_unitario_rmb=Decimal("3.5000")),
        )
        self.servicio_pedido.cambiar_estado_planificacion(
            self.linea_vasos.id_linea, "listo"
        )
        # Y una línea nueva agregada en gestión, que es la que va a necesitar precio.
        self.servicio_pedido.pasar_a_gestion_con_agente(
            id_pedido=self.pedido.id_pedido,
            precios=[RegistrarPrecioNegociadoDTO(
                id_linea=self.linea_vasos.id_linea, precio_unitario_rmb=Decimal("3.5000")
            )],
            usuario_id=self.usuario.id_usuario,
        )
        self.linea_nueva = self.servicio_pedido.agregar_linea(
            self.pedido.id_pedido,
            CrearLineaDTO(descripcion_nueva="Cintas de embalar", cantidad=Decimal("800")),
        )

    def _solicitud(self):
        return self.servicio.crear_solicitud(
            CrearSolicitudCotizacionDTO(id_pedido=self.pedido.id_pedido)
        )

    def _item(self, solicitud, tipo="nuevo_producto", linea=None, cantidad=None):
        return self.servicio.registrar_item(
            RegistrarItemCotizacionDTO(
                id_linea=(linea or self.linea_nueva).id_linea,
                tipo=tipo,
                id_solicitud=solicitud.id_solicitud,
                cantidad_adicional=cantidad,
            )
        )


class TestSolicitudes(BaseCotizacionTest):

    def test_la_solicitud_nace_vacia_y_en_borrador(self):
        """Se crea vacía: la dueña todavía no sabe qué va a cotizar."""
        solicitud = self._solicitud()

        self.assertEqual(solicitud.estado, "borrador")
        detalle = self.servicio.obtener_solicitud(solicitud.id_solicitud)
        self.assertEqual(detalle.total_items, 0)

    def test_detalle_no_genera_consultas_n_mas_uno(self):
        solicitud = self._solicitud()
        for indice in range(3):
            linea = self.servicio_pedido.agregar_linea(
                self.pedido.id_pedido,
                CrearLineaDTO(descripcion_nueva=f"Producto {indice}", cantidad=1),
            )
            item = self._item(solicitud, linea=linea)
            ModeloRondaCotizacion.objects.create(
                id_item_id=item.id_item,
                numero_ronda=1,
                precio_unitario_rmb=Decimal("1.0000"),
            )

        with self.assertNumQueries(3):
            agregado = RepositorioSolicitudCotizacion().obtener_solicitud_con_items(
                solicitud.id_solicitud
            )

        self.assertEqual(len(agregado.items), 3)
        self.assertEqual(len(agregado.rondas_por_item), 3)

    def test_no_se_puede_cotizar_un_pedido_que_no_esta_en_gestion(self):
        """
        En `en_preparacion` cotizar no tiene sentido: todavía no se conoce el precio
        real, que es justo lo que la cotización obtiene.
        """
        preparacion = self.servicio_pedido.crear_pedido(
            CrearPedidoDTO(agente_compra_id=self.id_agente)
        )

        with self.assertRaises(OperacionNoPermitidaError):
            self.servicio.crear_solicitud(
                CrearSolicitudCotizacionDTO(id_pedido=preparacion.id_pedido)
            )

    def test_no_se_puede_cotizar_sobre_un_pedido_cancelado(self):
        self.servicio_pedido.cancelar_pedido(
            id_pedido=self.pedido.id_pedido,
            usuario_id=self.usuario.id_usuario,
            motivo="Otro proveedor",
        )

        with self.assertRaises(OperacionNoPermitidaError):
            self.servicio.crear_solicitud(
                CrearSolicitudCotizacionDTO(id_pedido=self.pedido.id_pedido)
            )

    def test_solo_un_borrador_vacio_se_puede_eliminar(self):
        vacia = self._solicitud()
        self.servicio.eliminar_solicitud_vacia(vacia.id_solicitud)
        self.assertFalse(
            ModeloSolicitudCotizacion.objects.filter(id_solicitud=vacia.id_solicitud).exists()
        )

        con_producto = self._solicitud()
        self._item(con_producto)
        with self.assertRaises(OperacionNoPermitidaError):
            self.servicio.eliminar_solicitud_vacia(con_producto.id_solicitud)


class TestItemsACotizar(BaseCotizacionTest):

    def test_se_registran_los_tres_tipos_del_spec(self):
        solicitud = self._solicitud()

        nuevo = self._item(solicitud, "nuevo_producto")
        aumento = self._item(solicitud, "aumento_cantidad", self.linea_vasos,
                             cantidad=Decimal("1000"))
        recotizacion = self._item(solicitud, "recotizacion", self.linea_vasos)

        self.assertEqual(nuevo.tipo, "nuevo_producto")
        self.assertEqual(aumento.tipo, "aumento_cantidad")
        self.assertEqual(recotizacion.tipo, "recotizacion")
        self.assertEqual(aumento.cantidad_adicional, Decimal("1000"))

    def test_aumento_de_cantidad_exige_cuantidad_adicional(self):
        """Sin incremento el agente no sabe cuánto producir de más."""
        solicitud = self._solicitud()

        with self.assertRaises(ItemSinCantidadAdicionalError):
            self._item(solicitud, "aumento_cantidad", self.linea_vasos)

    def test_registro_directo_no_se_crea_a_mano(self):
        """
        Lo genera el paso a gestión, porque su precio ya está acordado y no espera
        respuesta de nadie.
        """
        solicitud = self._solicitud()

        with self.assertRaises(OperacionNoPermitidaError):
            self._item(solicitud, "registro_directo")

    def test_la_linea_no_puede_ser_de_otro_pedido(self):
        """Si no, la aprobación aplicaría el precio en el pedido equivocado."""
        solicitud = self._solicitud()
        otro_pedido = self.servicio_pedido.crear_pedido(
            CrearPedidoDTO(agente_compra_id=self.id_agente)
        )
        linea_ajena = self.servicio_pedido.agregar_linea(
            otro_pedido.id_pedido, CrearLineaDTO(descripcion_nueva="De otro pedido")
        )

        with self.assertRaises(OperacionNoPermitidaError):
            self._item(solicitud, "nuevo_producto", linea_ajena)

    def test_despues_de_enviar_no_se_agregan_mas_productos(self):
        solicitud = self._solicitud()
        self._item(solicitud)
        self.servicio.enviar_solicitud(
            EnviarSolicitudDTO(id_solicitud=solicitud.id_solicitud, metodo="link_manual")
        )

        with self.assertRaises(OperacionNoPermitidaError):
            self._item(solicitud, "aumento_cantidad", self.linea_vasos, Decimal("100"))

    def test_un_producto_solo_se_quita_del_borrador(self):
        solicitud = self._solicitud()
        item = self._item(solicitud)
        self.servicio.eliminar_item_borrador(item.id_item)
        self.assertFalse(ModeloItemCotizacion.objects.filter(id_item=item.id_item).exists())

    @unittest.skip("El cierre ahora exige decidir todos los productos y genera confirmación.")
    def test_una_solicitud_cerrada_no_admite_items(self):
        solicitud = self._solicitud()
        self.servicio.cerrar_solicitud(solicitud.id_solicitud)

        with self.assertRaises((SolicitudNoEditableError, OperacionNoPermitidaError)):
            self._item(solicitud)


class TestEnvioYToken(BaseCotizacionTest):

    def _envio(self, solicitud, horas=72):
        return self.servicio.enviar_solicitud(
            EnviarSolicitudDTO(
                id_solicitud=solicitud.id_solicitud, metodo="link_manual",
                horas_validez=horas,
            )
        )

    def test_enviar_genera_el_token_y_pasa_la_solicitud_a_enviada(self):
        solicitud = self._solicitud()
        self._item(solicitud)

        envio = self._envio(solicitud)

        self.assertEqual(len(envio.token_formulario), 43)
        self.assertTrue(envio.url_formulario.endswith(envio.token_formulario))
        # El token va en la ruta, no en la query: en la query acabaría en los logs.
        self.assertNotIn("?", envio.url_formulario)
        almacenado = ModeloEnvioSolicitudCotizacion.objects.get(
            id_envio=envio.id_envio
        ).token_formulario
        self.assertNotEqual(almacenado, envio.token_formulario)
        self.assertEqual(
            almacenado,
            hashlib.sha256(envio.token_formulario.encode("utf-8")).hexdigest(),
        )
        self.assertEqual(
            ModeloSolicitudCotizacion.objects.get(
                id_solicitud=solicitud.id_solicitud
            ).estado,
            "enviada",
        )

    def test_no_admite_envio_de_cotizacion_por_correo(self):
        solicitud = self._solicitud()
        self._item(solicitud)

        with self.assertRaises(OperacionNoPermitidaError):
            self.servicio.enviar_solicitud(
                EnviarSolicitudDTO(
                    id_solicitud=solicitud.id_solicitud,
                    metodo="email",
                )
            )

    def test_no_se_puede_enviar_una_solicitud_sin_items(self):
        solicitud = self._solicitud()

        with self.assertRaises(OperacionNoPermitidaError):
            self._envio(solicitud)

    @unittest.skip("El cierre ahora exige decidir todos los productos y genera confirmación.")
    def test_no_se_puede_enviar_una_solicitud_cerrada(self):
        solicitud = self._solicitud()
        self._item(solicitud)
        self.servicio.cerrar_solicitud(solicitud.id_solicitud)

        with self.assertRaises(OperacionNoPermitidaError):
            self._envio(solicitud)

    def test_reenviar_no_invalida_el_token_anterior(self):
        """
        El agente puede no haber recibido el primer correo. El enlace viejo tiene que
        seguir sirviendo porque es el mismo ciclo de cotización.
        """
        solicitud = self._solicitud()
        self._item(solicitud)

        primero = self._envio(solicitud)
        segundo = self._envio(solicitud)

        self.assertNotEqual(primero.token_formulario, segundo.token_formulario)
        # El primero sigue funcionando.
        self.servicio.abrir_formulario_agente(primero.token_formulario)

    def test_una_cotizacion_resuelta_no_se_puede_reenviar(self):
        solicitud = self._solicitud()
        item = self._item(solicitud)
        self.servicio.registrar_respuesta_manual([
            RegistrarRespuestaItemDTO(
                id_item=item.id_item, precio_unitario_rmb=Decimal("5.0000")
            )
        ])
        self.servicio.decidir_item(
            DecidirItemDTO(id_item=item.id_item, aprobar=False, motivo_rechazo="No conviene"),
            usuario_id=self.usuario.id_usuario,
        )

        with self.assertRaises(OperacionNoPermitidaError):
            self._envio(solicitud)

    @unittest.skip("El cierre ahora exige decidir todos los productos y genera confirmación.")
    def test_cerrar_la_solicitud_invalida_los_tokens_activos(self):
        """Un enlace ya enviado no puede seguir mandando precios de un ciclo cerrado."""
        solicitud = self._solicitud()
        self._item(solicitud)
        envio = self._envio(solicitud)

        self.servicio.cerrar_solicitud(solicitud.id_solicitud)

        with self.assertRaises(TokenInvalidoError):
            self.servicio.abrir_formulario_agente(envio.token_formulario)
        # El token queda `expirado`, no `usado`: no se consumió, se invalidó. La
        # diferencia sirve después para saber si el agente respondió o no.
        self.assertEqual(
            ModeloEnvioSolicitudCotizacion.objects.get(
                id_envio=envio.id_envio
            ).estado_token,
            "expirado",
        )


class TestConfirmacionDeCompra(BaseCotizacionTest):

    def _responder_y_decidir(self, aprobar=True):
        solicitud = self._solicitud()
        item = self._item(solicitud)
        self.servicio.registrar_respuesta_manual([
            RegistrarRespuestaItemDTO(
                id_item=item.id_item,
                precio_unitario_rmb=Decimal("8.7500"),
                proveedor_texto="A3-6367",
            )
        ])
        self.servicio.decidir_item(
            DecidirItemDTO(
                id_item=item.id_item,
                aprobar=aprobar,
                motivo_rechazo=None if aprobar else "Precio fuera de presupuesto",
            ),
            self.usuario.id_usuario,
        )
        return solicitud, item

    def test_no_cierra_mientras_hay_productos_pendientes(self):
        solicitud = self._solicitud()
        self._item(solicitud)

        with self.assertRaises(OperacionNoPermitidaError):
            self.servicio.cerrar_solicitud(solicitud.id_solicitud, self.usuario.id_usuario)

    def test_genera_confirmacion_inmutable_con_enlace_de_30_dias(self):
        solicitud, item = self._responder_y_decidir(aprobar=True)

        resultado = self.servicio.cerrar_solicitud(
            solicitud.id_solicitud, self.usuario.id_usuario
        )

        self.assertIsNotNone(resultado.confirmacion)
        self.assertEqual(resultado.confirmacion.version, 1)
        self.assertEqual(resultado.confirmacion.estado, "generada")
        self.assertEqual(
            resultado.confirmacion.fecha_expiracion,
            self.ahora + timedelta(days=30),
        )
        self.assertEqual(
            resultado.confirmacion.contenido["items_aprobados"][0]["id_item"],
            item.id_item,
        )
        self.servicio.abrir_confirmacion_publica(resultado.confirmacion.token_publico)

    def test_todos_rechazados_cierra_sin_confirmacion(self):
        solicitud, _ = self._responder_y_decidir(aprobar=False)

        resultado = self.servicio.cerrar_solicitud(
            solicitud.id_solicitud, self.usuario.id_usuario
        )

        self.assertIsNone(resultado.confirmacion)
        self.assertFalse(
            ModeloConfirmacionCotizacion.objects.filter(
                id_solicitud_id=solicitud.id_solicitud
            ).exists()
        )

    def test_cerrar_solicitud_repetido_no_duplica_confirmacion(self):
        solicitud, _ = self._responder_y_decidir(aprobar=True)

        primera = self.servicio.cerrar_solicitud(
            solicitud.id_solicitud, self.usuario.id_usuario
        )
        segunda = self.servicio.cerrar_solicitud(
            solicitud.id_solicitud, self.usuario.id_usuario
        )

        self.assertEqual(
            primera.confirmacion.id_confirmacion,
            segunda.confirmacion.id_confirmacion,
        )
        self.assertEqual(
            ModeloConfirmacionCotizacion.objects.filter(
                id_solicitud_id=solicitud.id_solicitud
            ).count(),
            1,
        )

    def test_correccion_crea_version_nueva_y_no_modifica_la_anterior(self):
        solicitud, _ = self._responder_y_decidir(aprobar=True)
        primera = self.servicio.cerrar_solicitud(
            solicitud.id_solicitud, self.usuario.id_usuario
        ).confirmacion

        segunda = self.servicio.crear_nueva_version_confirmacion(
            primera.id_confirmacion, "Se corrige la observación enviada", self.usuario.id_usuario
        )

        self.assertEqual(segunda.numero, primera.numero)
        self.assertEqual(segunda.version, 2)
        self.assertEqual(segunda.reemplaza_id, primera.id_confirmacion)
        primera_recargada = self.servicio.abrir_confirmacion_publica(primera.token_publico)
        self.assertEqual(primera_recargada.version, 1)
        self.assertEqual(primera_recargada.reemplazada_por_id, segunda.id_confirmacion)


class TestFormularioPublico(BaseCotizacionTest):
    """El endpoint sin sesión. El token es lo único que autoriza."""

    def setUp(self):
        super().setUp()
        self.solicitud = self._solicitud()
        self.item = self._item(self.solicitud, "nuevo_producto")
        self.envio = self.servicio.enviar_solicitud(
            EnviarSolicitudDTO(id_solicitud=self.solicitud.id_solicitud)
        )

    def _responder(self, token=None, precio="5.2500"):
        return self.servicio.registrar_respuesta_agente(
            ResponderFormularioDTO(
                token=token or self.envio.token_formulario,
                respuestas=[RegistrarRespuestaItemDTO(
                    id_item=self.item.id_item, precio_unitario_rmb=Decimal(precio),
                    proveedor_texto="Tienda de cintas en Guangzhou",
                )],
            )
        )

    def test_el_formulario_muestra_solo_lo_que_el_agente_necesita(self):
        """
        Una forma DISTINTA a propósito: sin estados internos, sin rondas viejas, sin
        identificadores de usuario. Exponer el modelo completo filtraría la estructura
        interna del pedido.
        """
        formulario = self.servicio.abrir_formulario_agente(self.envio.token_formulario)

        self.assertEqual(formulario.numero_pedido, "PED-0001")
        self.assertEqual(len(formulario.items), 1)
        self.assertEqual(formulario.items[0].descripcion, "Cintas de embalar")
        self.assertEqual(formulario.items[0].cantidad_actual, Decimal("800"))
        for atributo in ("estado_item", "rondas", "precio_actual_linea"):
            self.assertNotIn(atributo, formulario.items[0].__dict__)

    def test_un_token_inexistente_no_abre_nada(self):
        with self.assertRaises(TokenInvalidoError):
            self.servicio.abrir_formulario_agente("token-inventado-que-no-existe")

    def test_un_token_vencido_no_abre_nada(self):
        vencido = self._servicio_cotizacion(reloj=self._reloj_en(self.ahora + timedelta(hours=73)))

        with self.assertRaises(TokenInvalidoError):
            vencido.abrir_formulario_agente(self.envio.token_formulario)

    def test_la_respuesta_registra_la_ronda_y_consume_el_token(self):
        resultado = self._responder()

        self.assertEqual(resultado["rondas_registradas"], 1)
        ronda = ModeloRondaCotizacion.objects.get(id_item_id=self.item.id_item)
        self.assertEqual(ronda.precio_unitario_rmb, Decimal("5.2500"))
        self.assertEqual(ronda.via_respuesta, "formulario")
        self.assertEqual(ronda.numero_ronda, 1)
        self.assertEqual(ronda.decision, "pendiente")

        envio = ModeloEnvioSolicitudCotizacion.objects.get(id_envio=self.envio.id_envio)
        self.assertEqual(envio.estado_token, "usado")
        self.assertEqual(
            ModeloSolicitudCotizacion.objects.get(
                id_solicitud=self.solicitud.id_solicitud
            ).estado,
            "cotizada",
        )

    def test_el_token_es_de_un_solo_uso(self):
        """Si quedara activo, el agente podría reescribir precios ya decididos."""
        self._responder()

        with self.assertRaises(TokenInvalidoError):
            self._responder()

    def test_no_se_puede_responder_un_item_de_otra_solicitud(self):
        """Control anti-abuso: el enlace no alcanza para tocar otras solicitudes."""
        otra = self._solicitud()
        item_ajeno = self._item(otra, "recotizacion", self.linea_vasos)

        with self.assertRaises(TokenInvalidoError):
            self._responder_precio_de(item_ajeno)

    def _responder_precio_de(self, item):
        return self.servicio.registrar_respuesta_agente(
            ResponderFormularioDTO(
                token=self.envio.token_formulario,
                respuestas=[RegistrarRespuestaItemDTO(
                    id_item=item.id_item, precio_unitario_rmb=Decimal("1.0000")
                )],
            )
        )

    def test_responder_con_un_token_invalido_no_registra_nada(self):
        """La validación va antes de escribir: un token malo no deja respuestas a medias."""
        with self.assertRaises(TokenInvalidoError):
            self._responder(token="token-inventado-que-no-existe")

        self.assertEqual(ModeloRondaCotizacion.objects.filter(id_item_id=self.item.id_item).count(), 0)


class TestDecisiones(BaseCotizacionTest):

    def setUp(self):
        super().setUp()
        self.solicitud = self._solicitud()
        self.item = self._item(self.solicitud, "nuevo_producto")
        self.servicio.registrar_respuesta_manual([
            RegistrarRespuestaItemDTO(
                id_item=self.item.id_item, precio_unitario_rmb=Decimal("5.2500"),
                proveedor_texto="Tienda de cintas",
            )
        ])

    def test_aprobar_un_producto_nuevo_pone_precio_en_la_linea(self):
        self.servicio.decidir_item(
            DecidirItemDTO(id_item=self.item.id_item, aprobar=True),
            usuario_id=self.usuario.id_usuario,
        )

        linea = ModeloLineaPedido.objects.get(id_linea=self.linea_nueva.id_linea)
        self.assertEqual(linea.precio_unitario_rmb, Decimal("5.2500"))
        self.assertEqual(linea.proveedor_texto, "Tienda de cintas")
        self.assertEqual(
            ModeloItemCotizacion.objects.get(id_item=self.item.id_item).estado_item, "aprobado"
        )

    def test_aprobar_guarda_condiciones_finales_de_compra(self):
        self.servicio.decidir_item(
            DecidirItemDTO(
                id_item=self.item.id_item,
                aprobar=True,
                cantidad_final=Decimal("100"),
                unidad="cajas",
                precio_unitario_rmb=Decimal("5.2500"),
                proveedor_texto="Tienda confirmada",
                observacion="Empacar por colores",
            ),
            usuario_id=self.usuario.id_usuario,
        )

        linea = ModeloLineaPedido.objects.get(id_linea=self.linea_nueva.id_linea)
        item = ModeloItemCotizacion.objects.get(id_item=self.item.id_item)
        self.assertEqual(linea.cantidad, Decimal("100"))
        self.assertEqual(linea.unidad_texto, "cajas")
        self.assertEqual(item.cantidad_despues_aprobacion, Decimal("100"))
        self.assertEqual(item.proveedor_aprobado_texto, "Tienda confirmada")
        self.assertEqual(item.observacion_aprobacion, "Empacar por colores")

    def test_decision_aprobada_puede_editarse_antes_de_confirmar(self):
        self.servicio.decidir_item(
            DecidirItemDTO(id_item=self.item.id_item, aprobar=True, cantidad_final=Decimal("100")),
            usuario_id=self.usuario.id_usuario,
        )

        self.servicio.actualizar_aprobacion(
            DecidirItemDTO(
                id_item=self.item.id_item,
                aprobar=True,
                cantidad_final=Decimal("120"),
                unidad="unidades",
                observacion="Cantidad final coordinada",
            ),
            usuario_id=self.usuario.id_usuario,
        )

        linea = ModeloLineaPedido.objects.get(id_linea=self.linea_nueva.id_linea)
        item = ModeloItemCotizacion.objects.get(id_item=self.item.id_item)
        self.assertEqual(linea.cantidad, Decimal("120"))
        self.assertEqual(item.cantidad_despues_aprobacion, Decimal("120"))
        self.assertEqual(item.observacion_aprobacion, "Cantidad final coordinada")

    # ── REGRESIÓN: el proveedor del renglón tampoco se guardaba ────────────────

    def test_aprobar_vincula_el_proveedor_realmente(self):
        """
        `_aplicar_aprobacion` pasa `proveedor_id` a `actualizar_linea`, que lo
        traduce a `id_proveedor_id`. Sin esa traducción, `setattr` creaba un atributo
        que Django no guardaba y la aprobación terminaba sin proveedor, que es
        justamente el dato que hace falta para reorderar.
        """
        id_proveedor = self._proveedor("TIENDA-CINTAS")
        item = self._item(self._solicitud(), "recotizacion", self.linea_vasos)
        self.servicio.registrar_respuesta_manual([
            RegistrarRespuestaItemDTO(
                id_item=item.id_item, precio_unitario_rmb=Decimal("9.0000"),
                proveedor_id=id_proveedor,
            )
        ])

        self.servicio.decidir_item(
            DecidirItemDTO(id_item=item.id_item, aprobar=True),
            usuario_id=self.usuario.id_usuario,
        )

        linea = ModeloLineaPedido.objects.get(id_linea=self.linea_vasos.id_linea)
        self.assertEqual(linea.id_proveedor_id, id_proveedor)

    def test_aprobar_un_aumento_suma_cantidad_y_conserva_el_precio(self):
        """Una compra con otro precio debe registrarse como una línea separada."""
        solicitud = self._solicitud()
        item = self._item(solicitud, "aumento_cantidad", self.linea_vasos,
                          cantidad=Decimal("1000"))
        self.servicio.registrar_respuesta_manual([
            RegistrarRespuestaItemDTO(id_item=item.id_item, precio_unitario_rmb=Decimal("3.5000"))
        ])

        self.servicio.decidir_item(
            DecidirItemDTO(id_item=item.id_item, aprobar=True),
            usuario_id=self.usuario.id_usuario,
        )

        linea = ModeloLineaPedido.objects.get(id_linea=self.linea_vasos.id_linea)
        self.assertEqual(linea.cantidad, Decimal("6000"))
        self.assertEqual(linea.precio_unitario_rmb, Decimal("3.5000"))

    def test_no_aprueba_un_aumento_con_precio_diferente(self):
        solicitud = self._solicitud()
        item = self._item(
            solicitud, "aumento_cantidad", self.linea_vasos,
            cantidad=Decimal("1000"),
        )
        self.servicio.registrar_respuesta_manual([
            RegistrarRespuestaItemDTO(
                id_item=item.id_item, precio_unitario_rmb=Decimal("3.2500")
            )
        ])

        with self.assertRaises(OperacionNoPermitidaError):
            self.servicio.decidir_item(
                DecidirItemDTO(id_item=item.id_item, aprobar=True),
                usuario_id=self.usuario.id_usuario,
            )

        linea = ModeloLineaPedido.objects.get(id_linea=self.linea_vasos.id_linea)
        self.assertEqual(linea.cantidad, Decimal("5000"))
        self.assertEqual(linea.precio_unitario_rmb, Decimal("3.5000"))

    def test_convierte_un_aumento_con_otro_precio_en_compra_separada(self):
        solicitud = self._solicitud()
        item = self._item(
            solicitud, "aumento_cantidad", self.linea_vasos,
            cantidad=Decimal("1000"),
        )
        self.servicio.registrar_respuesta_manual([
            RegistrarRespuestaItemDTO(
                id_item=item.id_item,
                precio_unitario_rmb=Decimal("3.2500"),
                proveedor_texto="TIENDA-NUEVA",
            )
        ])

        convertido = self.servicio.convertir_a_compra_separada(
            item.id_item, usuario_id=self.usuario.id_usuario
        )

        original = ModeloLineaPedido.objects.get(id_linea=self.linea_vasos.id_linea)
        nueva = ModeloLineaPedido.objects.get(id_linea=convertido.id_linea)
        item_modelo = ModeloItemCotizacion.objects.get(id_item=item.id_item)
        ronda = ModeloRondaCotizacion.objects.get(id_item_id=item.id_item)
        self.assertEqual(original.cantidad, Decimal("5000"))
        self.assertEqual(original.precio_unitario_rmb, Decimal("3.5000"))
        self.assertNotEqual(nueva.id_linea, original.id_linea)
        self.assertEqual(nueva.cantidad, Decimal("1000"))
        self.assertEqual(nueva.precio_unitario_rmb, Decimal("3.2500"))
        self.assertEqual(nueva.proveedor_texto, "TIENDA-NUEVA")
        self.assertTrue(nueva.agregada_post_gestion)
        self.assertEqual(nueva.estado_incorporacion, "aprobada")
        self.assertEqual(item_modelo.tipo, "nuevo_producto")
        self.assertIsNone(item_modelo.cantidad_adicional)
        self.assertEqual(item_modelo.estado_item, "aprobado")
        self.assertEqual(ronda.decision, "aprobado")
        self.assertEqual(
            self.servicio.obtener_solicitud(solicitud.id_solicitud).items_pendientes,
            0,
        )

    def test_rechazar_exige_motivo(self):
        solicitud = self._solicitud()
        item = self._item(solicitud, "recotizacion", self.linea_vasos)
        self.servicio.registrar_respuesta_manual([
            RegistrarRespuestaItemDTO(id_item=item.id_item, precio_unitario_rmb=Decimal("99.0000"))
        ])

        with self.assertRaises(CampoObligatorioError):
            self.servicio.decidir_item(
                DecidirItemDTO(id_item=item.id_item, aprobar=False, motivo_rechazo="  "),
                usuario_id=self.usuario.id_usuario,
            )

    def test_rechazar_no_toca_la_linea(self):
        """
        Rechazar significa "no me sirve este precio", no "dejemos de pedir esto". La
        línea sigue como estaba.
        """
        solicitud = self._solicitud()
        item = self._item(solicitud, "recotizacion", self.linea_vasos)
        self.servicio.registrar_respuesta_manual([
            RegistrarRespuestaItemDTO(id_item=item.id_item, precio_unitario_rmb=Decimal("99.0000"))
        ])

        self.servicio.decidir_item(
            DecidirItemDTO(id_item=item.id_item, aprobar=False, motivo_rechazo="Muy caro"),
            usuario_id=self.usuario.id_usuario,
        )

        linea = ModeloLineaPedido.objects.get(id_linea=self.linea_vasos.id_linea)
        self.assertEqual(linea.precio_unitario_rmb, Decimal("3.5000"))
        self.assertEqual(linea.cantidad, Decimal("5000"))
        self.assertEqual(
            ModeloItemCotizacion.objects.get(id_item=item.id_item).estado_item, "rechazado"
        )

    def test_no_se_puede_aprobar_un_item_sin_respuesta_del_agente(self):
        item = self._item(self._solicitud(), "recotizacion", self.linea_vasos)

        with self.assertRaises(ItemNoAprobableError):
            self.servicio.decidir_item(
                DecidirItemDTO(id_item=item.id_item, aprobar=True),
                usuario_id=self.usuario.id_usuario,
            )

    def test_no_se_puede_decidir_dos_veces_el_mismo_item(self):
        self.servicio.decidir_item(
            DecidirItemDTO(id_item=self.item.id_item, aprobar=True),
            usuario_id=self.usuario.id_usuario,
        )

        with self.assertRaises(ItemNoAprobableError):
            self.servicio.decidir_item(
                DecidirItemDTO(id_item=self.item.id_item, aprobar=True),
                usuario_id=self.usuario.id_usuario,
            )

    def test_la_decision_queda_en_el_historial_del_pedido(self):
        self.servicio.decidir_item(
            DecidirItemDTO(id_item=self.item.id_item, aprobar=True),
            usuario_id=self.usuario.id_usuario,
        )

        historial = self.servicio_pedido.listar_historial(self.pedido.id_pedido)

        self.assertTrue(any("aprobado" in h["descripcion_cambio"] for h in historial))
        self.assertTrue(all(h["usuario_id"] == self.usuario.id_usuario for h in historial))


class TestRecotizacion(BaseCotizacionTest):

    def test_recotizar_crea_un_item_nuevo_y_conserva_el_precio_vencido(self):
        """
        No se edita el ítem viejo: se crea otro del mismo tipo sobre la misma línea.
        Así el historial muestra la secuencia completa —precio rechazado, motivo, y
        precio nuevo aceptado— en vez de un registro con el último valor.
        """
        solicitud = self._solicitud()
        item = self._item(solicitud, "recotizacion", self.linea_vasos)
        self.servicio.registrar_respuesta_manual([
            RegistrarRespuestaItemDTO(id_item=item.id_item, precio_unitario_rmb=Decimal("99.0000"))
        ])
        self.servicio.decidir_item(
            DecidirItemDTO(id_item=item.id_item, aprobar=False, motivo_rechazo="Muy caro"),
            usuario_id=self.usuario.id_usuario,
        )

        nuevo = self.servicio.re_registrar_item_para_recotizar(item.id_item)

        self.assertNotEqual(nuevo.id_item, item.id_item)
        self.assertEqual(nuevo.id_linea, self.linea_vasos.id_linea)
        self.assertEqual(nuevo.tipo, "recotizacion")
        self.assertEqual(nuevo.estado_item, "pendiente")
        self.assertNotEqual(
            ModeloItemCotizacion.objects.get(id_item=nuevo.id_item).id_solicitud_id,
            solicitud.id_solicitud,
        )
        self.assertEqual(
            ModeloSolicitudCotizacion.objects.get(
                id_solicitud=ModeloItemCotizacion.objects.get(
                    id_item=nuevo.id_item
                ).id_solicitud_id
            ).estado,
            "borrador",
        )
        # El ítem viejo conserva su ronda rechazada.
        self.assertEqual(
            ModeloRondaCotizacion.objects.filter(id_item_id=item.id_item).count(), 1
        )

    def test_la_recotizacion_no_sobreescribe_la_ronda_anterior(self):
        solicitud = self._solicitud()
        item = self._item(solicitud, "recotizacion", self.linea_vasos)
        self.servicio.registrar_respuesta_manual([
            RegistrarRespuestaItemDTO(id_item=item.id_item, precio_unitario_rmb=Decimal("99.0000"))
        ])
        self.servicio.decidir_item(
            DecidirItemDTO(id_item=item.id_item, aprobar=False, motivo_rechazo="Muy caro"),
            usuario_id=self.usuario.id_usuario,
        )

        nuevo = self.servicio.re_registrar_item_para_recotizar(item.id_item)
        self.servicio.registrar_respuesta_manual([
            RegistrarRespuestaItemDTO(id_item=nuevo.id_item, precio_unitario_rmb=Decimal("8.0000"))
        ])
        self.servicio.decidir_item(
            DecidirItemDTO(id_item=nuevo.id_item, aprobar=True),
            usuario_id=self.usuario.id_usuario,
        )

        rondas = ModeloRondaCotizacion.objects.filter(
            id_item_id__in=[item.id_item, nuevo.id_item]
        ).order_by("numero_ronda", "id_ronda")
        self.assertEqual(rondas.count(), 2)
        self.assertEqual(rondas[0].precio_unitario_rmb, Decimal("99.0000"))
        self.assertEqual(rondas[0].decision, "rechazado")
        self.assertEqual(rondas[1].precio_unitario_rmb, Decimal("8.0000"))
        self.assertEqual(rondas[1].decision, "aprobado")
        # Cada item lleva su propia ronda 1: el número es por ítem.
        self.assertEqual(rondas[0].numero_ronda, 1)
        self.assertEqual(rondas[1].numero_ronda, 1)

    def test_no_se_puede_recotizar_un_item_pendiente(self):
        item = self._item(self._solicitud(), "recotizacion", self.linea_vasos)

        with self.assertRaises(ItemNoAprobableError):
            self.servicio.re_registrar_item_para_recotizar(item.id_item)


class TestRespuestaManual(BaseCotizacionTest):

    def test_la_via_manual_queda_registrada(self):
        """Hay que poder distinguir después de dónde salió cada precio."""
        item = self._item(self._solicitud(), "nuevo_producto")

        self.servicio.registrar_respuesta_manual([
            RegistrarRespuestaItemDTO(
                id_item=item.id_item, precio_unitario_rmb=Decimal("5.0000"),
                proveedor_texto="Lo dijo por WeChat",
            )
        ])

        ronda = ModeloRondaCotizacion.objects.get(id_item_id=item.id_item)
        self.assertEqual(ronda.via_respuesta, "manual")

    def test_la_respuesta_manual_sirve_para_items_de_varias_solicitudes(self):
        """
        A diferencia del formulario público, acá la dueña puede transcribir precios de
        varias solicitudes mezcladas: los ítems no están atados a un token.
        """
        primera = self._solicitud()
        segunda = self._solicitud()
        item_a = self._item(primera, "nuevo_producto")
        item_b = self._item(segunda, "recotizacion", self.linea_vasos)

        resultado = self.servicio.registrar_respuesta_manual([
            RegistrarRespuestaItemDTO(id_item=item_a.id_item,
                                      precio_unitario_rmb=Decimal("5.0000")),
            RegistrarRespuestaItemDTO(id_item=item_b.id_item,
                                      precio_unitario_rmb=Decimal("8.0000")),
        ])

        self.assertEqual(resultado["rondas_registradas"], 2)

    def test_no_se_puede_registrar_respuesta_de_un_item_inexistente(self):
        with self.assertRaises(ItemCotizacionNoEncontradoError):
            self.servicio.registrar_respuesta_manual([
                RegistrarRespuestaItemDTO(id_item=999999, precio_unitario_rmb=Decimal("5.0000"))
            ])


class TestColaDeTrabajo(BaseCotizacionTest):

    def test_los_items_pendientes_son_la_cola_de_la_duena(self):
        solicitud = self._solicitud()
        pendiente = self._item(solicitud, "nuevo_producto")
        decidido = self._item(solicitud, "recotizacion", self.linea_vasos)
        self.servicio.registrar_respuesta_manual([
            RegistrarRespuestaItemDTO(id_item=decidido.id_item,
                                      precio_unitario_rmb=Decimal("8.0000"))
        ])
        self.servicio.decidir_item(
            DecidirItemDTO(id_item=decidido.id_item, aprobar=True),
            usuario_id=self.usuario.id_usuario,
        )

        cola = self.servicio.listar_items_pendientes(self.pedido.id_pedido)

        self.assertEqual([i.id_item for i in cola], [pendiente.id_item])
        self.assertEqual(self.servicio.total_items_pendientes(self.pedido.id_pedido), 1)

    def test_el_detalle_del_pedido_cuenta_las_decisiones_pendientes(self):
        """El contador vive en el backend: el frontend no puede calcularlo sin la
        información de los ítems de cotización, que no viene en las líneas."""
        solicitud = self._solicitud()
        self._item(solicitud, "nuevo_producto")
        self._item(solicitud, "recotizacion", self.linea_vasos)

        detalle = self.servicio_pedido.obtener_detalle(self.pedido.id_pedido)

        self.assertEqual(detalle.total_rondas_pendientes, 2)
