from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP
import math
from pathlib import Path

from apps.forecasting.application.dtos import (
    CrearBorradorPedidoDTO,
    GuardarPlanificacionCompraDTO,
    SolicitudNecesidadCompraDTO,
    SolicitudPlanificacionPronosticoDTO,
    SolicitudPronosticoDTO,
)
from apps.forecasting.application.interfaces import (
    ICalendarioPredictivo,
    IExportadorDatasetDemanda,
    IFuenteDatasetDemanda,
    IRepositorioModelosPredictivos,
)
from apps.forecasting.domain.entities import (
    DatasetDemanda,
    PronosticoFamiliaPlanificacion,
    PronosticoSemanal,
    ResultadoPlanificacionPronostico,
    ResultadoPronostico,
    DistribucionProductoCompra,
    RecomendacionCompraFamilia,
    ResultadoNecesidadCompra,
)
from apps.forecasting.domain.exceptions import PeriodoPronosticoInvalido


class ErrorDatasetDemanda(ValueError):
    pass


def inicio_semana(fecha: date) -> date:
    return fecha - timedelta(days=fecha.weekday())


class PrepararDatasetColabService:
    """Genera, valida, agrega semanalmente y exporta el dataset de demostracion."""

    def __init__(self, fuente: IFuenteDatasetDemanda, exportador: IExportadorDatasetDemanda):
        self._fuente = fuente
        self._exportador = exportador

    def ejecutar(
        self,
        desde: date,
        hasta: date,
        semilla: int,
        directorio: Path,
        version: str,
    ) -> list[Path]:
        if desde > hasta:
            raise ErrorDatasetDemanda("La fecha inicial no puede ser posterior a la final.")
        if desde.weekday() != 0 or hasta.weekday() != 6:
            raise ErrorDatasetDemanda("El periodo debe contener semanas completas: lunes a domingo.")

        dataset = self._fuente.generar(desde, hasta, semilla)
        self._validar(dataset, desde, hasta)
        demanda_semanal = self._agregar_semanal(dataset, desde, hasta)
        resumen_series = self._resumir_series(dataset, demanda_semanal)
        metadatos = {
            "version": version,
            "semilla": semilla,
            "periodo_desde": desde.isoformat(),
            "periodo_hasta": hasta.isoformat(),
            "tipo_dato": "sintetico_demo",
            "unidad_base": "pieza",
            "cantidad_series": len(dataset.series),
            "cantidad_pedidos": len(dataset.pedidos),
            "cantidad_detalles": len(dataset.detalles),
            "cantidad_filas_semanales": len(demanda_semanal),
        }
        return self._exportador.exportar(
            dataset, demanda_semanal, resumen_series, directorio, metadatos
        )

    @staticmethod
    def _validar(dataset: DatasetDemanda, desde: date, hasta: date) -> None:
        calendario = {dia.fecha: dia for dia in dataset.calendario}
        series = {serie.codigo for serie in dataset.series}
        productos = {producto.codigo: producto for producto in dataset.productos}
        clientes = {cliente.codigo for cliente in dataset.clientes}
        pedidos = {pedido.codigo: pedido for pedido in dataset.pedidos}

        dias_esperados = (hasta - desde).days + 1
        if len(calendario) != dias_esperados:
            raise ErrorDatasetDemanda("El calendario no cubre todos los dias del periodo.")
        if len(series) != len(dataset.series):
            raise ErrorDatasetDemanda("Existen codigos de serie predictiva duplicados.")
        if len(productos) != len(dataset.productos):
            raise ErrorDatasetDemanda("Existen codigos de producto demo duplicados.")
        if len(pedidos) != len(dataset.pedidos):
            raise ErrorDatasetDemanda("Existen codigos de pedido duplicados.")

        series_inexistentes = sorted(
            {producto.serie for producto in dataset.productos if producto.serie not in series}
        )
        if series_inexistentes:
            raise ErrorDatasetDemanda(
                "Existen productos asignados a series predictivas inexistentes: "
                + ", ".join(series_inexistentes)
            )

        series_con_productos = {producto.serie for producto in dataset.productos}
        series_sin_productos = sorted(series - series_con_productos)
        if series_sin_productos:
            raise ErrorDatasetDemanda(
                "Existen series predictivas sin productos demostrativos: "
                + ", ".join(series_sin_productos)
            )

        detalles_por_pedido: defaultdict[str, int] = defaultdict(int)
        for pedido in dataset.pedidos:
            dia = calendario.get(pedido.fecha)
            if dia is None or not dia.es_laborable:
                raise ErrorDatasetDemanda(f"El pedido {pedido.codigo} pertenece a un dia cerrado.")
            if pedido.cliente not in clientes:
                raise ErrorDatasetDemanda(f"El pedido {pedido.codigo} referencia un cliente inexistente.")

        for detalle in dataset.detalles:
            if detalle.pedido not in pedidos:
                raise ErrorDatasetDemanda(f"El detalle referencia el pedido inexistente {detalle.pedido}.")
            producto = productos.get(detalle.producto)
            if producto is None:
                raise ErrorDatasetDemanda(f"El detalle referencia el producto inexistente {detalle.producto}.")
            if detalle.serie not in series or producto.serie != detalle.serie:
                raise ErrorDatasetDemanda(f"La serie del producto {detalle.producto} es inconsistente.")
            if detalle.cantidad_solicitada <= 0 or detalle.cantidad_vendida < 0:
                raise ErrorDatasetDemanda(
                    "Las cantidades solicitadas deben ser positivas y las vendidas no negativas."
                )
            if detalle.cantidad_solicitada != detalle.cantidad_vendida + detalle.cantidad_no_atendida:
                raise ErrorDatasetDemanda("Solicitada debe ser igual a vendida mas no atendida.")
            detalles_por_pedido[detalle.pedido] += 1

        pedidos_vacios = [codigo for codigo in pedidos if detalles_por_pedido[codigo] == 0]
        if pedidos_vacios:
            raise ErrorDatasetDemanda("No se permiten pedidos sin detalles.")

    @staticmethod
    def _split(semana: date, desde: date, total_semanas: int) -> str:
        indice = (semana - desde).days // 7
        limite_train = total_semanas // 2
        limite_validacion = limite_train + total_semanas // 4
        if indice < limite_train:
            return "train"
        if indice < limite_validacion:
            return "validation"
        return "test"

    def _agregar_semanal(self, dataset: DatasetDemanda, desde: date, hasta: date) -> list[dict]:
        dias_por_semana: defaultdict[date, int] = defaultdict(int)
        for dia in dataset.calendario:
            if dia.es_laborable:
                dias_por_semana[inicio_semana(dia.fecha)] += 1

        eventos_por_semana_serie: set[tuple[date, str, str]] = set()
        for evento in dataset.eventos:
            cursor = inicio_semana(evento.inicio)
            ultima = inicio_semana(evento.fin)
            while cursor <= ultima:
                for serie in evento.series_aplicables:
                    eventos_por_semana_serie.add((cursor, serie, evento.codigo))
                cursor += timedelta(days=7)

        acumulado: defaultdict[tuple[date, str], dict[str, int]] = defaultdict(
            lambda: {"solicitada": 0, "vendida": 0, "no_atendida": 0}
        )
        for detalle in dataset.detalles:
            clave = (inicio_semana(detalle.fecha), detalle.serie)
            acumulado[clave]["solicitada"] += detalle.cantidad_solicitada
            acumulado[clave]["vendida"] += detalle.cantidad_vendida
            acumulado[clave]["no_atendida"] += detalle.cantidad_no_atendida

        codigos_evento = sorted(
            {evento for serie in dataset.series for evento in serie.eventos}
        )
        total_semanas = ((hasta - desde).days + 1) // 7
        filas: list[dict] = []
        semana = desde
        while semana <= hasta:
            for serie in sorted(dataset.series, key=lambda item: item.codigo):
                cantidades = acumulado[(semana, serie.codigo)]
                fila = {
                    "ds": semana.isoformat(),
                    "serie_predictiva": serie.codigo,
                    "y": cantidades["solicitada"],
                    "cantidad_vendida": cantidades["vendida"],
                    "cantidad_no_atendida": cantidades["no_atendida"],
                    "dias_habiles": dias_por_semana[semana],
                    "split": self._split(semana, desde, total_semanas),
                    "origen": "sintetico_demo",
                }
                for evento in codigos_evento:
                    fila[evento] = int((semana, serie.codigo, evento) in eventos_por_semana_serie)
                filas.append(fila)
            semana += timedelta(days=7)
        return filas

    @staticmethod
    def _resumir_series(dataset: DatasetDemanda, demanda_semanal: list[dict]) -> list[dict]:
        valores_por_serie: defaultdict[str, list[int]] = defaultdict(list)
        for fila in demanda_semanal:
            valores_por_serie[fila["serie_predictiva"]].append(int(fila["y"]))

        resumen: list[dict] = []
        for serie in sorted(dataset.series, key=lambda item: item.codigo):
            valores = valores_por_serie[serie.codigo]
            positivos = [valor for valor in valores if valor > 0]
            semanas = len(valores)
            semanas_positivas = len(positivos)
            adi = semanas / semanas_positivas if semanas_positivas else math.inf
            if positivos:
                media = sum(positivos) / semanas_positivas
                varianza = sum((valor - media) ** 2 for valor in positivos) / semanas_positivas
                cv2 = varianza / (media**2) if media else math.inf
            else:
                cv2 = math.inf

            if adi <= 1.32 and cv2 <= 0.49:
                patron = "suave"
            elif adi <= 1.32:
                patron = "erratica"
            elif cv2 <= 0.49:
                patron = "intermitente"
            else:
                patron = "irregular"

            if semanas_positivas >= 104 and patron in {"suave", "erratica"}:
                estado = "apta"
                motivo = "Movimiento suficiente para evaluar Prophet."
            elif semanas_positivas >= 52:
                estado = "evaluar"
                motivo = "Debe compararse con la linea base por su intermitencia o dispersion."
            else:
                estado = "no_apta"
                motivo = "Tiene pocas semanas con demanda positiva para Prophet."

            resumen.append(
                {
                    "serie_predictiva": serie.codigo,
                    "nombre": serie.nombre,
                    "descripcion": serie.descripcion,
                    "semanas": semanas,
                    "semanas_positivas": semanas_positivas,
                    "semanas_cero": semanas - semanas_positivas,
                    "adi": "" if math.isinf(adi) else round(adi, 4),
                    "cv2": "" if math.isinf(cv2) else round(cv2, 4),
                    "patron_demanda": patron,
                    "estado_prophet": estado,
                    "motivo": motivo,
                }
            )
        return resumen


class GenerarPronosticoService:
    MAXIMO_SEMANAS = 52

    def __init__(
        self,
        modelos: IRepositorioModelosPredictivos,
        calendario: ICalendarioPredictivo,
    ):
        self._modelos = modelos
        self._calendario = calendario

    def ejecutar(self, solicitud: SolicitudPronosticoDTO) -> ResultadoPronostico:
        familia = solicitud.familia.strip().upper()
        if solicitud.fecha_desde.weekday() != 0:
            raise PeriodoPronosticoInvalido(
                "La fecha inicial debe corresponder a un lunes."
            )
        if not 1 <= solicitud.semanas <= self.MAXIMO_SEMANAS:
            raise PeriodoPronosticoInvalido(
                f"El horizonte debe estar entre 1 y {self.MAXIMO_SEMANAS} semanas."
            )

        configuracion = self._modelos.obtener_configuracion(familia)
        if solicitud.fecha_desde <= configuracion.fecha_corte:
            raise PeriodoPronosticoInvalido(
                "La fecha inicial debe ser posterior a la fecha de corte del modelo."
            )

        entradas = self._calendario.construir(
            solicitud.fecha_desde,
            solicitud.semanas,
            configuracion.regresores,
        )
        predicciones = self._modelos.predecir(configuracion, entradas)
        if len(predicciones) != solicitud.semanas:
            raise PeriodoPronosticoInvalido(
                "El modelo no devolvio todas las semanas solicitadas."
            )

        pronosticos = tuple(self._normalizar(item) for item in predicciones)
        advertencias = []
        if configuracion.origen_datos == "sintetico_demo":
            advertencias.append(
                "Modelo demostrativo entrenado con datos sintéticos; "
                "no representa precisión comprobada con ventas reales. "
                "La recomendación requiere validación administrativa antes de comprar."
            )
        if configuracion.estado != "favorable":
            estado_legible = {
                "cautela": "Cautela",
                "no_concluyente": "No concluyente",
            }.get(configuracion.estado, configuracion.estado.replace("_", " ").capitalize())
            advertencias.append(
                f"El estado de evaluación del modelo es {estado_legible}."
            )

        return ResultadoPronostico(
            familia=configuracion.familia,
            transformacion=configuracion.transformacion,
            estado_modelo=configuracion.estado,
            origen_datos=configuracion.origen_datos,
            fecha_corte_modelo=configuracion.fecha_corte,
            total_demanda_estimada=sum(item.demanda_estimada for item in pronosticos),
            advertencias=tuple(advertencias),
            pronosticos=pronosticos,
        )

    @staticmethod
    def _normalizar(prediccion) -> PronosticoSemanal:
        estimacion = max(0, GenerarPronosticoService._redondear(prediccion.estimacion))
        inferior = max(0, GenerarPronosticoService._redondear(prediccion.limite_inferior))
        superior = max(0, GenerarPronosticoService._redondear(prediccion.limite_superior))
        inferior = min(inferior, estimacion)
        superior = max(superior, estimacion)
        return PronosticoSemanal(
            semana=prediccion.semana,
            demanda_estimada=estimacion,
            limite_inferior=inferior,
            limite_superior=superior,
        )

    @staticmethod
    def _redondear(valor: Decimal) -> int:
        return int(valor.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


class ListarModelosPredictivosService:
    def __init__(self, modelos: IRepositorioModelosPredictivos):
        self._modelos = modelos

    def ejecutar(self):
        return self._modelos.listar_configuraciones()


class ListarFamiliasPredictivasService:
    def __init__(self, familias):
        self._familias = familias

    def ejecutar(self, incluir_inactivas=False):
        return self._familias.listar(solo_activas=not incluir_inactivas)


class GenerarPlanificacionPronosticoService:
    """Genera demanda previa a la llegada y cobertura posterior por familia."""

    MAXIMO_FAMILIAS = 20
    MAXIMO_COBERTURA = 26

    def __init__(self, generador, modelos, proveedor_hoy=date.today):
        self._generador = generador
        self._modelos = modelos
        self._proveedor_hoy = proveedor_hoy

    def ejecutar(
        self, solicitud: SolicitudPlanificacionPronosticoDTO
    ) -> ResultadoPlanificacionPronostico:
        familias = self._normalizar_familias(solicitud.familias)
        if not 1 <= solicitud.semanas_cobertura <= self.MAXIMO_COBERTURA:
            raise PeriodoPronosticoInvalido(
                f"La cobertura debe estar entre 1 y {self.MAXIMO_COBERTURA} semanas."
            )

        configuraciones = tuple(
            self._modelos.obtener_configuracion(familia) for familia in familias
        )
        referencia = max(
            self._proveedor_hoy(),
            max(configuracion.fecha_corte for configuracion in configuraciones),
        )
        fecha_inicio = inicio_semana(referencia) + timedelta(weeks=1)
        semana_llegada = inicio_semana(solicitud.fecha_estimada_llegada)
        if semana_llegada < fecha_inicio:
            raise PeriodoPronosticoInvalido(
                "La fecha estimada de llegada debe pertenecer a una semana futura pronosticable."
            )

        semanas_hasta_llegada = ((semana_llegada - fecha_inicio).days // 7) + 1
        semanas_totales = semanas_hasta_llegada + solicitud.semanas_cobertura
        if semanas_totales > GenerarPronosticoService.MAXIMO_SEMANAS:
            raise PeriodoPronosticoInvalido(
                "La fecha de llegada y la cobertura superan el horizonte máximo de 52 semanas."
            )

        resultados = tuple(
            self._generar_familia(
                familia,
                fecha_inicio,
                semanas_totales,
                semanas_hasta_llegada,
            )
            for familia in familias
        )
        return ResultadoPlanificacionPronostico(
            fecha_estimada_llegada=solicitud.fecha_estimada_llegada,
            fecha_inicio_pronostico=fecha_inicio,
            fecha_inicio_cobertura=fecha_inicio + timedelta(weeks=semanas_hasta_llegada),
            semanas_hasta_llegada=semanas_hasta_llegada,
            semanas_cobertura=solicitud.semanas_cobertura,
            resultados=resultados,
        )

    def _generar_familia(self, familia, fecha_inicio, semanas_totales, corte):
        resultado = self._generador.ejecutar(
            SolicitudPronosticoDTO(familia, fecha_inicio, semanas_totales)
        )
        hasta_llegada = resultado.pronosticos[:corte]
        cobertura = resultado.pronosticos[corte:]
        return PronosticoFamiliaPlanificacion(
            familia=resultado.familia,
            demanda_hasta_llegada=sum(item.demanda_estimada for item in hasta_llegada),
            demanda_cobertura=sum(item.demanda_estimada for item in cobertura),
            limite_inferior=sum(item.limite_inferior for item in cobertura),
            limite_superior=sum(item.limite_superior for item in cobertura),
            estado_modelo=resultado.estado_modelo,
            transformacion=resultado.transformacion,
            advertencias=resultado.advertencias,
            pronosticos_hasta_llegada=hasta_llegada,
            pronosticos_cobertura=cobertura,
        )

    def _normalizar_familias(self, familias):
        normalizadas = tuple((familia or "").strip().upper() for familia in familias)
        if not normalizadas:
            raise PeriodoPronosticoInvalido("Seleccione al menos una familia predictiva.")
        if len(normalizadas) > self.MAXIMO_FAMILIAS:
            raise PeriodoPronosticoInvalido(
                f"No se permiten más de {self.MAXIMO_FAMILIAS} familias por solicitud."
            )
        if any(not familia for familia in normalizadas):
            raise PeriodoPronosticoInvalido("Las familias predictivas no pueden estar vacías.")
        if len(set(normalizadas)) != len(normalizadas):
            raise PeriodoPronosticoInvalido("No repita familias predictivas.")
        return normalizadas


class CalcularNecesidadCompraService:
    """Combina pronóstico, existencias, reservas e ingresos sin crear pedidos."""

    PRECISION_PORCENTAJE = Decimal("0.0001")

    def __init__(self, pronosticos, datos_planificacion):
        self._pronosticos = pronosticos
        self._datos = datos_planificacion

    def ejecutar(self, solicitud: SolicitudNecesidadCompraDTO) -> ResultadoNecesidadCompra:
        pronostico = self._pronosticos.ejecutar(
            SolicitudPlanificacionPronosticoDTO(
                solicitud.fecha_estimada_llegada,
                solicitud.semanas_cobertura,
                solicitud.familias,
            )
        )
        productos = self._datos.consultar(
            tuple(item.familia for item in pronostico.resultados),
            pronostico.fecha_inicio_cobertura,
            pronostico.semanas_cobertura,
        )
        por_familia = defaultdict(list)
        for producto in productos:
            por_familia[producto.familia].append(producto)
        manuales = self._distribuciones_manuales(solicitud.distribuciones_manuales)
        familias_pronosticadas = {item.familia for item in pronostico.resultados}
        familias_manuales_ajenas = set(manuales) - familias_pronosticadas
        if familias_manuales_ajenas:
            raise PeriodoPronosticoInvalido(
                "Existen distribuciones manuales para familias no solicitadas: "
                + ", ".join(sorted(familias_manuales_ajenas))
                + "."
            )

        recomendaciones = tuple(
            self._calcular_familia(
                item,
                por_familia.get(item.familia, []),
                solicitud.fecha_estimada_llegada,
                pronostico.fecha_inicio_cobertura,
                pronostico.semanas_cobertura,
                manuales.get(item.familia),
            )
            for item in pronostico.resultados
        )
        return ResultadoNecesidadCompra(
            fecha_estimada_llegada=pronostico.fecha_estimada_llegada,
            fecha_inicio_pronostico=pronostico.fecha_inicio_pronostico,
            fecha_inicio_cobertura=pronostico.fecha_inicio_cobertura,
            semanas_cobertura=pronostico.semanas_cobertura,
            recomendaciones=recomendaciones,
        )

    def _calcular_familia(
        self,
        pronostico,
        productos,
        fecha_llegada,
        inicio_cobertura,
        semanas_cobertura,
        participacion_manual,
    ):
        advertencias = list(pronostico.advertencias)
        if not productos:
            advertencias.append("No existen productos activos asignados a esta familia.")
            return self._sin_productos(pronostico, advertencias)

        sin_apertura = [p.codigo_interno for p in productos if p.stock_fisico is None]
        sin_minimo = [p.codigo_interno for p in productos if p.stock_minimo is None]
        if sin_apertura:
            advertencias.append(
                "Productos sin apertura de inventario: " + ", ".join(sin_apertura) + "."
            )
        if sin_minimo:
            advertencias.append(
                "Productos sin stock mínimo configurado: " + ", ".join(sin_minimo) + "."
            )
        advertencias.extend(
            advertencia
            for producto in productos
            for advertencia in producto.advertencias_datos
        )

        stock_fisico = None if sin_apertura else sum(p.stock_fisico for p in productos)
        reservado = sum(p.cantidad_reservada for p in productos)
        disponible = None if stock_fisico is None else stock_fisico - reservado
        stock_minimo = sum(p.stock_minimo or 0 for p in productos)
        fin_cobertura = inicio_cobertura + timedelta(weeks=semanas_cobertura)
        ingresos_antes = sum(
            ingreso.cantidad_base
            for producto in productos
            for ingreso in producto.ingresos_transito
            if ingreso.fecha_estimada_llegada <= fecha_llegada
        )
        ingresos_cobertura = sum(
            ingreso.cantidad_base
            for producto in productos
            for ingreso in producto.ingresos_transito
            if fecha_llegada < ingreso.fecha_estimada_llegada < fin_cobertura
        )
        proyectado = (
            None
            if disponible is None
            else disponible + ingresos_antes - pronostico.demanda_hasta_llegada
        )
        stock_utilizable_llegada = (
            None if proyectado is None else max(0, proyectado)
        )
        if proyectado is not None and proyectado < 0:
            advertencias.append(
                "Posible demanda no atendida antes de la llegada: "
                f"{abs(proyectado):,} piezas. Este faltante es una alerta y no "
                "se suma a la compra recomendada; adelante la llegada o evalúe "
                "abastecimiento alternativo."
            )
        necesidad = (
            None
            if stock_utilizable_llegada is None
            else max(
                0,
                pronostico.demanda_cobertura
                + stock_minimo
                - stock_utilizable_llegada
                - ingresos_cobertura,
            )
        )

        participaciones, origen = self._participaciones(
            pronostico.familia, productos, participacion_manual
        )
        if participaciones is None:
            advertencias.append(
                "No existen ventas comparables; defina manualmente participaciones que sumen 100 %."
            )
        distribucion = self._distribuir(productos, necesidad, participaciones)
        estado = (
            "datos_incompletos"
            if necesidad is None
            else "requiere_distribucion_manual"
            if participaciones is None
            else "calculada"
        )
        return RecomendacionCompraFamilia(
            familia=pronostico.familia,
            demanda_hasta_llegada=pronostico.demanda_hasta_llegada,
            demanda_cobertura=pronostico.demanda_cobertura,
            stock_fisico=stock_fisico,
            cantidad_reservada=reservado,
            stock_disponible=disponible,
            stock_minimo=stock_minimo,
            ingresos_antes_llegada=ingresos_antes,
            ingresos_durante_cobertura=ingresos_cobertura,
            stock_proyectado_llegada=proyectado,
            necesidad_recomendada_base=necesidad,
            estado_modelo=pronostico.estado_modelo,
            estado_calculo=estado,
            origen_distribucion=origen,
            suma_participacion=(
                sum(participaciones.values(), Decimal("0"))
                if participaciones is not None
                else Decimal("0")
            ),
            advertencias=tuple(advertencias),
            productos=distribucion,
            limite_inferior_cobertura=pronostico.limite_inferior,
            limite_superior_cobertura=pronostico.limite_superior,
        )

    def _participaciones(self, familia, productos, manual):
        ids = {producto.producto_id for producto in productos}
        if manual is not None:
            desconocidos = set(manual) - ids
            if desconocidos:
                raise PeriodoPronosticoInvalido(
                    f"La distribución manual de {familia} contiene productos ajenos o inactivos."
                )
            porcentajes = {producto_id: manual.get(producto_id, Decimal("0")) for producto_id in ids}
            if sum(porcentajes.values(), Decimal("0")) != Decimal("100"):
                raise PeriodoPronosticoInvalido(
                    f"La distribución manual de {familia} debe sumar exactamente 100 %."
                )
            return porcentajes, "manual"

        total = sum(producto.ventas_comparables for producto in productos)
        if total == 0:
            if len(productos) == 1:
                return {productos[0].producto_id: Decimal("100")}, "producto_unico"
            return None, "pendiente_manual"
        porcentajes = {
            producto.producto_id: (
                Decimal(producto.ventas_comparables) * Decimal("100") / Decimal(total)
            ).quantize(self.PRECISION_PORCENTAJE)
            for producto in productos
        }
        diferencia = Decimal("100") - sum(porcentajes.values(), Decimal("0"))
        mayor = max(productos, key=lambda producto: (producto.ventas_comparables, -producto.producto_id))
        porcentajes[mayor.producto_id] += diferencia
        return porcentajes, "historial_ventas"

    def _distribuir(self, productos, necesidad, participaciones):
        asignaciones = {producto.producto_id: None for producto in productos}
        if necesidad is not None and participaciones is not None:
            exactos = {
                producto.producto_id: Decimal(necesidad)
                * participaciones[producto.producto_id]
                / Decimal("100")
                for producto in productos
            }
            asignaciones = {
                producto_id: int(valor.to_integral_value(rounding=ROUND_FLOOR))
                for producto_id, valor in exactos.items()
            }
            restantes = necesidad - sum(asignaciones.values())
            orden = sorted(
                productos,
                key=lambda producto: (
                    exactos[producto.producto_id] - asignaciones[producto.producto_id],
                    -producto.producto_id,
                ),
                reverse=True,
            )
            for producto in orden[:restantes]:
                asignaciones[producto.producto_id] += 1

        salida = []
        for producto in productos:
            objetivo = asignaciones[producto.producto_id]
            factor = producto.presentacion_compra.factor_base
            paquetes = (
                None
                if objetivo is None
                else int((Decimal(objetivo) / Decimal(factor)).to_integral_value(rounding=ROUND_CEILING))
            )
            compra_base = None if paquetes is None else paquetes * factor
            salida.append(
                DistribucionProductoCompra(
                    producto_id=producto.producto_id,
                    codigo_interno=producto.codigo_interno,
                    nombre=producto.nombre,
                    ventas_comparables=producto.ventas_comparables,
                    producto_nuevo_sin_historial=producto.ventas_comparables == 0,
                    participacion_porcentual=(
                        None if participaciones is None else participaciones[producto.producto_id]
                    ),
                    cantidad_objetivo_base=objetivo,
                    presentacion_id=producto.presentacion_compra.id_presentacion,
                    presentacion_nombre=producto.presentacion_compra.nombre,
                    factor_base=factor,
                    cantidad_presentaciones=paquetes,
                    cantidad_compra_base=compra_base,
                    excedente_empaque_base=(
                        None if compra_base is None else compra_base - objetivo
                    ),
                )
            )
        return tuple(salida)

    @staticmethod
    def _distribuciones_manuales(distribuciones):
        resultado = {}
        for distribucion in distribuciones:
            familia = distribucion.familia.strip().upper()
            if familia in resultado:
                raise PeriodoPronosticoInvalido("No repita distribuciones manuales por familia.")
            participaciones = {}
            for item in distribucion.participaciones:
                if item.producto_id in participaciones:
                    raise PeriodoPronosticoInvalido("No repita productos en una distribución manual.")
                if item.porcentaje < 0 or item.porcentaje > 100:
                    raise PeriodoPronosticoInvalido("Cada participación debe estar entre 0 y 100 %.")
                participaciones[item.producto_id] = item.porcentaje
            resultado[familia] = participaciones
        return resultado

    @staticmethod
    def _sin_productos(pronostico, advertencias):
        return RecomendacionCompraFamilia(
            familia=pronostico.familia,
            demanda_hasta_llegada=pronostico.demanda_hasta_llegada,
            demanda_cobertura=pronostico.demanda_cobertura,
            stock_fisico=None,
            cantidad_reservada=0,
            stock_disponible=None,
            stock_minimo=0,
            ingresos_antes_llegada=0,
            ingresos_durante_cobertura=0,
            stock_proyectado_llegada=None,
            necesidad_recomendada_base=None,
            estado_modelo=pronostico.estado_modelo,
            estado_calculo="sin_productos",
            origen_distribucion="no_disponible",
            suma_participacion=Decimal("0"),
            advertencias=tuple(advertencias),
            productos=(),
            limite_inferior_cobertura=pronostico.limite_inferior,
            limite_superior_cobertura=pronostico.limite_superior,
        )


class GuardarPlanificacionCompraService:
    ESCENARIOS = {"esperado", "optimista", "conservador"}

    def __init__(self, calculador, repositorio, modelos=None):
        self._calculador = calculador
        self._repositorio = repositorio
        self._modelos = modelos

    def ejecutar(self, solicitud: GuardarPlanificacionCompraDTO):
        escenario = (solicitud.escenario or "").strip().lower()
        if escenario not in self.ESCENARIOS:
            raise PeriodoPronosticoInvalido("El escenario de visualización no es válido.")
        resultado = self._calculador.ejecutar(
            SolicitudNecesidadCompraDTO(
                fecha_estimada_llegada=solicitud.fecha_estimada_llegada,
                semanas_cobertura=solicitud.semanas_cobertura,
                familias=solicitud.familias,
                distribuciones_manuales=solicitud.distribuciones_manuales,
            )
        )
        trazabilidad = None
        if self._modelos is not None:
            trazabilidad = self._modelos.obtener_trazabilidad(
                tuple(item.familia for item in resultado.recomendaciones)
            )
        return self._repositorio.guardar(
            resultado,
            escenario,
            solicitud.usuario_id,
            trazabilidad=trazabilidad,
        )


class ListarPlanificacionesCompraService:
    def __init__(self, repositorio):
        self._repositorio = repositorio

    def ejecutar(self, limite=50):
        return self._repositorio.listar(limite)


class ObtenerPlanificacionCompraService:
    def __init__(self, repositorio):
        self._repositorio = repositorio

    def ejecutar(self, planificacion_id):
        return self._repositorio.obtener(planificacion_id)


class CrearBorradorPedidoService:
    """Delega la creación idempotente; nunca cambia el pedido a confirmado."""

    def __init__(self, creador_borrador):
        self._creador = creador_borrador

    def ejecutar(self, solicitud: CrearBorradorPedidoDTO):
        clave = (solicitud.clave_idempotencia or "").strip()
        if not clave or len(clave) > 100:
            raise PeriodoPronosticoInvalido(
                "La clave de idempotencia del borrador es obligatoria y admite hasta 100 caracteres."
            )
        return self._creador.crear(
            solicitud.planificacion_id,
            solicitud.agente_compra_id,
            clave,
            solicitud.usuario_id,
        )
