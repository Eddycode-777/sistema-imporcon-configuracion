from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from apps.supply.management.commands.seed_pedido_2026_g1 import (
    LINEAS_2026_G1,
    NOMBRE_AGENTE,
    NOTA_PEDIDO,
)
from apps.supply.models import (
    ModeloAgenteCompra,
    ModeloContenedor,
    ModeloLineaPedido,
    ModeloPedido,
    ModeloProveedor,
    ModeloRecepcionContenedor,
)


class SeedPedido2026G1CommandTests(TestCase):
    def test_crea_el_pedido_formal_con_diez_lineas_listas(self):
        call_command("seed_pedido_2026_g1", stdout=StringIO())

        agente = ModeloAgenteCompra.objects.get(nombre=NOMBRE_AGENTE)
        pedido = ModeloPedido.objects.get(nota_destino=NOTA_PEDIDO)
        lineas = pedido.lineas.order_by("codigo_item_excel")

        self.assertEqual(pedido.estado, "en_preparacion")
        self.assertEqual(pedido.id_agente, agente)
        self.assertEqual(lineas.count(), 10)
        self.assertFalse(lineas.exclude(estado_planificacion="listo").exists())
        self.assertFalse(lineas.exclude(estado_linea="activa").exists())
        self.assertFalse(lineas.filter(es_detalle_excel=True).exists())
        self.assertFalse(lineas.exclude(id_proveedor__id_agente=agente).exists())
        self.assertEqual(ModeloProveedor.objects.count(), 4)

        alas = lineas.get(codigo_item_excel="1848-1")
        self.assertEqual(alas.descripcion_nueva, "ALAS")
        self.assertEqual(alas.cantidad, Decimal("60"))
        self.assertEqual(alas.unidad_texto, "PCS")
        self.assertEqual(alas.precio_unitario_rmb, Decimal("3.5000"))
        self.assertEqual(alas.id_proveedor.codigo_tienda, "ZHENG YANG")

        globo = lineas.get(codigo_item_excel="1854-111")
        self.assertEqual(globo.cantidad, Decimal("2800"))
        self.assertEqual(globo.precio_unitario_rmb, Decimal("0.9800"))
        self.assertEqual(globo.id_proveedor.codigo_tienda, "C1-1599")

        for linea in lineas:
            self.assertIsNone(linea.producto_id)
            self.assertIsNone(linea.cantidad_pedida)
            self.assertIsNone(linea.precio_fob_usd)
            self.assertIsNone(linea.cartones)
            self.assertIsNone(linea.cbm_total)
            self.assertIsNone(linea.estado_cumplimiento)

        self.assertFalse(ModeloContenedor.objects.exists())
        self.assertFalse(ModeloRecepcionContenedor.objects.exists())

    def test_es_idempotente(self):
        call_command("seed_pedido_2026_g1", stdout=StringIO())
        call_command("seed_pedido_2026_g1", stdout=StringIO())

        self.assertEqual(ModeloPedido.objects.filter(nota_destino=NOTA_PEDIDO).count(), 1)
        self.assertEqual(ModeloLineaPedido.objects.count(), len(LINEAS_2026_G1))
        self.assertEqual(ModeloAgenteCompra.objects.filter(nombre=NOMBRE_AGENTE).count(), 1)
        self.assertEqual(ModeloProveedor.objects.count(), 4)

    def test_dry_run_no_escribe_datos(self):
        salida = StringIO()

        call_command("seed_pedido_2026_g1", dry_run=True, stdout=salida)

        self.assertFalse(ModeloPedido.objects.exists())
        self.assertFalse(ModeloLineaPedido.objects.exists())
        self.assertFalse(ModeloAgenteCompra.objects.exists())
        self.assertFalse(ModeloProveedor.objects.exists())
        self.assertIn("no se escribió ningún dato", salida.getvalue())

    def test_actualizar_sincroniza_y_elimina_solo_extras_del_pedido_prueba(self):
        call_command("seed_pedido_2026_g1", stdout=StringIO())
        pedido = ModeloPedido.objects.get(nota_destino=NOTA_PEDIDO)
        agente = pedido.id_agente
        extra = ModeloLineaPedido.objects.create(
            id_pedido=pedido,
            descripcion_nueva="LÍNEA SOBRANTE",
            cantidad=1,
        )
        ajeno = ModeloPedido.objects.create(
            numero_pedido="PED-9999",
            id_agente=agente,
            nota_destino="PEDIDO AJENO",
        )
        linea_ajena = ModeloLineaPedido.objects.create(
            id_pedido=ajeno,
            descripcion_nueva="NO BORRAR",
            cantidad=1,
        )

        call_command("seed_pedido_2026_g1", actualizar=True, stdout=StringIO())

        self.assertFalse(ModeloLineaPedido.objects.filter(pk=extra.pk).exists())
        self.assertTrue(ModeloLineaPedido.objects.filter(pk=linea_ajena.pk).exists())
        self.assertEqual(pedido.lineas.count(), 10)

    def test_recrear_reemplaza_solo_el_pedido_de_prueba_en_preparacion(self):
        call_command("seed_pedido_2026_g1", stdout=StringIO())
        anterior = ModeloPedido.objects.get(nota_destino=NOTA_PEDIDO)
        ajeno = ModeloPedido.objects.create(
            numero_pedido="PED-9999",
            id_agente=anterior.id_agente,
            nota_destino="PEDIDO AJENO",
        )

        call_command("seed_pedido_2026_g1", recrear=True, stdout=StringIO())

        nuevo = ModeloPedido.objects.get(nota_destino=NOTA_PEDIDO)
        self.assertNotEqual(nuevo.pk, anterior.pk)
        self.assertTrue(ModeloPedido.objects.filter(pk=ajeno.pk).exists())
        self.assertEqual(nuevo.lineas.count(), 10)

    def test_recrear_no_elimina_un_pedido_que_ya_paso_a_gestion(self):
        call_command("seed_pedido_2026_g1", stdout=StringIO())
        pedido = ModeloPedido.objects.get(nota_destino=NOTA_PEDIDO)
        pedido.estado = "en_gestion_con_agente"
        pedido.save(update_fields=["estado"])

        with self.assertRaises(CommandError):
            call_command("seed_pedido_2026_g1", recrear=True, stdout=StringIO())

        self.assertTrue(ModeloPedido.objects.filter(pk=pedido.pk).exists())
        self.assertEqual(pedido.lineas.count(), 10)

