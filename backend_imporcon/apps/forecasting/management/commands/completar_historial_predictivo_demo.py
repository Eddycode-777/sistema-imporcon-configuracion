"""Completa las semanas DEMO ausentes desde la fuente del modelo activo."""

from __future__ import annotations

import csv
import hashlib
import json
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone as dt_timezone
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.catalog.infrastructure.models import ModeloProducto
from apps.inventory.infrastructure.models import (
    ModeloMovimientoInventario,
    ModeloOperacionInventario,
)
from apps.sales.infrastructure.models import (
    ModeloDetalleVenta,
    ModeloPago,
    ModeloPagoAplicacion,
    ModeloPagoMedio,
    ModeloVenta,
)


class Command(BaseCommand):
    help = (
        "Crea solo las semanas DEMO-NV ausentes usando el historial sintetico "
        "que acompana a los modelos Prophet activos."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--aplicar",
            action="store_true",
            help="Confirma la escritura; sin esta opcion solo muestra la vista previa.",
        )
        parser.add_argument(
            "--restaurar",
            type=str,
            help="Elimina lo creado y restaura aperturas desde un respaldo del comando.",
        )

    def handle(self, *args, **options):
        if options["restaurar"]:
            self._restaurar(Path(options["restaurar"]))
            return

        objetivos = self._leer_objetivos()
        semanas_existentes = {
            self._inicio_semana(fecha)
            for fecha in ModeloVenta.objects.filter(
                codigo__startswith="DEMO-NV-"
            ).values_list("fecha_confirmacion__date", flat=True)
        }
        semanas_fuente = {semana for semana, _ in objetivos}
        faltantes = sorted(semanas_fuente - semanas_existentes)
        piezas = sum(
            cantidad
            for (semana, _), cantidad in objetivos.items()
            if semana in faltantes
        )
        self.stdout.write(
            f"Semanas fuente: {len(semanas_fuente)}; ya cargadas: "
            f"{len(semanas_fuente & semanas_existentes)}; por crear: "
            f"{len(faltantes)} ({piezas:,} piezas)."
        )
        if not faltantes:
            self.stdout.write(self.style.SUCCESS("El historial DEMO ya esta completo."))
            return
        if not options["aplicar"]:
            self.stdout.write(self.style.WARNING("Vista previa: no se modifico la base."))
            return

        referencia = (
            ModeloVenta.objects.filter(codigo__startswith="DEMO-NV-")
            .select_related("cliente", "confirmada_por")
            .first()
        )
        if referencia is None:
            raise CommandError("Debe existir al menos una venta DEMO-NV de referencia.")

        productos = {
            producto.nombre.strip().casefold(): producto
            for producto in ModeloProducto.objects.filter(
                codigo_interno__startswith="DEMO-P",
                familia_predictiva__isnull=False,
            ).select_related("familia_predictiva", "configuracion_inventario__operacion_apertura")
            .prefetch_related("presentaciones")
        }
        nombres_fuente = {nombre for _, nombre in objetivos}
        sin_producto = sorted(nombres_fuente - set(productos))
        if sin_producto:
            raise CommandError(f"Productos del dataset sin correspondencia: {sin_producto[:5]}.")

        respaldo = self._ruta_respaldo()
        aperturas = {
            str(producto.pk): producto.configuracion_inventario.operacion_apertura.movimientos.get(
                producto=producto
            ).cantidad_base
            for producto in productos.values()
        }
        datos_respaldo = {
            "creado_en": datetime.now(dt_timezone.utc).isoformat(),
            "codigos_venta": [],
            "aperturas": aperturas,
        }
        respaldo.write_text(
            json.dumps(datos_respaldo, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        with transaction.atomic():
            incrementos = defaultdict(int)
            for semana in faltantes:
                codigo = f"DEMO-NV-H-{semana:%Y%m%d}"
                fecha_hora = timezone.make_aware(datetime.combine(semana, time(10, 0)))
                operacion = ModeloOperacionInventario.objects.create(
                    tipo="salida_venta",
                    origen="demo_predictivo_historial",
                    referencia_origen=codigo,
                    clave_idempotencia=f"demo-hist-op-{semana:%Y%m%d}",
                    huella_solicitud=self._huella(f"op-{codigo}"),
                    responsable=referencia.confirmada_por,
                    motivo="Historial sintetico alineado con el modelo predictivo.",
                )
                ModeloOperacionInventario.objects.filter(pk=operacion.pk).update(
                    fecha_confirmacion=fecha_hora
                )
                venta = ModeloVenta.objects.create(
                    codigo=codigo,
                    cliente=referencia.cliente,
                    estado="confirmada",
                    condicion_pago="contado",
                    descuento_habitual_snapshot=Decimal("0.00"),
                    descuento_aplicado=Decimal("0.00"),
                    subtotal_bruto=Decimal("0.00"),
                    monto_descuento=Decimal("0.00"),
                    total_neto=Decimal("0.00"),
                    identidad_verificada=True,
                    verificada_por=referencia.confirmada_por,
                    fecha_verificacion=fecha_hora,
                    confirmada_por=referencia.confirmada_por,
                    fecha_confirmacion=fecha_hora,
                    operacion_inventario=operacion,
                    clave_idempotencia=f"demo-hist-venta-{semana:%Y%m%d}",
                    huella_solicitud=self._huella(codigo),
                )
                total = Decimal("0.00")
                for (semana_objetivo, nombre), cantidad in objetivos.items():
                    if semana_objetivo != semana or cantidad <= 0:
                        continue
                    producto = productos[nombre]
                    presentacion = min(
                        (item for item in producto.presentaciones.all() if item.activa),
                        key=lambda item: (item.cantidad_contenida, item.pk),
                    )
                    precio = presentacion.precio_lista_bs
                    subtotal = precio * cantidad
                    detalle = ModeloDetalleVenta.objects.create(
                        venta=venta,
                        presentacion=presentacion,
                        codigo_snapshot=producto.codigo_interno,
                        descripcion_snapshot=producto.nombre,
                        presentacion_snapshot=presentacion.nombre,
                        factor_snapshot=1,
                        precio_base_snapshot=precio,
                        cantidad_presentacion=cantidad,
                        cantidad_base=cantidad,
                        precio_presentacion=precio,
                        subtotal_bruto=subtotal,
                        monto_descuento=Decimal("0.00"),
                        subtotal_neto=subtotal,
                    )
                    ModeloMovimientoInventario.objects.create(
                        operacion=operacion,
                        producto=producto,
                        presentacion=presentacion,
                        direccion="salida",
                        cantidad_presentacion=cantidad,
                        factor_base_aplicado=1,
                        cantidad_base=cantidad,
                        referencia_detalle_origen=f"{codigo}:{detalle.pk}",
                    )
                    incrementos[producto.pk] += cantidad
                    total += subtotal
                ModeloVenta.objects.filter(pk=venta.pk).update(
                    subtotal_bruto=total, total_neto=total
                )
                pago = ModeloPago.objects.create(
                    codigo=f"DEMO-PG-H-{semana:%Y%m%d}",
                    cliente=venta.cliente,
                    tipo="pago_venta",
                    estado="confirmado",
                    monto_total_aplicado=total,
                    deuda_anterior=Decimal("0.00"),
                    deuda_nueva=Decimal("0.00"),
                    fecha_pago=fecha_hora + timedelta(hours=1),
                    registrado_por=referencia.confirmada_por,
                    observacion="Pago sintetico del historial predictivo.",
                    clave_idempotencia=f"demo-hist-pago-{semana:%Y%m%d}",
                    huella_solicitud=self._huella(f"pago-{codigo}"),
                )
                ModeloPagoMedio.objects.create(
                    pago=pago,
                    medio="transferencia",
                    monto_aplicado=total,
                    monto_recibido=total,
                    cambio=Decimal("0.00"),
                    referencia=f"TR-{codigo}",
                )
                ModeloPagoAplicacion.objects.create(
                    pago=pago, venta=venta, monto_aplicado=total
                )
                datos_respaldo["codigos_venta"].append(codigo)

            for producto_id, incremento in incrementos.items():
                apertura = ModeloMovimientoInventario.objects.get(
                    producto_id=producto_id,
                    operacion__origen="demo_predictivo",
                    operacion__tipo="apertura",
                )
                apertura.cantidad_presentacion += incremento
                apertura.cantidad_base += incremento
                apertura.save(update_fields=["cantidad_presentacion", "cantidad_base"])

            respaldo.write_text(
                json.dumps(datos_respaldo, ensure_ascii=False, indent=2), encoding="utf-8"
            )

        self.stdout.write(self.style.SUCCESS("Historial DEMO completado correctamente."))
        self.stdout.write(f"Respaldo recuperable: {respaldo}")

    def _leer_objetivos(self):
        raiz = Path(settings.FORECASTING_MODELS_DIR).parent / "auditoria"
        ruta_catalogo = raiz / "catalogo_demo.csv"
        ruta_detalles = raiz / "detalles_pedidos_sinteticos.csv"
        if not ruta_catalogo.exists() or not ruta_detalles.exists():
            raise CommandError("No se encontraron los archivos de auditoria del modelo activo.")
        with ruta_catalogo.open(encoding="utf-8-sig", newline="") as archivo:
            nombres = {
                fila["codigo"]: fila["nombre"].strip().casefold()
                for fila in csv.DictReader(archivo)
            }
        objetivos = defaultdict(int)
        with ruta_detalles.open(encoding="utf-8-sig", newline="") as archivo:
            for fila in csv.DictReader(archivo):
                nombre = nombres.get(fila["producto"])
                if nombre is not None:
                    objetivos[(self._inicio_semana(date.fromisoformat(fila["fecha"])), nombre)] += int(
                        fila["cantidad_solicitada"]
                    )
        familias_activas = set(
            ModeloProducto.objects.filter(
                codigo_interno__startswith="DEMO-P",
                familia_predictiva__isnull=False,
            ).values_list("familia_predictiva__codigo", flat=True)
        )
        nombres_activos = set(
            ModeloProducto.objects.filter(
                codigo_interno__startswith="DEMO-P",
                familia_predictiva__codigo__in=familias_activas,
            ).values_list("nombre", flat=True)
        )
        nombres_activos = {nombre.strip().casefold() for nombre in nombres_activos}
        return {
            clave: valor for clave, valor in objetivos.items() if clave[1] in nombres_activos
        }

    @staticmethod
    def _inicio_semana(fecha):
        return fecha - timedelta(days=fecha.weekday())

    @staticmethod
    def _huella(texto):
        return hashlib.sha256(texto.encode("utf-8")).hexdigest()

    @staticmethod
    def _ruta_respaldo():
        directorio = Path(settings.BASE_DIR).parent / "outputs" / "backups"
        directorio.mkdir(parents=True, exist_ok=True)
        return directorio / f"historial_predictivo_completo_{datetime.now():%Y%m%d_%H%M%S}.json"

    def _restaurar(self, ruta):
        if not ruta.exists():
            raise CommandError(f"No existe el respaldo: {ruta}")
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        codigos = datos.get("codigos_venta", [])
        with transaction.atomic():
            ventas = list(ModeloVenta.objects.filter(codigo__in=codigos))
            pagos_ids = list(
                ModeloPago.objects.filter(aplicaciones__venta__in=ventas)
                .values_list("pk", flat=True)
                .distinct()
            )
            ModeloPagoAplicacion.objects.filter(venta__in=ventas).delete()
            ModeloPagoMedio.objects.filter(pago_id__in=pagos_ids).delete()
            ModeloPago.objects.filter(pk__in=pagos_ids).delete()
            ModeloDetalleVenta.objects.filter(venta__in=ventas).delete()
            operaciones = [venta.operacion_inventario for venta in ventas]
            ModeloVenta.objects.filter(pk__in=[venta.pk for venta in ventas]).delete()
            ModeloMovimientoInventario.objects.filter(operacion__in=operaciones).delete()
            ModeloOperacionInventario.objects.filter(
                pk__in=[operacion.pk for operacion in operaciones]
            ).delete()
            for producto_id, cantidad in datos.get("aperturas", {}).items():
                ModeloMovimientoInventario.objects.filter(
                    producto_id=int(producto_id),
                    operacion__origen="demo_predictivo",
                    operacion__tipo="apertura",
                ).update(cantidad_presentacion=cantidad, cantidad_base=cantidad)
        self.stdout.write(self.style.SUCCESS(f"Respaldo restaurado: {ruta}"))
