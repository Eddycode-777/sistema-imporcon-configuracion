"""
Pruebas del ciclo de vida del pedido — sección 4 del spec.

Cubren el armado en preparación, el paso a gestión con el agente y la ventana de 48
horas.

Varias de estas pruebas existen por bugs que se encontraron al escribirlas. Cada
comentario `REGRESIÓN` marca una que fallaría si se volviera a introducir el
problema: son las que justifican su propia existencia.
"""

from datetime import timedelta
from decimal import Decimal
import unittest

from django.utils import timezone

from apps.supply.application.dtos.cotizacion_dto import RegistrarConsultaReferenciaDTO
from apps.supply.application.dtos.pedido_dto import (
    ActualizarLineaDTO,
    ActualizarPedidoDTO,
    CrearLineaDTO,
    CrearPedidoDTO,
    CrearProveedorDTO,
    RegistrarPrecioNegociadoDTO,
)
from apps.supply.domain.exceptions import (
    AgenteNoEncontradoError,
    CampoObligatorioError,
    LineaNoEncontradaError,
    LineaNoModificableError,
    OperacionNoPermitidaError,
    ProveedorNoEncontradoError,
    RevisionSinMotivoError,
    TransicionInvalidaError,
    Ventana48hVencidaError,
)
from apps.supply.infrastructure.models import (
    ModeloItemCotizacion,
    ModeloLineaPedido,
    ModeloPedido,
    ModeloRondaCotizacion,
)
from apps.supply.tests.base import BaseSupplyConServiciosTest


class TestCatalogosAbastecimiento(BaseSupplyConServiciosTest):

    def test_codigo_de_tienda_no_se_duplica_por_mayusculas(self):
        servicio = self._servicio_pedido()
        servicio.registrar_proveedor(CrearProveedorDTO(codigo_tienda="Shop-77"))

        with self.assertRaises(OperacionNoPermitidaError):
            servicio.registrar_proveedor(CrearProveedorDTO(codigo_tienda="shop-77"))


class TestArmadoEnPreparacion(BaseSupplyConServiciosTest):

    def setUp(self):
        super().setUp()
        self.id_agente = self._agente()
        self.servicio = self._servicio_pedido()

    def _pedido(self, nota="Contenedor enero"):
        return self.servicio.crear_pedido(
            CrearPedidoDTO(agente_compra_id=self.id_agente, nota_destino=nota)
        )

    def test_el_pedido_nace_en_preparacion(self):
        pedido = self._pedido()

        self.assertEqual(pedido.estado, "en_preparacion")
        self.assertEqual(pedido.agente_compra_id, self.id_agente)
        self.assertEqual(pedido.numero_pedido, "PED-0001")
        self.assertIsNone(pedido.fecha_paso_gestion)

    def test_se_puede_guardar_un_pedido_sin_ninguna_linea(self):
        """El spec (4.1) lo dice explícito: el pedido puede guardarse con 0 productos."""
        detalle = self.servicio.obtener_detalle(self._pedido().id_pedido)

        self.assertEqual(detalle.lineas, [])

    def test_listado_informa_total_de_productos_activos(self):
        pedido = self._pedido()
        self.servicio.agregar_linea(
            pedido.id_pedido, CrearLineaDTO(descripcion_nueva="Globos", cantidad=Decimal("10"))
        )
        self.servicio.agregar_linea(
            pedido.id_pedido, CrearLineaDTO(descripcion_nueva="Vasos", cantidad=Decimal("20"))
        )

        listado = self.servicio.listar_pedidos()

        self.assertEqual(listado[0].total_productos, 2)

    def test_los_numeros_de_pedido_corren(self):
        primero = self._pedido("Enero")
        segundo = self._pedido("Febrero")

        self.assertEqual(primero.numero_pedido, "PED-0001")
        self.assertEqual(segundo.numero_pedido, "PED-0002")

    def test_no_se_puede_crerar_un_pedido_con_un_agente_inexistente(self):
        with self.assertRaises(AgenteNoEncontradoError):
            self.servicio.crear_pedido(CrearPedidoDTO(agente_compra_id=99999))

    def test_una_linea_exige_producto_o_descripcion(self):
        pedido = self._pedido()
        with self.assertRaises(CampoObligatorioError):
            self.servicio.agregar_linea(
                pedido.id_pedido, CrearLineaDTO(cantidad=Decimal("100"))
            )

    def test_una_linea_puede_agregarse_con_cantidad_cero(self):
        """
        La cantidad en cero es válida al preparar.

        La dueña anota primero "necesito glos de colores" y después define cuánto. Si el
        sistema exigiera cantidad desde el alta, esa nota inicial no se podría guardar.
        """
        pedido = self._pedido()
        linea = self.servicio.agregar_linea(
            pedido.id_pedido, CrearLineaDTO(descripcion_nueva="Glos de colores")
        )

        self.assertEqual(linea.cantidad, Decimal("0"))

    # ── REGRESIÓN: el nombre del dominio no es el nombre de la columna ──────────

    def test_el_proveedor_queda_realmente_vinculado_en_la_linea(self):
        """
        El servicio pide `proveedor_id`; la columna se llama `id_proveedor_id`.

        Con `setattr(modelo, "proveedor_id", ...)` Django crea un atributo nuevo que no
        es un campo: `save()` lo ignora y el proveedor no se guarda. El método devolvía
        la entidad con el valor correcto, así que la prueba con un repositorio falso
        pasaba y el bug solo aparecía mirando el pedido en la base.
        """
        id_proveedor = self._proveedor()
        pedido = self._pedido()

        linea = self.servicio.agregar_linea(
            pedido.id_pedido,
            CrearLineaDTO(
                descripcion_nueva="Vasos descartables",
                proveedor_id=id_proveedor,
                cantidad=Decimal("5000"),
            ),
        )

        # Lo que dice el servicio...
        self.assertEqual(linea.proveedor_id, id_proveedor)
        # ...y lo que quedó realmente en la base.
        self.assertEqual(ModeloLineaPedido.objects.get(id_linea=linea.id_linea).id_proveedor_id,
                         id_proveedor)

    # ── REGRESIÓN: la regla de proveedor era más restrictiva que el spec ───────

    def test_se_pueden_vincular_proveedores_distintos_en_el_mismo_pedido(self):
        """
        El spec dice que la línea "solo vincula proveedores existentes o creados
        manualmente", sin exigir que ese proveedor esté en otra línea del mismo pedido.

        Se comparan precios producto por producto en tiendas distintas, así que
        bloquear el segundo proveedor haría que el pedido real no se pueda registrar.
        """
        primero = self._proveedor("TIENDA-A")
        segundo = self._proveedor("TIENDA-B")
        pedido = self._pedido()

        linea_a = self.servicio.agregar_linea(
            pedido.id_pedido,
            CrearLineaDTO(descripcion_nueva="Vasos", proveedor_id=primero,
                          cantidad=Decimal("1000")),
        )
        linea_b = self.servicio.agregar_linea(
            pedido.id_pedido,
            CrearLineaDTO(descripcion_nueva="Servilletas", proveedor_id=segundo,
                          cantidad=Decimal("2000")),
        )

        self.assertEqual(linea_a.proveedor_id, primero)
        self.assertEqual(linea_b.proveedor_id, segundo)

    def test_no_se_puede_vincular_un_proveedor_inexistente(self):
        pedido = self._pedido()
        with self.assertRaises(ProveedorNoEncontradoError):
            self.servicio.agregar_linea(
                pedido.id_pedido, CrearLineaDTO(descripcion_nueva="Vasos", proveedor_id=55555)
            )

    def test_los_datos_del_pedido_no_se_editan_despues_del_paso_a_gestion(self):
        pedido = self._pedido()
        self.servicio.pasar_a_gestion_con_agente(
            id_pedido=pedido.id_pedido,
            precios=[],
            usuario_id=self.usuario.id_usuario,
        )

        with self.assertRaises(OperacionNoPermitidaError):
            self.servicio.actualizar_pedido(
                pedido.id_pedido, ActualizarPedidoDTO(nota_destino="otro destino")
            )

    # ── REGRESIÓN: el agente del pedido no se actualizaba ─────────────────────

    def test_cambiar_el_agente_del_pedido_se_guarda_de_verdad(self):
        """
        `actualizar_pedido` traducía `agente_compra_id`, que no existe como columna:
        la columna real es `id_agente_id`. El `setattr` creaba un atributo que `save()`
        descartaba, así que la respuesta decía el agente nuevo y la base guardaba el
        viejo.
        """
        otro_agente = self._agente("Agente Guangzhou")
        pedido = self._pedido()

        actualizada = self.servicio.actualizar_pedido(
            pedido.id_pedido, ActualizarPedidoDTO(agente_compra_id=otro_agente)
        )

        self.assertEqual(actualizada.agente_compra_id, otro_agente)
        self.assertEqual(ModeloPedido.objects.get(id_pedido=pedido.id_pedido).id_agente_id,
                         otro_agente)

    def test_actualizar_una_linea_no_toca_el_precio_ya_registrado(self):
        """Editar la descripción en preparación no puede pisar el precio."""
        pedido = self._pedido()
        linea = self.servicio.agregar_linea(
            pedido.id_pedido, CrearLineaDTO(descripcion_nueva="Vasos", cantidad=Decimal("1000"))
        )
        ModeloLineaPedido.objects.filter(id_linea=linea.id_linea).update(
            precio_unitario_rmb=Decimal("3.5000")
        )

        actualizada = self.servicio.actualizar_linea(
            linea.id_linea, ActualizarLineaDTO(descripcion_nueva="Vasos descartables 500ml")
        )

        self.assertEqual(actualizada.descripcion, "Vasos descartables 500ml")
        self.assertEqual(
            ModeloLineaPedido.objects.get(id_linea=linea.id_linea).precio_unitario_rmb,
            Decimal("3.5000"),
        )

    # ── REGRESIÓN: desmarcar una revisión no borraba el motivo ─────────────────

    def test_desmarcar_una_revision_borra_el_motivo(self):
        """
        `actualizar_linea` ignora los `None` porque en una actualización parcial
        `None` significa "no me fijes". Eso hacía que al desmarcar la marca, el motivo
        viejo se quedara pegado en la línea: una revisión sin marca que todavía
        explicaba qué había que revisar.
        """
        pedido = self._pedido()
        linea = self.servicio.agregar_linea(
            pedido.id_pedido, CrearLineaDTO(descripcion_nueva="Vasos", cantidad=Decimal("1000"))
        )

        marcada = self.servicio.marcar_requiere_revision(
            linea.id_linea, requiere=True, motivo="Confirmar si el vaso es de 500ml"
        )
        self.assertEqual(marcada.motivo_revision, "Confirmar si el vaso es de 500ml")

        desmarcada = self.servicio.marcar_requiere_revision(
            linea.id_linea, requiere=False, motivo=None
        )

        self.assertFalse(desmarcada.requiere_revision)
        self.assertIsNone(desmarcada.motivo_revision)
        self.assertIsNone(
            ModeloLineaPedido.objects.get(id_linea=linea.id_linea).motivo_revision
        )

    def test_marcar_revision_exige_motivo(self):
        pedido = self._pedido()
        linea = self.servicio.agregar_linea(
            pedido.id_pedido, CrearLineaDTO(descripcion_nueva="Vasos")
        )

        with self.assertRaises(RevisionSinMotivoError):
            self.servicio.marcar_requiere_revision(linea.id_linea, requiere=True, motivo="  ")

    def test_consulta_de_precio_no_toca_el_precio_de_la_linea(self):
        """Un precio de referencia es informativo: no fija el precio real."""
        pedido = self._pedido()
        linea = self.servicio.agregar_linea(
            pedido.id_pedido, CrearLineaDTO(descripcion_nueva="Vasos", cantidad=Decimal("1000"))
        )

        self.servicio.registrar_consulta_referencia(
            RegistrarConsultaReferenciaDTO(
                id_linea=linea.id_linea,
                precio_referencia_rmb=Decimal("3.8000"),
                nota="Le pregunté por WhatsApp",
            )
        )

        self.assertEqual(
            self.servicio.obtener_ultimo_precio_referencia(linea.id_linea), Decimal("3.8000")
        )
        self.assertIsNone(
            ModeloLineaPedido.objects.get(id_linea=linea.id_linea).precio_unitario_rmb
        )


class TestPasoAGestionConAgente(BaseSupplyConServiciosTest):
    """Sección 4.4: el registro manual masivo de precios reales."""

    def setUp(self):
        super().setUp()
        self.id_agente = self._agente()
        self.servicio = self._servicio_pedido()
        self.pedido = self.servicio.crear_pedido(
            CrearPedidoDTO(agente_compra_id=self.id_agente, nota_destino="Contenedor enero")
        )
        self.linea_vasos = self.servicio.agregar_linea(
            self.pedido.id_pedido,
            CrearLineaDTO(
                descripcion_nueva="Vasos descartables 500ml",
                cantidad=Decimal("5000"),
                precio_unitario_rmb=Decimal("3.5000"),
            ),
        )
        self.linea_guantes = self.servicio.agregar_linea(
            self.pedido.id_pedido,
            CrearLineaDTO(
                descripcion_nueva="Guantes de nitrilo",
                cantidad=Decimal("2000"),
                precio_unitario_rmb=Decimal("12.0000"),
            ),
        )
        self.servicio.cambiar_estado_planificacion(self.linea_vasos.id_linea, "listo")
        self.servicio.cambiar_estado_planificacion(self.linea_guantes.id_linea, "listo")

    def _precios(self):
        return [
            RegistrarPrecioNegociadoDTO(
                id_linea=self.linea_vasos.id_linea, precio_unitario_rmb=Decimal("3.5000")
            ),
            RegistrarPrecioNegociadoDTO(
                id_linea=self.linea_guantes.id_linea, precio_unitario_rmb=Decimal("12.0000")
            ),
        ]

    def test_el_paso_fija_precio_genera_items_y_no_confirma_el_pedido(self):
        resultado = self.servicio.pasar_a_gestion_con_agente(
            id_pedido=self.pedido.id_pedido,
            precios=self._precios(),
            usuario_id=self.usuario.id_usuario,
        )

        self.assertEqual(resultado.pedido.estado, "en_gestion_con_agente")
        # `confirmado` lo alcanza el Excel de cierre, que es de otro documento.
        self.assertNotEqual(resultado.pedido.estado, "confirmado")
        self.assertEqual(resultado.lineas_armado_original, 2)
        self.assertEqual(resultado.items_registro_directo, 2)
        self.assertTrue(resultado.url_pdf)

        self.assertEqual(
            ModeloLineaPedido.objects.get(id_linea=self.linea_vasos.id_linea).precio_unitario_rmb,
            Decimal("3.5000"),
        )

    def test_cada_linea_genera_un_item_de_registro_directo_ya_aprobado(self):
        """
        El spec pide que el paso genere el registro aunque no haya nada que cotizar.

        El ítem nace aprobado y con `via_respuesta = manual_directa`: el precio ya se
        acordó en persona, así que dejarlo pendiente obligaría a la dueña a aprobar
        algo que ya ocurrió.
        """
        self.servicio.pasar_a_gestion_con_agente(
            id_pedido=self.pedido.id_pedido,
            precios=self._precios(),
            usuario_id=self.usuario.id_usuario,
        )

        items = ModeloItemCotizacion.objects.filter(tipo="registro_directo")
        self.assertEqual(items.count(), 2)
        for item in items:
            self.assertEqual(item.estado_item, "aprobado")
            self.assertIsNone(item.id_solicitud_id)

            ronda = ModeloRondaCotizacion.objects.get(id_item_id=item.id_item)
            self.assertEqual(ronda.decision, "aprobado")
            self.assertEqual(ronda.via_respuesta, "manual_directa")
            self.assertEqual(ronda.numero_ronda, 1)

    def test_el_paso_a_gestion_registra_solo_la_fecha_de_inicio(self):
        resultado = self.servicio.pasar_a_gestion_con_agente(
            id_pedido=self.pedido.id_pedido,
            precios=self._precios(),
            usuario_id=self.usuario.id_usuario,
        )

        self.assertEqual(resultado.pedido.fecha_paso_gestion, self.ahora)

    def test_exige_precio_de_todas_las_lineas_activas(self):
        """
        Un payload parcial dejaría líneas en gestión sin precio real ni ítem de
        historial, y la única forma de completarlas después sería el ciclo formal: peor
        que pedir la confirmación ahora.
        """
        with self.assertRaises(OperacionNoPermitidaError) as contexto:
            self.servicio.pasar_a_gestion_con_agente(
                id_pedido=self.pedido.id_pedido,
                precios=self._precios()[:1],
                usuario_id=self.usuario.id_usuario,
            )

        self.assertIn("#%s" % self.linea_guantes.id_linea, str(contexto.exception))

    def test_rechaza_el_precio_de_una_linea_que_no_pertenece_al_pedido(self):
        with self.assertRaises(LineaNoEncontradaError):
            self.servicio.pasar_a_gestion_con_agente(
                id_pedido=self.pedido.id_pedido,
                precios=self._precios() + [
                    RegistrarPrecioNegociadoDTO(
                        id_linea=99999, precio_unitario_rmb=Decimal("1.0000")
                    )
                ],
                usuario_id=self.usuario.id_usuario,
            )

    def test_un_pedido_sin_lineas_puede_pasar_a_gestion(self):
        """El caso legítimo de cero líneas: un pedido todavía vacío."""
        vacio = self.servicio.crear_pedido(CrearPedidoDTO(agente_compra_id=self.id_agente))

        resultado = self.servicio.pasar_a_gestion_con_agente(
            id_pedido=vacio.id_pedido, precios=[], usuario_id=self.usuario.id_usuario
        )

        self.assertEqual(resultado.pedido.estado, "en_gestion_con_agente")
        self.assertEqual(resultado.items_registro_directo, 0)

    def test_no_se_puede_pasar_dos_veces_el_mismo_pedido_a_gestion(self):
        self.servicio.pasar_a_gestion_con_agente(
            id_pedido=self.pedido.id_pedido,
            precios=self._precios(),
            usuario_id=self.usuario.id_usuario,
        )

        with self.assertRaises(TransicionInvalidaError):
            self.servicio.pasar_a_gestion_con_agente(
                id_pedido=self.pedido.id_pedido,
                precios=self._precios(),
                usuario_id=self.usuario.id_usuario,
            )

    def test_una_linea_agregada_en_gestion_queda_separada_del_armado_original(self):
        self.servicio.pasar_a_gestion_con_agente(
            id_pedido=self.pedido.id_pedido,
            precios=self._precios(),
            usuario_id=self.usuario.id_usuario,
        )

        nueva = self.servicio.agregar_linea(
            self.pedido.id_pedido,
            CrearLineaDTO(descripcion_nueva="Más servilletas", cantidad=Decimal("1000")),
        )
        detalle = self.servicio.obtener_detalle(self.pedido.id_pedido)

        self.assertTrue(nueva.agregada_post_gestion)
        self.assertEqual([l.id_linea for l in detalle.armado_original],
                         [self.linea_vasos.id_linea, self.linea_guantes.id_linea])
        self.assertEqual([l.id_linea for l in detalle.agregadas_post_gestion],
                         [nueva.id_linea])

    def test_una_linea_nueva_en_gestion_tiene_que_cotizarse(self):
        """Agregar en gestión no fija precio: eso pasa por el ciclo de cotización."""
        self.servicio.pasar_a_gestion_con_agente(
            id_pedido=self.pedido.id_pedido,
            precios=self._precios(),
            usuario_id=self.usuario.id_usuario,
        )

        nueva = self.servicio.agregar_linea(
            self.pedido.id_pedido,
            CrearLineaDTO(descripcion_nueva="Más servilletas", cantidad=Decimal("1000")),
        )

        self.assertIsNone(
            ModeloLineaPedido.objects.get(id_linea=nueva.id_linea).precio_unitario_rmb
        )

    def test_el_paso_deja_historial_con_el_usuario_que_lo_hizo(self):
        self.servicio.pasar_a_gestion_con_agente(
            id_pedido=self.pedido.id_pedido,
            precios=self._precios(),
            usuario_id=self.usuario.id_usuario,
        )

        historial = self.servicio.listar_historial(self.pedido.id_pedido)

        self.assertEqual(len(historial), 1)
        self.assertEqual(historial[0]["usuario_id"], self.usuario.id_usuario)
        self.assertEqual(historial[0]["origen_cambio"], "cotizacion_posterior")

    def test_el_documento_generado_contiene_el_pedido(self):
        import os

        resultado = self.servicio.pasar_a_gestion_con_agente(
            id_pedido=self.pedido.id_pedido,
            precios=self._precios(),
            usuario_id=self.usuario.id_usuario,
        )

        ruta = os.path.join("media", resultado.url_pdf.lstrip("/media/").replace("/", os.sep))
        self.assertTrue(os.path.exists(ruta), "No se generó el documento en %s" % ruta)

        contenido = open(ruta, encoding="utf-8").read()
        self.assertIn("PED-0001", contenido)
        self.assertIn("Vasos descartables 500ml", contenido)
        self.assertIn("3.5000", contenido)
        # 5000 vasos a 3.50 más 2000 guantes a 12.00. El total es informativo, pero
        # calculable, así que se verifica.
        self.assertIn("41500.00", contenido)
        # La plantilla se arma con `%`, así que las llaves del CSS van sin escapar. Con
        # `{{` el navegador recibe CSS inválido y el documento sale sin formato.
        self.assertIn("width: 100%", contenido)
        self.assertNotIn("{{", contenido)
        os.remove(ruta)

    def test_un_pedido_cancelado_no_acepta_mas_lineas(self):
        self.servicio.cancelar_pedido(
            id_pedido=self.pedido.id_pedido,
            usuario_id=self.usuario.id_usuario,
            motivo="Se compro en otro proveedor",
        )

        with self.assertRaises(OperacionNoPermitidaError):
            self.servicio.agregar_linea(
                self.pedido.id_pedido, CrearLineaDTO(descripcion_nueva="Algo más")
            )


@unittest.skip("Regla retirada: el armado original ahora es de solo lectura sin ventana temporal.")
class TestVentana48Horas(BaseSupplyConServiciosTest):
    """
    La ventana de 48 horas, con reloj controlado.

    Estas pruebas son la razón de existir del contrato `IReloj`: sin reloj inyectado,
    habría que esperar dos días para comprobar que la ventana se cierra.
    """

    def setUp(self):
        super().setUp()
        self.id_agente = self._agente()
        self.servicio = self._servicio_pedido()
        self.pedido = self.servicio.crear_pedido(CrearPedidoDTO(agente_compra_id=self.id_agente))
        self.linea = self.servicio.agregar_linea(
            self.pedido.id_pedido,
            CrearLineaDTO(
                descripcion_nueva="Vasos",
                cantidad=Decimal("1000"),
                precio_unitario_rmb=Decimal("3.5000"),
            ),
        )
        self.servicio.cambiar_estado_planificacion(self.linea.id_linea, "listo")
        self.servicio.pasar_a_gestion_con_agente(
            id_pedido=self.pedido.id_pedido,
            precios=[RegistrarPrecioNegociadoDTO(
                id_linea=self.linea.id_linea, precio_unitario_rmb=Decimal("3.5000")
            )],
            usuario_id=self.usuario.id_usuario,
        )

    def _servicio_en(self, **delta):
        return self._servicio_pedido(reloj=self._reloj_en(self.ahora + timedelta(**delta)))

    def test_la_ventana_esta_abierta_durante_las_primeras_48_horas(self):
        self.assertTrue(self._servicio_en(hours=47).esta_ventana_48h_abierta(self.pedido.id_pedido))

    def test_la_ventana_se_cierra_a_las_48_horas_exactas(self):
        """El límite es inclusive: en el minuto exacto todavía se puede anular."""
        self.assertFalse(
            self._servicio_en(hours=48, minutes=1).esta_ventana_48h_abierta(self.pedido.id_pedido)
        )

    def test_se_puede_anular_una_linea_dentro_de_la_ventana(self):
        servicio = self._servicio_en(hours=10)

        anulada = servicio.anular_linea(self.linea.id_linea, self.usuario.id_usuario)

        self.assertEqual(anulada.estado_linea, "anulada")
        # Anulada no se borra: el registro tiene que sobrevivir.
        self.assertTrue(ModeloLineaPedido.objects.filter(id_linea=self.linea.id_linea).exists())

    def test_no_se_puede_anular_una_linea_vencida_la_ventana(self):
        servicio = self._servicio_en(hours=49)

        with self.assertRaises(Ventana48hVencidaError):
            servicio.anular_linea(self.linea.id_linea, self.usuario.id_usuario)

    def test_la_anulacion_queda_registrada_en_el_historial(self):
        self._servicio_en(hours=5).anular_linea(self.linea.id_linea, self.usuario.id_usuario)

        historial = self.servicio.listar_historial(self.pedido.id_pedido)

        self.assertEqual(historial[0]["origen_cambio"], "ventana_48h")
        self.assertIn("anulada", historial[0]["descripcion_cambio"])

    def test_una_linea_anulada_no_se_puede_editar_ni_borrar(self):
        servicio = self._servicio_en(hours=5)
        servicio.anular_linea(self.linea.id_linea, self.usuario.id_usuario)

        with self.assertRaises(LineaNoModificableError):
            servicio.actualizar_linea(
                self.linea.id_linea, ActualizarLineaDTO(cantidad=Decimal("2000"))
            )

    def test_no_se_puede_editar_el_precio_una_vez_en_gestion(self):
        """
        Aun dentro de las 48 horas, el precio NO se edita: solo se anula.

        Editar el precio dejaría al agente con un número en el que no confió. Es la
        diferencia entre las dos cosas que la ventana habilita.
        """
        with self.assertRaises(LineaNoModificableError):
            self._servicio_en(hours=5).actualizar_linea(
                self.linea.id_linea, ActualizarLineaDTO(cantidad=Decimal("2000"))
            )

    def test_la_ventana_no_existe_antes_del_paso_a_gestion(self):
        nuevo = self.servicio.crear_pedido(CrearPedidoDTO(agente_compra_id=self.id_agente))

        self.assertFalse(self.servicio.esta_ventana_48h_abierta(nuevo.id_pedido))
