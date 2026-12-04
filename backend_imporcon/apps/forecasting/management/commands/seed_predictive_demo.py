"""Carga un escenario operativo reproducible para probar la planificación predictiva."""

from __future__ import annotations

import csv
import hashlib
import random
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.db.models import Sum
from django.utils import timezone

from apps.catalog.infrastructure.models import (
    ModeloCategoria,
    ModeloPresentacion,
    ModeloProducto,
)
from apps.clients.infrastructure.models import (
    ModeloClasificacionCliente,
    ModeloCliente,
)
from apps.forecasting.infrastructure.models import ModeloFamiliaPredictiva
from apps.forecasting.infrastructure.prophet_repository import RepositorioModelosProphet
from apps.inventory.infrastructure.models import (
    ModeloConfiguracionInventario,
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
from apps.security.infrastructure.models import ModeloUsuario


CLIENTES = (
    ("Luis Mendoza", "Distribuidora El Oriente", "9000001", "70010001"),
    ("Carlos Salvatierra", "Comercial San Martín", "9000002", "70010002"),
    ("Paola Rojas", "Eventos Primavera", "9000003", "70010003"),
    ("Mario Fernández", "Importadora La Feria", "9000004", "70010004"),
    ("Carmen Suárez", "Cotillón Santa Cruz", "9000005", "70010005"),
    ("Jorge Vargas", "Novedades Central", "9000006", "70010006"),
    ("Andrea Flores", "Decoraciones Andrea", "9000007", "70010007"),
    ("Natalia Rojas", "Comercializadora Norte", "9000008", "70010008"),
    ("Lucía Gutiérrez", "Eventos La Estrella", "9000009", "70010009"),
    ("Daniela Chávez", "Distribuciones Cordillera", "9000010", "70010010"),
)

INICIO_HISTORICO = date(2025, 1, 6)
FIN_HISTORICO = date(2026, 11, 13)


class Command(BaseCommand):
    help = (
        "Crea productos, inventario, clientes y ventas coherentes para probar "
        "los modelos predictivos ya exportados."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Limpia primero los módulos operativos; conserva usuarios, roles y familias.",
        )
        parser.add_argument(
            "--admin",
            default="admin",
            help="Usuario administrador responsable de los registros (predeterminado: admin).",
        )
        parser.add_argument(
            "--semilla",
            type=int,
            default=20261114,
            help="Semilla aleatoria para obtener siempre el mismo escenario.",
        )
        parser.add_argument(
            "--ventas-por-semana",
            type=int,
            default=4,
            help="Ventas mayoristas por semana entre 2025 y 2026 (predeterminado: 4).",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Valida archivos y parámetros sin escribir en la base de datos.",
        )

    def handle(self, *args, **options):
        ventas_por_semana = options["ventas_por_semana"]
        if not 1 <= ventas_por_semana <= 10:
            raise CommandError("--ventas-por-semana debe estar entre 1 y 10.")

        admin = self._obtener_admin(options["admin"])
        catalogo, promedios = self._leer_fuentes()
        familias_modeladas = self._familias_modeladas()
        catalogo = [fila for fila in catalogo if fila["serie"] in familias_modeladas]
        self._validar_catalogo(catalogo, familias_modeladas)

        if options["dry_run"]:
            semanas = self._semanas_historicas()
            self.stdout.write(
                self.style.SUCCESS(
                    "Vista previa válida: "
                    f"{len(familias_modeladas)} familias, {len(catalogo)} productos, "
                    f"{len(CLIENTES)} clientes y "
                    f"{len(semanas) * ventas_por_semana} ventas. No se escribió nada."
                )
            )
            return

        if not options["reset"] and self._hay_datos_operativos():
            raise CommandError(
                "Ya existen datos operativos. Use --reset después de verificar el respaldo."
            )

        aleatorio = random.Random(options["semilla"])
        with transaction.atomic():
            if options["reset"]:
                self._limpiar_operacion()
            resultado = self._cargar(
                admin,
                catalogo,
                promedios,
                familias_modeladas,
                aleatorio,
                ventas_por_semana,
            )

        self.stdout.write(self.style.SUCCESS("Escenario predictivo cargado correctamente."))
        for nombre, cantidad in resultado.items():
            self.stdout.write(f"  {nombre}: {cantidad}")
        self.stdout.write(
            self.style.WARNING(
                "Los datos son demostrativos y no representan precisión comprobada de IMPORCON."
            )
        )

    @staticmethod
    def _obtener_admin(username):
        admin = (
            ModeloUsuario.objects.select_related("id_rol")
            .filter(
                username=username,
                estado_usuario="ACTIVO",
                id_rol__nombre_rol="ADMINISTRADOR",
            )
            .first()
        )
        if admin is None:
            raise CommandError(
                f"No existe un administrador activo con username '{username}'."
            )
        return admin

    @staticmethod
    def _ruta_outputs() -> Path:
        # El paquete vive dentro de la carpeta de la version del dataset. Asi el
        # escenario demostrativo siempre usa el catalogo y la demanda que
        # corresponden a los modelos activos.
        return Path(settings.FORECASTING_MODELS_DIR).parent

    def _leer_fuentes(self):
        raiz = self._ruta_outputs()
        ruta_catalogo = raiz / "auditoria" / "catalogo_demo.csv"
        ruta_demanda = raiz / "colab" / "demanda_semanal.csv"
        if not ruta_catalogo.exists() or not ruta_demanda.exists():
            raise CommandError(
                "No se encontraron catalogo_demo.csv y demanda_semanal.csv "
                f"junto al paquete activo: {raiz}."
            )

        with ruta_catalogo.open(encoding="utf-8-sig", newline="") as archivo:
            catalogo = list(csv.DictReader(archivo))

        acumulados = defaultdict(lambda: [0, 0])
        with ruta_demanda.open(encoding="utf-8-sig", newline="") as archivo:
            for fila in csv.DictReader(archivo):
                if fila["ds"] < "2025-01-01":
                    continue
                acumulados[fila["serie_predictiva"]][0] += int(fila["y"])
                acumulados[fila["serie_predictiva"]][1] += 1
        promedios = {
            codigo: max(1, total // cantidad)
            for codigo, (total, cantidad) in acumulados.items()
            if cantidad
        }
        return catalogo, promedios

    @staticmethod
    def _familias_modeladas():
        repositorio = RepositorioModelosProphet(settings.FORECASTING_MODELS_DIR)
        return {item.familia for item in repositorio.listar_configuraciones()}

    @staticmethod
    def _validar_catalogo(catalogo, familias_modeladas):
        conteos = defaultdict(int)
        for fila in catalogo:
            conteos[fila["serie"]] += 1
        faltantes = familias_modeladas - set(conteos)
        incorrectas = {codigo: total for codigo, total in conteos.items() if total != 3}
        cantidad_esperada = len(familias_modeladas) * 3
        if faltantes or incorrectas or len(catalogo) != cantidad_esperada:
            raise CommandError(
                "El catálogo demostrativo no contiene exactamente tres productos para cada uno "
                f"de los {len(familias_modeladas)} modelos activos. "
                f"Faltantes={sorted(faltantes)}, conteos={incorrectas}."
            )

    @staticmethod
    def _hay_datos_operativos():
        return any(
            modelo.objects.exists()
            for modelo in (ModeloCliente, ModeloProducto, ModeloVenta)
        )

    @staticmethod
    def _modelos_operativos():
        modelos = []
        for etiqueta in ("sales", "inventory", "catalog", "supply"):
            modelos.extend(apps.get_app_config(etiqueta).get_models())
        modelos.append(ModeloCliente)
        for modelo in apps.get_app_config("forecasting").get_models():
            if modelo is not ModeloFamiliaPredictiva:
                modelos.append(modelo)
        return tuple(dict.fromkeys(modelos))

    def _limpiar_operacion(self):
        if connection.vendor != "postgresql":
            raise CommandError("La limpieza controlada está implementada únicamente para PostgreSQL.")
        tablas = [connection.ops.quote_name(modelo._meta.db_table) for modelo in self._modelos_operativos()]
        sentencia = "TRUNCATE TABLE " + ", ".join(tablas) + " RESTART IDENTITY CASCADE"
        with connection.cursor() as cursor:
            cursor.execute(sentencia)
        self.stdout.write(self.style.WARNING("Módulos operativos limpiados; seguridad fue conservada."))

    def _cargar(
        self,
        admin,
        catalogo,
        promedios,
        familias_modeladas,
        aleatorio,
        ventas_por_semana,
    ):
        familias = {
            item.codigo: item
            for item in ModeloFamiliaPredictiva.objects.filter(codigo__in=familias_modeladas)
        }
        if len(familias) != len(familias_modeladas):
            raise CommandError(
                "La base no contiene todas las familias predictivas con modelo activo."
            )

        productos, bases, mayoristas = self._crear_catalogo(catalogo, familias)
        clientes = self._crear_clientes(admin)
        ventas = self._crear_ventas(
            admin,
            clientes,
            productos,
            mayoristas,
            aleatorio,
            ventas_por_semana,
        )
        movimientos = self._crear_inventario(
            admin,
            productos,
            bases,
            promedios,
        )

        return {
            "familias con modelo": len(familias_modeladas),
            "productos": len(productos),
            "clientes": len(clientes),
            "ventas confirmadas": ventas,
            "detalles de venta": ModeloDetalleVenta.objects.count(),
            "inventarios abiertos": ModeloConfiguracionInventario.objects.filter(
                operacion_apertura__isnull=False
            ).count(),
            "movimientos de inventario": movimientos,
        }

    @staticmethod
    def _crear_catalogo(catalogo, familias):
        categorias_principales = {}
        subcategorias = {}
        productos = []
        bases = {}
        mayoristas = {}

        for indice, fila in enumerate(sorted(catalogo, key=lambda item: item["codigo"]), start=1):
            categoria = categorias_principales.get(fila["categoria"])
            if categoria is None:
                categoria = ModeloCategoria.objects.create(
                    nombre=fila["categoria"], categoria_padre=None, activa=True
                )
                categorias_principales[fila["categoria"]] = categoria

            clave_subcategoria = (fila["categoria"], fila["subcategoria"])
            subcategoria = subcategorias.get(clave_subcategoria)
            if subcategoria is None:
                subcategoria = ModeloCategoria.objects.create(
                    nombre=fila["subcategoria"], categoria_padre=categoria, activa=True
                )
                subcategorias[clave_subcategoria] = subcategoria

            producto = ModeloProducto.objects.create(
                codigo_interno=f"DEMO-P{indice:03d}",
                nombre=fila["nombre"],
                categoria=subcategoria,
                familia_predictiva=familias[fila["serie"]],
                descripcion="Producto mayorista demostrativo para pruebas predictivas.",
                activo=True,
            )
            precio_base = (Decimal("0.75") + Decimal(indice % 12) * Decimal("0.35")).quantize(
                Decimal("0.01")
            )
            base = ModeloPresentacion.objects.create(
                producto=producto,
                nombre="Pieza",
                presentacion_contenida=None,
                cantidad_contenida=1,
                precio_lista_bs=precio_base,
                activa=True,
            )
            factor = int(fila["piezas_por_presentacion"])
            precio_caja = (precio_base * factor * Decimal("0.85")).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            mayorista = ModeloPresentacion.objects.create(
                producto=producto,
                nombre=f"Caja mayorista de {factor}",
                presentacion_contenida=base,
                cantidad_contenida=factor,
                precio_lista_bs=precio_caja,
                activa=True,
            )
            productos.append(producto)
            bases[producto.pk] = base
            mayoristas[producto.pk] = mayorista
        return productos, bases, mayoristas

    @staticmethod
    def _crear_clientes(admin):
        clasificacion, _ = ModeloClasificacionCliente.objects.update_or_create(
            codigo="fijo",
            defaults={
                "nombre": "Cliente fijo",
                "porcentaje_descuento": Decimal("0.00"),
                "activo": True,
                "actualizado_por": admin,
            },
        )
        clientes = []
        for nombre, negocio, ci, telefono in CLIENTES:
            clientes.append(
                ModeloCliente.objects.create(
                    nombre_completo=nombre,
                    nombre_negocio=negocio,
                    ci=ci,
                    ci_normalizada=ci,
                    telefono=telefono,
                    correo="",
                    clasificacion=clasificacion,
                    estado_credito="habilitado",
                    limite_creditos_activos=3,
                    limite_credito_bs=Decimal("10000.00"),
                    observaciones="Cliente mayorista demostrativo.",
                    activo=True,
                    creado_por=admin,
                    actualizado_por=admin,
                )
            )
        return clientes

    @staticmethod
    def _semanas_historicas():
        semanas = []
        actual = INICIO_HISTORICO
        while actual <= FIN_HISTORICO:
            semanas.append(actual)
            actual += timedelta(weeks=1)
        return semanas

    def _crear_ventas(
        self,
        admin,
        clientes,
        productos,
        mayoristas,
        aleatorio,
        ventas_por_semana,
    ):
        consecutivo = 0
        total_productos = len(productos)
        for indice_semana, lunes in enumerate(self._semanas_historicas()):
            for indice_venta in range(ventas_por_semana):
                fecha = lunes + timedelta(days=indice_venta % 5)
                if fecha > FIN_HISTORICO:
                    continue
                consecutivo += 1
                fecha_hora = timezone.make_aware(
                    datetime.combine(fecha, time(9 + indice_venta, 15))
                )
                cliente = clientes[(indice_semana + indice_venta) % len(clientes)]
                condicion = "credito" if consecutivo % 7 == 0 else "contado"
                venta = ModeloVenta.objects.create(
                    codigo=f"DEMO-NV-{consecutivo:06d}",
                    cliente=cliente,
                    estado="confirmada",
                    condicion_pago=condicion,
                    descuento_habitual_snapshot=Decimal("0.00"),
                    descuento_aplicado=Decimal("0.00"),
                    motivo_descuento="",
                    subtotal_bruto=Decimal("0.00"),
                    monto_descuento=Decimal("0.00"),
                    total_neto=Decimal("0.00"),
                    identidad_verificada=True,
                    verificada_por=admin,
                    fecha_verificacion=fecha_hora,
                    confirmada_por=admin,
                    fecha_confirmacion=fecha_hora,
                    clave_idempotencia=f"demo-venta-{consecutivo:06d}",
                    huella_solicitud=self._huella(f"venta-{consecutivo}"),
                )

                inicio = (indice_semana * 20 + indice_venta * 5) % total_productos
                seleccion = [productos[(inicio + offset) % total_productos] for offset in range(5)]
                total = Decimal("0.00")
                for producto in seleccion:
                    presentacion = mayoristas[producto.pk]
                    multiplicador = self._multiplicador_temporada(
                        producto.familia_predictiva.codigo,
                        fecha,
                    )
                    cantidad_presentacion = max(
                        1,
                        int(round(aleatorio.randint(1, 4) * multiplicador)),
                    )
                    factor = presentacion.cantidad_contenida
                    precio_presentacion = presentacion.precio_lista_bs
                    subtotal = (precio_presentacion * cantidad_presentacion).quantize(Decimal("0.01"))
                    ModeloDetalleVenta.objects.create(
                        venta=venta,
                        presentacion=presentacion,
                        codigo_snapshot=producto.codigo_interno,
                        descripcion_snapshot=producto.nombre,
                        presentacion_snapshot=presentacion.nombre,
                        factor_snapshot=factor,
                        precio_base_snapshot=presentacion.presentacion_contenida.precio_lista_bs,
                        cantidad_presentacion=cantidad_presentacion,
                        cantidad_base=cantidad_presentacion * factor,
                        precio_presentacion=precio_presentacion,
                        subtotal_bruto=subtotal,
                        monto_descuento=Decimal("0.00"),
                        subtotal_neto=subtotal,
                    )
                    total += subtotal
                ModeloVenta.objects.filter(pk=venta.pk).update(
                    subtotal_bruto=total,
                    total_neto=total,
                )
                venta.subtotal_bruto = total
                venta.total_neto = total
                self._crear_pago(admin, venta, consecutivo, fecha_hora)
        return consecutivo

    @staticmethod
    def _multiplicador_temporada(familia, fecha):
        multiplicador = Decimal("1.0")
        if fecha.month in (12, 1) and familia in {
            "BANDERINES_DECORACION", "COTILLON_ACCESORIOS", "EMPAQUE_REGALO",
            "GLOBOS_LATEX", "GLOBOS_METALIZADOS", "ILUMINACION_EFECTOS", "MESA_DESECHABLE",
        }:
            multiplicador = Decimal("2.0")
        if fecha.month == 2 and familia in {
            "COTILLON_ACCESORIOS", "DISFRACES_CARACTERIZACION", "FLORES_Y_ARREGLOS",
            "GLOBOS_LATEX", "GLOBOS_METALIZADOS", "JUEGOS_AGUA",
        }:
            multiplicador = max(multiplicador, Decimal("2.4"))
        if fecha.month == 5 and familia in {"EMPAQUE_REGALO", "FLORES_Y_ARREGLOS", "GLOBOS_METALIZADOS"}:
            multiplicador = max(multiplicador, Decimal("2.1"))
        if fecha.month == 10 and familia in {"COTILLON_ACCESORIOS", "DISFRACES_CARACTERIZACION", "ILUMINACION_EFECTOS"}:
            multiplicador = max(multiplicador, Decimal("2.2"))
        return multiplicador

    def _crear_pago(self, admin, venta, consecutivo, fecha_hora):
        if venta.condicion_pago == "credito" and consecutivo % 14 != 0:
            return
        monto = venta.total_neto
        tipo = "pago_venta"
        deuda_anterior = Decimal("0.00")
        deuda_nueva = Decimal("0.00")
        if venta.condicion_pago == "credito":
            monto = (venta.total_neto * Decimal("0.40")).quantize(Decimal("0.01"))
            tipo = "abono"
            deuda_anterior = venta.total_neto
            deuda_nueva = venta.total_neto - monto
        pago = ModeloPago.objects.create(
            codigo=f"DEMO-PG-{consecutivo:06d}",
            cliente=venta.cliente,
            tipo=tipo,
            estado="confirmado",
            monto_total_aplicado=monto,
            deuda_anterior=deuda_anterior,
            deuda_nueva=deuda_nueva,
            fecha_pago=fecha_hora + timedelta(hours=1),
            registrado_por=admin,
            observacion="Pago demostrativo generado con la venta.",
            clave_idempotencia=f"demo-pago-{consecutivo:06d}",
            huella_solicitud=self._huella(f"pago-{consecutivo}"),
        )
        ModeloPagoMedio.objects.create(
            pago=pago,
            medio="transferencia",
            monto_aplicado=monto,
            monto_recibido=monto,
            cambio=Decimal("0.00"),
            referencia=f"TR-DEMO-{consecutivo:06d}",
        )
        ModeloPagoAplicacion.objects.create(pago=pago, venta=venta, monto_aplicado=monto)

    def _crear_inventario(self, admin, productos, bases, promedios):
        vendidos = {
            fila["presentacion__producto_id"]: int(fila["total"] or 0)
            for fila in ModeloDetalleVenta.objects.values("presentacion__producto_id").annotate(
                total=Sum("cantidad_base")
            )
        }
        productos_por_familia = defaultdict(list)
        for producto in productos:
            productos_por_familia[producto.familia_predictiva.codigo].append(producto)

        actuales = {}
        pesos = (Decimal("0.50"), Decimal("0.30"), Decimal("0.20"))
        for codigo, items in productos_por_familia.items():
            stock_familia = max(300, int(promedios[codigo] * Decimal("1.5")))
            minimo_familia = max(60, int(promedios[codigo] * Decimal("0.20")))
            for indice, producto in enumerate(sorted(items, key=lambda item: item.pk)):
                actual = max(10, int(stock_familia * pesos[indice]))
                minimo = max(5, int(minimo_familia * pesos[indice]))
                actuales[producto.pk] = actual
                operacion = ModeloOperacionInventario.objects.create(
                    tipo="apertura",
                    origen="demo_predictivo",
                    referencia_origen=f"APERTURA-{producto.codigo_interno}",
                    clave_idempotencia=f"demo-apertura-{producto.pk}",
                    huella_solicitud=self._huella(f"apertura-{producto.pk}"),
                    responsable=admin,
                    motivo="Apertura para escenario predictivo demostrativo.",
                )
                cantidad_apertura = vendidos.get(producto.pk, 0) + actual
                ModeloMovimientoInventario.objects.create(
                    operacion=operacion,
                    producto=producto,
                    presentacion=bases[producto.pk],
                    direccion="entrada",
                    cantidad_presentacion=cantidad_apertura,
                    factor_base_aplicado=1,
                    cantidad_base=cantidad_apertura,
                    referencia_detalle_origen=f"APERTURA-{producto.codigo_interno}",
                )
                ModeloConfiguracionInventario.objects.create(
                    producto=producto,
                    stock_minimo_base=minimo,
                    operacion_apertura=operacion,
                )

        for venta in ModeloVenta.objects.prefetch_related("detalles__presentacion__producto"):
            operacion = ModeloOperacionInventario.objects.create(
                tipo="salida_venta",
                origen="venta",
                referencia_origen=venta.codigo,
                clave_idempotencia=f"demo-salida-{venta.pk}",
                huella_solicitud=self._huella(f"salida-{venta.pk}"),
                responsable=admin,
                motivo="Salida histórica de venta demostrativa.",
            )
            ModeloOperacionInventario.objects.filter(pk=operacion.pk).update(
                fecha_confirmacion=venta.fecha_confirmacion
            )
            for detalle in venta.detalles.all():
                ModeloMovimientoInventario.objects.create(
                    operacion=operacion,
                    producto=detalle.presentacion.producto,
                    presentacion=detalle.presentacion,
                    direccion="salida",
                    cantidad_presentacion=detalle.cantidad_presentacion,
                    factor_base_aplicado=detalle.factor_snapshot,
                    cantidad_base=detalle.cantidad_base,
                    referencia_detalle_origen=f"{venta.codigo}:{detalle.pk}",
                )
            ModeloVenta.objects.filter(pk=venta.pk).update(operacion_inventario=operacion)
        return ModeloMovimientoInventario.objects.count()

    @staticmethod
    def _huella(texto):
        return hashlib.sha256(texto.encode("utf-8")).hexdigest()
