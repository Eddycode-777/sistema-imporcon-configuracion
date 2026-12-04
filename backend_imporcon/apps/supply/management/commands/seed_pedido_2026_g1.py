"""Carga el pedido formal de prueba usado para importar el Excel 2026-G1."""

from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.supply.infrastructure.repositories import RepositorioPedido
from apps.supply.management.commands.seed_supply_test_data import PROVEEDORES_PRUEBA
from apps.supply.models import (
    ModeloAgenteCompra,
    ModeloLineaPedido,
    ModeloPedido,
    ModeloProveedor,
)


NOMBRE_AGENTE = "Agente G (pruebas)"
NOTA_PEDIDO = "PRUEBA IMPORTACIÓN 2026-G1"

LINEAS_2026_G1 = (
    {
        "codigo_item_excel": "1848-1",
        "descripcion_nueva": "ALAS",
        "cantidad": Decimal("60"),
        "unidad_texto": "PCS",
        "precio_unitario_rmb": Decimal("3.5000"),
        "codigo_tienda": "ZHENG YANG",
    },
    {
        "codigo_item_excel": "1993-1",
        "descripcion_nueva": "LANZA PAPEL",
        "cantidad": Decimal("1500"),
        "unidad_texto": "PCS",
        "precio_unitario_rmb": Decimal("1.7500"),
        "codigo_tienda": "A3-6367",
    },
    {
        "codigo_item_excel": "1303-1",
        "descripcion_nueva": "ABRIDOR",
        "cantidad": Decimal("960"),
        "unidad_texto": "PCS",
        "precio_unitario_rmb": Decimal("1.3500"),
        "codigo_tienda": "D3-7966",
    },
    {
        "codigo_item_excel": "1303-2",
        "descripcion_nueva": "ABRIDOR",
        "cantidad": Decimal("960"),
        "unidad_texto": "PCS",
        "precio_unitario_rmb": Decimal("1.3500"),
        "codigo_tienda": "D3-7966",
    },
    {
        "codigo_item_excel": "1303-3",
        "descripcion_nueva": "ABRIDOR",
        "cantidad": Decimal("960"),
        "unidad_texto": "PCS",
        "precio_unitario_rmb": Decimal("1.3500"),
        "codigo_tienda": "D3-7966",
    },
    {
        "codigo_item_excel": "1303-4",
        "descripcion_nueva": "ABRIDOR",
        "cantidad": Decimal("960"),
        "unidad_texto": "PCS",
        "precio_unitario_rmb": Decimal("1.5500"),
        "codigo_tienda": "D3-7966",
    },
    {
        "codigo_item_excel": "1303-5",
        "descripcion_nueva": "ABRIDOR",
        "cantidad": Decimal("960"),
        "unidad_texto": "PCS",
        "precio_unitario_rmb": Decimal("1.6000"),
        "codigo_tienda": "D3-7966",
    },
    {
        "codigo_item_excel": "1854-67",
        "descripcion_nueva": "TABLERO",
        "cantidad": Decimal("400"),
        "unidad_texto": "PCS",
        "precio_unitario_rmb": Decimal("2.8000"),
        "codigo_tienda": "C1-1599",
    },
    {
        "codigo_item_excel": "1854-68",
        "descripcion_nueva": "TABLERO",
        "cantidad": Decimal("400"),
        "unidad_texto": "PCS",
        "precio_unitario_rmb": Decimal("2.8000"),
        "codigo_tienda": "C1-1599",
    },
    {
        "codigo_item_excel": "1854-111",
        "descripcion_nueva": "GLOBO",
        "cantidad": Decimal("2800"),
        "unidad_texto": "PCS",
        "precio_unitario_rmb": Decimal("0.9800"),
        "codigo_tienda": "C1-1599",
    },
)


class Command(BaseCommand):
    help = (
        "Crea o sincroniza el pedido de prueba 2026-G1 con sus diez líneas listas "
        "para pasar a gestión con el agente."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--actualizar",
            action="store_true",
            help=(
                "Actualiza agente, proveedores y líneas existentes; además elimina "
                "líneas extra únicamente del pedido de prueba en preparación."
            ),
        )
        parser.add_argument(
            "--recrear",
            action="store_true",
            help=(
                "Elimina y vuelve a crear únicamente el pedido de prueba. Solo se "
                "admite mientras ese pedido siga en preparación."
            ),
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Muestra la operación prevista sin escribir en la base de datos.",
        )

    def handle(self, *args, **options):
        if options["dry_run"]:
            self._mostrar_vista_previa(options["actualizar"], options["recrear"])
            return

        with transaction.atomic():
            agente = self._sincronizar_agente(options["actualizar"])
            proveedores = self._sincronizar_proveedores(agente, options["actualizar"])
            pedido = self._obtener_o_crear_pedido(agente, options["recrear"])
            creadas, actualizadas, conservadas, eliminadas = self._sincronizar_lineas(
                pedido, proveedores, options["actualizar"]
            )

        self.stdout.write(
            self.style.SUCCESS(
                "Pedido de prueba listo: "
                f"{pedido.numero_pedido} · {creadas} línea(s) creada(s), "
                f"{actualizadas} actualizada(s), {conservadas} conservada(s) y "
                f"{eliminadas} extra(s) eliminada(s)."
            )
        )

    def _pedidos_prueba(self):
        return ModeloPedido.objects.filter(
            nota_destino=NOTA_PEDIDO,
            id_agente__nombre=NOMBRE_AGENTE,
        ).order_by("id_pedido")

    def _mostrar_vista_previa(self, actualizar, recrear):
        pedidos = list(self._pedidos_prueba())
        if recrear and any(p.estado != "en_preparacion" for p in pedidos):
            raise CommandError(
                "No se puede recrear: existe un pedido de prueba que ya no está en preparación."
            )
        accion = "recrearía" if recrear and pedidos else "sincronizaría" if pedidos else "crearía"
        self.stdout.write(f"[Vista previa] Se {accion} el pedido: {NOTA_PEDIDO}")
        self.stdout.write(f"[Vista previa] Agente único: {NOMBRE_AGENTE}")
        self.stdout.write(
            "[Vista previa] Proveedores: "
            + ", ".join(p["codigo_tienda"] for p in PROVEEDORES_PRUEBA)
        )
        self.stdout.write(
            "[Vista previa] Líneas: "
            + ", ".join(l["codigo_item_excel"] for l in LINEAS_2026_G1)
        )
        if actualizar:
            self.stdout.write(
                "[Vista previa] Se actualizarían los datos existentes y se eliminarían "
                "líneas extra solo dentro del pedido de prueba."
            )
        self.stdout.write(self.style.WARNING("Vista previa finalizada: no se escribió ningún dato."))

    def _sincronizar_agente(self, actualizar):
        agente = ModeloAgenteCompra.objects.filter(nombre=NOMBRE_AGENTE).first()
        if agente is None:
            return ModeloAgenteCompra.objects.create(
                nombre=NOMBRE_AGENTE,
                empresa="Customer G · datos de prueba",
                email="eddymamanimamani9@gmail.com",
                fecha_registro=timezone.localdate(),
            )
        if actualizar:
            agente.empresa = "Customer G · datos de prueba"
            agente.email = "eddymamanimamani9@gmail.com"
            agente.save(update_fields=["empresa", "email"])
        return agente

    def _sincronizar_proveedores(self, agente, actualizar):
        proveedores = {}
        for datos in PROVEEDORES_PRUEBA:
            proveedor = ModeloProveedor.objects.filter(
                codigo_tienda=datos["codigo_tienda"]
            ).first()
            if proveedor is None:
                proveedor = ModeloProveedor.objects.create(
                    **datos,
                    id_agente=agente,
                    fecha_registro=timezone.localdate(),
                )
            elif actualizar:
                proveedor.nombre = datos["nombre"]
                proveedor.telefono = datos["telefono"]
                proveedor.linea_producto = datos["linea_producto"]
                proveedor.id_agente = agente
                proveedor.save(
                    update_fields=[
                        "nombre", "telefono", "linea_producto", "id_agente"
                    ]
                )
            elif proveedor.id_agente_id != agente.id_agente:
                proveedor.id_agente = agente
                proveedor.save(update_fields=["id_agente"])
            proveedores[proveedor.codigo_tienda] = proveedor
        return proveedores

    def _obtener_o_crear_pedido(self, agente, recrear):
        pedidos = list(self._pedidos_prueba().select_for_update())
        if len(pedidos) > 1 and not recrear:
            raise CommandError(
                "Existen varios pedidos marcados como prueba 2026-G1. Use --recrear "
                "para consolidarlos si todos siguen en preparación."
            )

        if recrear and pedidos:
            if any(p.estado != "en_preparacion" for p in pedidos):
                raise CommandError(
                    "No se puede recrear: el pedido de prueba ya no está en preparación."
                )
            for pedido in pedidos:
                pedido.delete()
            pedidos = []

        if pedidos:
            pedido = pedidos[0]
            if pedido.estado != "en_preparacion":
                raise CommandError(
                    "El pedido de prueba ya no está en preparación y no puede sincronizarse."
                )
            return pedido

        entidad = RepositorioPedido().crear(
            agente_compra_id=agente.id_agente,
            nota_destino=NOTA_PEDIDO,
            etiqueta_avance="listo_para_viaje",
        )
        return ModeloPedido.objects.get(pk=entidad.id_pedido)

    def _sincronizar_lineas(self, pedido, proveedores, actualizar):
        creadas = actualizadas = conservadas = eliminadas = 0
        codigos_esperados = {datos["codigo_item_excel"] for datos in LINEAS_2026_G1}

        for datos in LINEAS_2026_G1:
            codigo = datos["codigo_item_excel"]
            existentes = list(
                pedido.lineas.filter(
                    codigo_item_excel=codigo,
                    es_detalle_excel=False,
                ).order_by("id_linea")
            )
            if len(existentes) > 1:
                if not actualizar:
                    raise CommandError(
                        f"La línea {codigo} está duplicada en el pedido de prueba. "
                        "Use --actualizar para conservar una sola."
                    )
                ModeloLineaPedido.objects.filter(
                    pk__in=[linea.pk for linea in existentes[1:]]
                ).delete()
                eliminadas += len(existentes) - 1
                existentes = existentes[:1]

            valores = {
                "producto_id": None,
                "descripcion_nueva": datos["descripcion_nueva"],
                "id_proveedor": proveedores[datos["codigo_tienda"]],
                "proveedor_texto": datos["codigo_tienda"],
                "cantidad": datos["cantidad"],
                "cantidad_pedida": None,
                "unidad_texto": datos["unidad_texto"],
                "precio_unitario_rmb": datos["precio_unitario_rmb"],
                "precio_fob_usd": None,
                "id_grupo_carton": None,
                "cartones": None,
                "cbm_total": None,
                "estado_cumplimiento": None,
                "estado_linea": "activa",
                "estado_planificacion": "listo",
                "agregada_post_gestion": False,
                "estado_incorporacion": "aprobada",
                "requiere_revision": False,
                "motivo_revision": None,
                "es_detalle_excel": False,
                "estado_conciliacion": None,
            }

            if not existentes:
                ModeloLineaPedido.objects.create(
                    id_pedido=pedido,
                    codigo_item_excel=codigo,
                    **valores,
                )
                creadas += 1
            elif actualizar:
                linea = existentes[0]
                for campo, valor in valores.items():
                    setattr(linea, campo, valor)
                linea.save(update_fields=list(valores))
                actualizadas += 1
            else:
                conservadas += 1

        if actualizar:
            extras = pedido.lineas.filter(es_detalle_excel=False).exclude(
                codigo_item_excel__in=codigos_esperados
            )
            eliminadas += extras.count()
            extras.delete()

        return creadas, actualizadas, conservadas, eliminadas
