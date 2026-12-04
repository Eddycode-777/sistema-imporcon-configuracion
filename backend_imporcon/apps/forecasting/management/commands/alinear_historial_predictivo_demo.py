"""Alinea exclusivamente las ventas DEMO con el dataset activo de Prophet."""

from __future__ import annotations

import csv
import json
import math
from collections import defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Case, F, Sum, When, BigIntegerField

from apps.catalog.infrastructure.models import ModeloPresentacion, ModeloProducto
from apps.inventory.infrastructure.models import ModeloMovimientoInventario
from apps.sales.infrastructure.models import (
    ModeloDetalleVenta,
    ModeloPago,
    ModeloPagoAplicacion,
    ModeloPagoMedio,
    ModeloVenta,
)


class Command(BaseCommand):
    help = (
        "Ajusta las cantidades de las ventas DEMO-NV para reproducir la escala "
        "semanal del dataset con el que fueron entrenados los modelos activos."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--aplicar",
            action="store_true",
            help="Confirma la escritura. Sin esta opción solo se muestra la vista previa.",
        )
        parser.add_argument(
            "--restaurar",
            type=str,
            help="Restaura los valores desde un respaldo JSON creado por este comando.",
        )

    def handle(self, *args, **options):
        if options["restaurar"]:
            self._restaurar(Path(options["restaurar"]))
            return

        ruta_detalles = (
            Path(settings.FORECASTING_MODELS_DIR).parent
            / "auditoria"
            / "detalles_pedidos_sinteticos.csv"
        )
        if not ruta_detalles.exists():
            raise CommandError("No se encontraron los archivos de auditoría de demanda_demo_v3.")

        objetivos = self._leer_objetivos(ruta_detalles)
        detalles = list(
            ModeloDetalleVenta.objects.filter(venta__codigo__startswith="DEMO-NV-")
            .select_related(
                "venta",
                "presentacion__producto__familia_predictiva",
            )
            .order_by("id_detalle")
        )
        if not detalles:
            raise CommandError("No existen ventas DEMO-NV para alinear.")

        familias_demo = set(
            ModeloProducto.objects.filter(
                codigo_interno__startswith="DEMO-P",
                familia_predictiva__isnull=False,
            ).values_list("familia_predictiva__codigo", flat=True)
        )
        objetivos = {
            clave: valor for clave, valor in objetivos.items() if clave[1] in familias_demo
        }
        grupos = self._agrupar(detalles)

        faltantes = sorted(set(grupos) - set(objetivos))
        sin_ventas = sorted(set(objetivos) - set(grupos))
        # El dataset cubre más fechas que la base operativa. Solo deben faltar
        # objetivos que estén fuera del rango histórico cargado en PostgreSQL.
        minimo = min(clave[0] for clave in grupos)
        maximo = max(clave[0] for clave in grupos)
        sin_ventas_en_rango = [clave for clave in sin_ventas if minimo <= clave[0] <= maximo]
        requieren_soporte = []
        for clave, items in grupos.items():
            divisor = 0
            for item in items:
                divisor = math.gcd(divisor, item.factor_snapshot)
            if objetivos[clave] % divisor:
                requieren_soporte.append(clave)
        # Se agrega una línea base (factor 1) por familia y semana. Esto permite
        # reproducir exactamente cualquier total del dataset sin redondearlo a
        # cajas, incluso cuando las líneas originales solo contienen mayoristas.
        lineas_a_crear = sorted(
            clave for clave in objetivos if minimo <= clave[0] <= maximo
        )
        if faltantes:
            raise CommandError(
                "El historial DEMO y el dataset no se pueden conciliar. "
                f"Sin objetivo={faltantes[:5]}."
            )
        total_anterior = sum(item.cantidad_base for item in detalles)
        total_nuevo = sum(
            valor
            for clave, valor in objetivos.items()
            if minimo <= clave[0] <= maximo
        )
        self.stdout.write(
            f"Ventas DEMO: {len({item.venta_id for item in detalles})}; "
            f"detalles: {len(detalles)}; piezas anteriores: {total_anterior:,}; "
            f"piezas alineadas: {total_nuevo:,}; "
            f"líneas familia/semana por crear: {len(lineas_a_crear)}."
        )
        if not options["aplicar"]:
            self.stdout.write(self.style.WARNING("Vista previa: no se modificó la base de datos."))
            return

        respaldo = self._crear_respaldo(detalles)
        with transaction.atomic():
            saldos_antes = self._saldos_por_producto()
            creados = self._crear_lineas_faltantes(lineas_a_crear)
            detalles = list(
                ModeloDetalleVenta.objects.filter(venta__codigo__startswith="DEMO-NV-")
                .select_related(
                    "venta", "presentacion__producto__familia_predictiva"
                )
                .order_by("id_detalle")
            )
            cambios = self._calcular_cambios(self._agrupar(detalles), objetivos)
            self._aplicar_detalles(detalles, cambios)
            self._sincronizar_ventas_y_pagos({item.venta_id for item in detalles})
            self._sincronizar_inventario(detalles)
            self._restaurar_saldos(saldos_antes)
            self._validar_objetivos(objetivos, minimo, maximo)
            self._anotar_creados(respaldo, creados)

        self.stdout.write(self.style.SUCCESS("Historial DEMO alineado correctamente."))
        self.stdout.write(f"Respaldo recuperable: {respaldo}")

    @staticmethod
    def _inicio_semana(fecha: date) -> date:
        return fecha.fromordinal(fecha.toordinal() - fecha.weekday())

    def _leer_objetivos(self, ruta_detalles: Path):
        objetivos = defaultdict(int)
        with ruta_detalles.open(encoding="utf-8-sig", newline="") as archivo:
            for fila in csv.DictReader(archivo):
                fecha = date.fromisoformat(fila["fecha"])
                objetivos[(self._inicio_semana(fecha), fila["serie_predictiva"])] += int(
                    fila["cantidad_solicitada"]
                )
        return dict(objetivos)

    def _agrupar(self, detalles):
        grupos = defaultdict(list)
        for detalle in detalles:
            semana = self._inicio_semana(detalle.venta.fecha_confirmacion.date())
            grupos[(semana, detalle.presentacion.producto.familia_predictiva.codigo)].append(
                detalle
            )
        return grupos

    def _calcular_cambios(self, grupos, objetivos):
        cambios = {}
        for clave, items in grupos.items():
            objetivo = objetivos[clave]
            bases_actuales = [item.cantidad_base for item in items]
            total_actual = sum(bases_actuales)
            asignadas = [
                max(1, (objetivo * cantidad // total_actual) // item.factor_snapshot)
                for item, cantidad in zip(items, bases_actuales, strict=True)
            ]
            restante = objetivo - sum(
                cantidad * item.factor_snapshot
                for item, cantidad in zip(items, asignadas, strict=True)
            )
            while restante < 0:
                indice = max(
                    (i for i, cantidad in enumerate(asignadas) if cantidad > 1),
                    key=lambda i: items[i].factor_snapshot,
                    default=None,
                )
                if indice is None:
                    break
                asignadas[indice] -= 1
                restante += items[indice].factor_snapshot
            factores = sorted({item.factor_snapshot for item in items})
            monedas = self._resolver_resto(restante, factores)
            if monedas is None:
                for indice in sorted(
                    range(len(items)), key=lambda i: items[i].factor_snapshot
                ):
                    if asignadas[indice] <= 1:
                        continue
                    asignadas[indice] -= 1
                    restante += items[indice].factor_snapshot
                    monedas = self._resolver_resto(restante, factores)
                    if monedas is not None:
                        break
            if monedas is None:
                raise CommandError(f"No se pudo distribuir el objetivo de {clave[1]}.")
            indices_por_factor = defaultdict(list)
            for indice, item in enumerate(items):
                indices_por_factor[item.factor_snapshot].append(indice)
            cursores = defaultdict(int)
            for factor in monedas:
                candidatos = indices_por_factor[factor]
                indice = candidatos[cursores[factor] % len(candidatos)]
                asignadas[indice] += 1
                cursores[factor] += 1
            total = sum(
                cantidad * item.factor_snapshot
                for item, cantidad in zip(items, asignadas, strict=True)
            )
            if total != objetivo:
                raise CommandError(f"La distribución final de {clave[1]} no es exacta.")
            for item, cantidad in zip(items, asignadas, strict=True):
                cambios[item.pk] = cantidad
        return cambios

    def _crear_lineas_faltantes(self, claves):
        creados = {"detalles": [], "movimientos": []}
        for semana, familia in claves:
            ventas = list(
                ModeloVenta.objects.filter(
                    codigo__startswith="DEMO-NV-",
                    fecha_confirmacion__date__gte=semana,
                    fecha_confirmacion__date__lte=semana.fromordinal(
                        semana.toordinal() + 6
                    ),
                ).order_by("id_venta")
            )
            productos = list(
                ModeloProducto.objects.filter(
                    codigo_interno__startswith="DEMO-P",
                    familia_predictiva__codigo=familia,
                ).prefetch_related("presentaciones")
            )
            elegido = None
            for venta in ventas:
                usadas = set(venta.detalles.values_list("presentacion_id", flat=True))
                for producto in productos:
                    candidatas = [p for p in producto.presentaciones.all() if p.activa]
                    presentacion = min(
                        candidatas,
                        key=lambda p: (p.cantidad_contenida, p.pk),
                    )
                    if presentacion.pk not in usadas:
                        elegido = (venta, presentacion)
                        break
                if elegido:
                    break
            if elegido is None:
                raise CommandError(f"No existe una venta disponible para completar {familia} {semana}.")
            venta, presentacion = elegido
            factor = presentacion.cantidad_contenida
            precio_base = (
                presentacion.presentacion_contenida.precio_lista_bs
                if presentacion.presentacion_contenida_id
                else presentacion.precio_lista_bs
            )
            detalle = ModeloDetalleVenta.objects.create(
                venta=venta,
                presentacion=presentacion,
                codigo_snapshot=presentacion.producto.codigo_interno,
                descripcion_snapshot=presentacion.producto.nombre,
                presentacion_snapshot=presentacion.nombre,
                factor_snapshot=factor,
                precio_base_snapshot=precio_base,
                cantidad_presentacion=1,
                cantidad_base=factor,
                precio_presentacion=presentacion.precio_lista_bs,
                subtotal_bruto=presentacion.precio_lista_bs,
                monto_descuento=Decimal("0.00"),
                subtotal_neto=presentacion.precio_lista_bs,
            )
            movimiento = ModeloMovimientoInventario.objects.create(
                operacion=venta.operacion_inventario,
                producto=presentacion.producto,
                presentacion=presentacion,
                direccion="salida",
                cantidad_presentacion=1,
                factor_base_aplicado=factor,
                cantidad_base=factor,
                referencia_detalle_origen=f"alineacion-demo:{detalle.pk}",
            )
            creados["detalles"].append(detalle.pk)
            creados["movimientos"].append(movimiento.pk)
        return creados

    @staticmethod
    def _anotar_creados(ruta, creados):
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        datos["creados"] = creados
        ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    @staticmethod
    def _resolver_resto(restante, factores):
        if restante < 0:
            return None
        soluciones = [None] * (restante + 1)
        soluciones[0] = []
        for cantidad in range(1, restante + 1):
            for factor in factores:
                if factor <= cantidad and soluciones[cantidad - factor] is not None:
                    soluciones[cantidad] = soluciones[cantidad - factor] + [factor]
                    break
        return soluciones[restante]

    def _crear_respaldo(self, detalles):
        ventas_ids = {item.venta_id for item in detalles}
        operaciones_ids = {
            venta.operacion_inventario_id
            for venta in ModeloVenta.objects.filter(pk__in=ventas_ids)
            if venta.operacion_inventario_id
        }
        movimientos = list(
            ModeloMovimientoInventario.objects.filter(
                operacion_id__in=operaciones_ids
            ) | ModeloMovimientoInventario.objects.filter(
                operacion__origen="demo_predictivo", operacion__tipo="apertura"
            )
        )
        aplicaciones = list(
            ModeloPagoAplicacion.objects.filter(venta_id__in=ventas_ids).select_related("pago")
        )
        pagos_ids = {item.pago_id for item in aplicaciones}
        datos = {
            "creado_en": datetime.now(timezone.utc).isoformat(),
            "detalles": [
                {
                    "id": item.pk,
                    "cantidad_presentacion": item.cantidad_presentacion,
                    "cantidad_base": item.cantidad_base,
                    "subtotal_bruto": str(item.subtotal_bruto),
                    "monto_descuento": str(item.monto_descuento),
                    "subtotal_neto": str(item.subtotal_neto),
                }
                for item in detalles
            ],
            "ventas": list(
                ModeloVenta.objects.filter(pk__in=ventas_ids).values(
                    "id_venta", "subtotal_bruto", "monto_descuento", "total_neto"
                )
            ),
            "pagos": list(
                ModeloPago.objects.filter(pk__in=pagos_ids).values(
                    "id_pago", "monto_total_aplicado", "deuda_anterior", "deuda_nueva"
                )
            ),
            "aplicaciones": list(
                ModeloPagoAplicacion.objects.filter(pago_id__in=pagos_ids).values(
                    "id_aplicacion", "monto_aplicado"
                )
            ),
            "medios": list(
                ModeloPagoMedio.objects.filter(pago_id__in=pagos_ids).values(
                    "id_pago_medio", "monto_aplicado", "monto_recibido", "cambio"
                )
            ),
            "movimientos": [
                {
                    "id": item.pk,
                    "cantidad_presentacion": item.cantidad_presentacion,
                    "cantidad_base": item.cantidad_base,
                }
                for item in movimientos
            ],
        }
        directorio = Path(settings.BASE_DIR).parent / "outputs" / "backups"
        directorio.mkdir(parents=True, exist_ok=True)
        ruta = directorio / f"historial_predictivo_demo_{datetime.now():%Y%m%d_%H%M%S}.json"
        ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        return ruta

    @staticmethod
    def _aplicar_detalles(detalles, cambios):
        for item in detalles:
            cantidad = cambios[item.pk]
            subtotal = (item.precio_presentacion * cantidad).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            item.cantidad_presentacion = cantidad
            item.cantidad_base = cantidad * item.factor_snapshot
            item.subtotal_bruto = subtotal
            item.monto_descuento = Decimal("0.00")
            item.subtotal_neto = subtotal
        ModeloDetalleVenta.objects.bulk_update(
            detalles,
            [
                "cantidad_presentacion",
                "cantidad_base",
                "subtotal_bruto",
                "monto_descuento",
                "subtotal_neto",
            ],
        )

    @staticmethod
    def _sincronizar_ventas_y_pagos(ventas_ids):
        for venta in ModeloVenta.objects.filter(pk__in=ventas_ids):
            total = venta.detalles.aggregate(total=Sum("subtotal_neto"))["total"] or Decimal("0")
            venta.subtotal_bruto = total
            venta.monto_descuento = Decimal("0.00")
            venta.total_neto = total
            venta.save(update_fields=["subtotal_bruto", "monto_descuento", "total_neto"])
            aplicaciones = list(venta.aplicaciones_pago.select_related("pago").all())
            for aplicacion in aplicaciones:
                pago = aplicacion.pago
                monto = total if venta.condicion_pago == "contado" else (
                    total * Decimal("0.40")
                ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                aplicacion.monto_aplicado = monto
                aplicacion.save(update_fields=["monto_aplicado"])
                pago.monto_total_aplicado = monto
                if venta.condicion_pago == "credito":
                    pago.deuda_anterior = total
                    pago.deuda_nueva = total - monto
                else:
                    pago.deuda_anterior = Decimal("0.00")
                    pago.deuda_nueva = Decimal("0.00")
                pago.save(update_fields=["monto_total_aplicado", "deuda_anterior", "deuda_nueva"])
                for medio in pago.medios.all():
                    medio.monto_aplicado = monto
                    medio.monto_recibido = monto
                    medio.cambio = Decimal("0.00")
                    medio.save(update_fields=["monto_aplicado", "monto_recibido", "cambio"])

    @staticmethod
    def _sincronizar_inventario(detalles):
        for item in detalles:
            operacion_id = item.venta.operacion_inventario_id
            movimiento = ModeloMovimientoInventario.objects.filter(
                operacion_id=operacion_id,
                producto_id=item.presentacion.producto_id,
                presentacion_id=item.presentacion_id,
            ).get()
            movimiento.cantidad_presentacion = item.cantidad_presentacion
            movimiento.factor_base_aplicado = item.factor_snapshot
            movimiento.cantidad_base = item.cantidad_base
            movimiento.save(
                update_fields=[
                    "cantidad_presentacion", "factor_base_aplicado", "cantidad_base"
                ]
            )

    @staticmethod
    def _saldos_por_producto():
        filas = (
            ModeloMovimientoInventario.objects.values("producto_id")
            .annotate(
                total=Sum(
                    Case(
                        When(direccion="entrada", then=F("cantidad_base")),
                        default=-F("cantidad_base"),
                        output_field=BigIntegerField(),
                    )
                )
            )
        )
        return {fila["producto_id"]: int(fila["total"] or 0) for fila in filas}

    def _restaurar_saldos(self, saldos_antes):
        saldos_despues = self._saldos_por_producto()
        for producto_id, saldo_anterior in saldos_antes.items():
            diferencia = saldo_anterior - saldos_despues.get(producto_id, 0)
            if diferencia == 0:
                continue
            apertura = ModeloMovimientoInventario.objects.get(
                producto_id=producto_id,
                operacion__origen="demo_predictivo",
                operacion__tipo="apertura",
            )
            nueva = apertura.cantidad_base + diferencia
            if nueva <= 0:
                raise CommandError("La compensación dejaría una apertura no positiva.")
            apertura.cantidad_presentacion = nueva
            apertura.cantidad_base = nueva
            apertura.save(update_fields=["cantidad_presentacion", "cantidad_base"])

    def _validar_objetivos(self, objetivos, minimo, maximo):
        filas = (
            ModeloDetalleVenta.objects.filter(venta__codigo__startswith="DEMO-NV-")
            .select_related("venta", "presentacion__producto__familia_predictiva")
        )
        obtenidos = defaultdict(int)
        for item in filas:
            clave = (
                self._inicio_semana(item.venta.fecha_confirmacion.date()),
                item.presentacion.producto.familia_predictiva.codigo,
            )
            obtenidos[clave] += item.cantidad_base
        errores = [
            (clave, obtenidos.get(clave), valor)
            for clave, valor in objetivos.items()
            if minimo <= clave[0] <= maximo and obtenidos.get(clave) != valor
        ]
        if errores:
            raise CommandError(f"La validación posterior encontró diferencias: {errores[:5]}.")

    def _restaurar(self, ruta: Path):
        if not ruta.exists():
            raise CommandError(f"No existe el respaldo: {ruta}")
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        campos = {
            "detalles": (ModeloDetalleVenta, "id_detalle"),
            "ventas": (ModeloVenta, "id_venta"),
            "pagos": (ModeloPago, "id_pago"),
            "aplicaciones": (ModeloPagoAplicacion, "id_aplicacion"),
            "medios": (ModeloPagoMedio, "id_pago_medio"),
            "movimientos": (ModeloMovimientoInventario, "id_movimiento"),
        }
        with transaction.atomic():
            creados = datos.get("creados", {})
            ModeloMovimientoInventario.objects.filter(
                pk__in=creados.get("movimientos", [])
            ).delete()
            ModeloDetalleVenta.objects.filter(
                pk__in=creados.get("detalles", [])
            ).delete()
            for seccion, (modelo, pk) in campos.items():
                for fila in datos[seccion]:
                    identificador = fila.pop("id", fila.pop(pk, None))
                    modelo.objects.filter(**{pk: identificador}).update(**fila)
        self.stdout.write(self.style.SUCCESS(f"Respaldo restaurado: {ruta}"))
