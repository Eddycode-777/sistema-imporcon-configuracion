from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db.models import BigIntegerField, Case, F, Q, Sum, When

from apps.catalog.infrastructure.models import (
    ModeloProducto,
    ModeloVinculoCatalogoDetalle,
)
from apps.forecasting.application.interfaces import IRepositorioDatosPlanificacionCompra
from apps.forecasting.domain.commercial_calendar import (
    inicio_semana,
    periodos_comerciales,
)
from apps.forecasting.domain.entities import (
    EstadoProductoPlanificacion,
    IngresoTransitoProducto,
    PresentacionCompraProducto,
)
from apps.forecasting.infrastructure.prophet_repository import RepositorioModelosProphet
from apps.inventory.infrastructure.models import ModeloMovimientoInventario
from apps.sales.domain.constants import ESTADOS_CON_RESERVA
from apps.sales.infrastructure.models import ModeloDetallePedidoVenta, ModeloDetalleVenta
from apps.supply.infrastructure.models import ModeloLineaPedido


UNIDADES_BASE_RECONOCIDAS = {
    "PCS",
    "PZA",
    "PZAS",
    "PIEZA",
    "PIEZAS",
    "UNIDAD",
    "UNIDADES",
}


class RepositorioDatosPlanificacionCompra(IRepositorioDatosPlanificacionCompra):
    """Vista de lectura sobre Catálogo, Inventario, Ventas y Abastecimiento."""

    def consultar(self, familias, fecha_inicio_cobertura, semanas_cobertura):
        productos = list(
            ModeloProducto.objects.filter(
                activo=True,
                familia_predictiva__codigo__in=familias,
            )
            .select_related("familia_predictiva", "configuracion_inventario")
            .prefetch_related("presentaciones")
            .order_by("familia_predictiva__codigo", "nombre")
        )
        ids = [producto.pk for producto in productos]
        if not ids:
            return ()

        saldos = self._saldos(ids)
        reservas = self._reservas(ids)
        configuraciones = {
            item.familia: set(item.regresores)
            for item in RepositorioModelosProphet(
                settings.FORECASTING_MODELS_DIR
            ).listar_configuraciones()
        }
        regresores_por_producto = {
            producto.pk: configuraciones.get(
                producto.familia_predictiva.codigo, set()
            )
            for producto in productos
        }
        ventas = self._ventas_comparables(
            ids,
            fecha_inicio_cobertura,
            semanas_cobertura,
            regresores_por_producto,
        )
        ingresos, advertencias = self._ingresos_transito(ids)

        resultado = []
        for producto in productos:
            configuracion = getattr(producto, "configuracion_inventario", None)
            apertura = bool(configuracion and configuracion.operacion_apertura_id)
            presentacion = self._presentacion_compra(producto)
            if presentacion is None:
                continue
            resultado.append(
                EstadoProductoPlanificacion(
                    producto_id=producto.pk,
                    codigo_interno=producto.codigo_interno,
                    nombre=producto.nombre,
                    familia=producto.familia_predictiva.codigo,
                    stock_fisico=saldos.get(producto.pk, 0) if apertura else None,
                    cantidad_reservada=reservas.get(producto.pk, 0),
                    stock_minimo=(
                        configuracion.stock_minimo_base if configuracion else None
                    ),
                    ventas_comparables=ventas.get(producto.pk, 0),
                    ingresos_transito=tuple(
                        sorted(
                            ingresos.get(producto.pk, ()),
                            key=lambda ingreso: ingreso.fecha_estimada_llegada,
                        )
                    ),
                    presentacion_compra=presentacion,
                    advertencias_datos=tuple(advertencias.get(producto.pk, ())),
                )
            )
        return tuple(resultado)

    @staticmethod
    def _saldos(producto_ids):
        filas = (
            ModeloMovimientoInventario.objects.filter(producto_id__in=producto_ids)
            .values("producto_id")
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

    @staticmethod
    def _reservas(producto_ids):
        filas = (
            ModeloDetallePedidoVenta.objects.filter(
                producto_pedido__producto_id__in=producto_ids,
                producto_pedido__pedido__estado__in=ESTADOS_CON_RESERVA,
            )
            .values("producto_pedido__producto_id")
            .annotate(total=Sum("cantidad_base_reservada"))
        )
        return {
            fila["producto_pedido__producto_id"]: int(fila["total"] or 0)
            for fila in filas
        }

    @staticmethod
    def _ventas_comparables(
        producto_ids,
        inicio_cobertura,
        semanas_cobertura,
        regresores_por_producto=None,
    ):
        regresores_por_producto = regresores_por_producto or {
            producto_id: {"carnaval"} for producto_id in producto_ids
        }
        periodos_por_producto = {
            producto_id: tuple(
                RepositorioDatosPlanificacionCompra._periodo_comparable(
                    inicio_cobertura,
                    semanas_cobertura,
                    anios_atras,
                    regresores_por_producto.get(producto_id, set()),
                )
                for anios_atras in (1, 2)
            )
            for producto_id in producto_ids
        }
        semanas_consultadas = {
            semana
            for periodos in periodos_por_producto.values()
            for periodo in periodos
            for semana in periodo
        }
        filtro_periodos = Q()
        for semana in sorted(semanas_consultadas):
            filtro_periodos |= Q(
                venta__fecha_confirmacion__date__gte=semana,
                venta__fecha_confirmacion__date__lte=semana + timedelta(days=6),
            )
        filas = list(
            ModeloDetalleVenta.objects.filter(
                filtro_periodos,
                venta__estado="confirmada",
                presentacion__producto_id__in=producto_ids,
            )
            .values(
                "presentacion__producto_id",
                "venta__fecha_confirmacion__date",
                "cantidad_base",
            )
        )
        ventas_por_semana = defaultdict(int)
        for fila in filas:
            fecha = fila["venta__fecha_confirmacion__date"]
            semana = fecha - timedelta(days=fecha.weekday())
            ventas_por_semana[
                (fila["presentacion__producto_id"], semana)
            ] += int(fila["cantidad_base"])

        productos_con_historial = {
            producto_id for producto_id, _ in ventas_por_semana
        }
        totales = {
            producto_id: [
                sum(
                    ventas_por_semana.get((producto_id, semana), 0)
                    for semana in periodo
                )
                for periodo in periodos_por_producto[producto_id]
            ]
            for producto_id in productos_con_historial
        }

        # "Historial comparable" representa un periodo tipico, no la suma de
        # dos anios. El redondeo entero evita mostrar medias piezas.
        return {
            producto_id: (valores[0] + valores[1] + 1) // 2
            for producto_id, valores in totales.items()
        }

    @staticmethod
    def _periodo_comparable(
        inicio_cobertura,
        semanas_cobertura,
        anios_atras,
        regresores,
    ):
        semanas_objetivo = tuple(
            inicio_cobertura + timedelta(weeks=indice)
            for indice in range(semanas_cobertura)
        )
        # Carnaval es movil. Si afecta al modelo y cae dentro de la cobertura,
        # se desplaza la ventana completa conservando su posicion relativa.
        if "carnaval" in regresores:
            for anio_evento in {
                inicio_cobertura.year,
                (semanas_objetivo[-1] + timedelta(days=6)).year,
            }:
                inicio_evento = inicio_semana(
                    periodos_comerciales(anio_evento)["carnaval"][0]
                )
                if inicio_evento in semanas_objetivo:
                    posicion = semanas_objetivo.index(inicio_evento)
                    inicio_anterior = inicio_semana(
                        periodos_comerciales(anio_evento - anios_atras)[
                            "carnaval"
                        ][0]
                    ) - timedelta(weeks=posicion)
                    return tuple(
                        inicio_anterior + timedelta(weeks=indice)
                        for indice in range(semanas_cobertura)
                    )
        inicio_anterior = inicio_cobertura - timedelta(weeks=52 * anios_atras)
        return tuple(
            inicio_anterior + timedelta(weeks=indice)
            for indice in range(semanas_cobertura)
        )

    @staticmethod
    def _semana_comparable(semana, anios_atras):
        """Conserva la posicion dentro de eventos moviles como Carnaval."""
        eventos = []
        for anio_evento in {semana.year, (semana + timedelta(days=6)).year}:
            for codigo, (inicio, fin) in periodos_comerciales(anio_evento).items():
                inicio_evento = inicio_semana(inicio)
                fin_evento = inicio_semana(fin)
                if inicio_evento <= semana <= fin_evento:
                    eventos.append((codigo, anio_evento, inicio_evento))
        if eventos:
            codigo, anio_evento, inicio_evento = sorted(eventos)[0]
            posicion = (semana - inicio_evento).days // 7
            inicio_anterior = inicio_semana(
                periodos_comerciales(anio_evento - anios_atras)[codigo][0]
            )
            return inicio_anterior + timedelta(weeks=posicion)
        return semana - timedelta(weeks=52 * anios_atras)

    def _ingresos_transito(self, producto_ids):
        ingresos = defaultdict(list)
        advertencias = defaultdict(list)
        filtro_no_recibido = Q(
            catalogacion__linea_pedido__id_pedido__contenedor__recepcion__isnull=True
        ) | ~Q(
            catalogacion__linea_pedido__id_pedido__contenedor__recepcion__estado="finalizada"
        )
        vinculos = list(
            ModeloVinculoCatalogoDetalle.objects.filter(
                filtro_no_recibido,
                presentacion__producto_id__in=producto_ids,
                estado="vigente",
                cantidad_referencia_base__isnull=False,
                catalogacion__estado="confirmada",
                catalogacion__linea_pedido__estado_linea="activa",
                catalogacion__linea_pedido__estado_cumplimiento="embarcada",
                catalogacion__linea_pedido__id_pedido__estado="confirmado",
                catalogacion__linea_pedido__id_pedido__contenedor__fecha_estimada_llegada__isnull=False,
                ingresos__isnull=True,
            )
            .select_related(
                "presentacion__producto",
                "catalogacion__linea_pedido__id_pedido__contenedor",
            )
            .distinct()
        )
        lineas_vinculadas = set()
        for vinculo in vinculos:
            lineas_vinculadas.add(vinculo.catalogacion.linea_pedido_id)
            self._registrar_ingreso(
                ingresos,
                advertencias,
                vinculo.presentacion.producto_id,
                vinculo.catalogacion.linea_pedido.id_pedido.contenedor.fecha_estimada_llegada,
                vinculo.cantidad_referencia_base,
            )

        filtro_directo_no_recibido = Q(
            id_pedido__contenedor__recepcion__isnull=True
        ) | ~Q(id_pedido__contenedor__recepcion__estado="finalizada")
        lineas = (
            ModeloLineaPedido.objects.filter(
                filtro_directo_no_recibido,
                producto_id__in=producto_ids,
                estado_linea="activa",
                estado_cumplimiento="embarcada",
                id_pedido__estado="confirmado",
                id_pedido__contenedor__fecha_estimada_llegada__isnull=False,
            )
            .exclude(pk__in=lineas_vinculadas)
            .select_related("id_pedido__contenedor")
        )
        for linea in lineas:
            unidad = (linea.unidad_texto or "").strip().upper()
            if unidad not in UNIDADES_BASE_RECONOCIDAS:
                advertencias[linea.producto_id].append(
                    f"La línea en tránsito {linea.id_linea} no se incluyó porque su unidad no equivale inequívocamente a piezas."
                )
                continue
            self._registrar_ingreso(
                ingresos,
                advertencias,
                linea.producto_id,
                linea.id_pedido.contenedor.fecha_estimada_llegada,
                linea.cantidad,
            )
        return ingresos, advertencias

    @staticmethod
    def _registrar_ingreso(ingresos, advertencias, producto_id, fecha, cantidad):
        cantidad = Decimal(cantidad)
        if cantidad < 0 or cantidad != cantidad.to_integral_value():
            advertencias[producto_id].append(
                "Una cantidad en tránsito no se incluyó porque no representa piezas enteras."
            )
            return
        ingresos[producto_id].append(
            IngresoTransitoProducto(fecha, int(cantidad))
        )

    @staticmethod
    def _presentacion_compra(producto):
        presentaciones = list(producto.presentaciones.all())
        mapa = {presentacion.pk: presentacion for presentacion in presentaciones}
        cache = {}

        def factor(presentacion, visitados=None):
            if presentacion.pk in cache:
                return cache[presentacion.pk]
            visitados = set(visitados or ())
            if presentacion.pk in visitados:
                return 1
            visitados.add(presentacion.pk)
            if presentacion.presentacion_contenida_id is None:
                valor = 1
            else:
                contenida = mapa.get(presentacion.presentacion_contenida_id)
                valor = (
                    presentacion.cantidad_contenida * factor(contenida, visitados)
                    if contenida
                    else 1
                )
            cache[presentacion.pk] = valor
            return valor

        activas = [presentacion for presentacion in presentaciones if presentacion.activa]
        if not activas:
            return None
        elegida = max(activas, key=lambda presentacion: (factor(presentacion), presentacion.pk))
        return PresentacionCompraProducto(
            id_presentacion=elegida.pk,
            nombre=elegida.nombre,
            factor_base=factor(elegida),
        )
