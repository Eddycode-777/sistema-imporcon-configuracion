from datetime import datetime
from decimal import Decimal

from django.db import transaction

from apps.forecasting.application.interfaces import (
    ICreadorBorradorPedido,
    IRepositorioPlanificacionesCompra,
)
from apps.forecasting.domain.entities import (
    BorradorPedidoCreado,
    DistribucionProductoCompra,
    PlanificacionCompraGuardada,
    RecomendacionCompraFamilia,
    ResultadoNecesidadCompra,
)
from apps.forecasting.domain.exceptions import (
    PlanificacionCompraIncompleta,
    PlanificacionCompraNoDisponible,
)
from apps.forecasting.infrastructure.models import (
    ModeloEjecucionPredictiva,
    ModeloFamiliaPredictiva,
    ModeloPlanificacionCompra,
    ModeloPlanificacionFamilia,
    ModeloPlanificacionProducto,
)
from apps.catalog.infrastructure.models import ModeloPresentacion, ModeloProducto
from apps.supply.application.dtos.pedido_dto import CrearLineaDTO, CrearPedidoDTO
from apps.supply.application.services.pedido_service import PedidoService
from apps.supply.infrastructure.repositories import (
    RepositorioAgenteCompra,
    RepositorioConsultaPrecioReferencia,
    RepositorioDocumentoPedido,
    RepositorioHistorialPedido,
    RepositorioPedido,
    RepositorioProveedor,
    RepositorioSolicitudCotizacion,
)
from apps.supply.infrastructure.servicios_infraestructura import (
    GeneradorPdfPedido,
    RelojSistema,
    UnitOfWorkDjango,
)


def _servicio_pedidos():
    return PedidoService(
        repo_pedido=RepositorioPedido(),
        repo_proveedor=RepositorioProveedor(),
        repo_agente=RepositorioAgenteCompra(),
        repo_consulta_referencia=RepositorioConsultaPrecioReferencia(),
        repo_cotizacion=RepositorioSolicitudCotizacion(),
        repo_documentos=RepositorioDocumentoPedido(),
        repo_historial=RepositorioHistorialPedido(),
        generador_pdf=GeneradorPdfPedido(),
        reloj=RelojSistema(),
        uow=UnitOfWorkDjango(),
    )


class RepositorioPlanificacionesCompra(IRepositorioPlanificacionesCompra):
    @transaction.atomic
    def guardar(self, resultado, escenario, usuario_id, trazabilidad=None):
        if not trazabilidad:
            raise PlanificacionCompraIncompleta(
                "No se pudo identificar el paquete predictivo que genero la planificacion."
            )
        codigos = [item.familia for item in resultado.recomendaciones]
        familias = {
            item.codigo: item
            for item in ModeloFamiliaPredictiva.objects.filter(codigo__in=codigos)
        }
        faltantes = set(codigos) - set(familias)
        if faltantes:
            raise PlanificacionCompraNoDisponible(
                "No existen las familias predictivas: " + ", ".join(sorted(faltantes)) + "."
            )

        productos_solicitados = {
            producto.producto_id: (recomendacion.familia, producto.presentacion_id)
            for recomendacion in resultado.recomendaciones
            for producto in recomendacion.productos
        }
        productos_validos = {
            producto.pk: producto.familia_predictiva.codigo
            for producto in ModeloProducto.objects.filter(
                pk__in=productos_solicitados,
                familia_predictiva__isnull=False,
            ).select_related("familia_predictiva")
        }
        presentaciones_validas = set(
            ModeloPresentacion.objects.filter(
                pk__in=[item[1] for item in productos_solicitados.values()]
            ).values_list("pk", "producto_id")
        )
        for producto_id, (familia, presentacion_id) in productos_solicitados.items():
            if productos_validos.get(producto_id) != familia:
                raise PlanificacionCompraIncompleta(
                    "Un producto no pertenece a la familia predictiva planificada."
                )
            if (presentacion_id, producto_id) not in presentaciones_validas:
                raise PlanificacionCompraIncompleta(
                    "La presentacion de compra no pertenece al producto planificado."
                )

        fecha_entrenamiento = trazabilidad.get("fecha_entrenamiento")
        if isinstance(fecha_entrenamiento, str):
            fecha_entrenamiento = datetime.fromisoformat(fecha_entrenamiento)
        ejecucion = ModeloEjecucionPredictiva.objects.create(
            identificador_paquete=trazabilidad["identificador_paquete"],
            version_dataset=trazabilidad["version_dataset"],
            origen_datos=trazabilidad["origen_datos"],
            fecha_corte=trazabilidad["fecha_corte"],
            fecha_entrenamiento=fecha_entrenamiento,
            configuracion=trazabilidad.get("parametros", {}),
            metricas=trazabilidad.get("metricas", {}),
            artefactos=trazabilidad.get("artefactos", {}),
            parametros_ejecucion={
                "escenario": escenario,
                "fecha_estimada_llegada": resultado.fecha_estimada_llegada.isoformat(),
                "fecha_inicio_pronostico": resultado.fecha_inicio_pronostico.isoformat(),
                "fecha_inicio_cobertura": resultado.fecha_inicio_cobertura.isoformat(),
                "semanas_cobertura": resultado.semanas_cobertura,
                "familias": codigos,
            },
        )

        planificacion = ModeloPlanificacionCompra.objects.create(
            fecha_estimada_llegada=resultado.fecha_estimada_llegada,
            fecha_inicio_pronostico=resultado.fecha_inicio_pronostico,
            fecha_inicio_cobertura=resultado.fecha_inicio_cobertura,
            semanas_cobertura=resultado.semanas_cobertura,
            escenario=escenario,
            creada_por_id=usuario_id,
            ejecucion_predictiva=ejecucion,
        )
        for recomendacion in resultado.recomendaciones:
            detalle = ModeloPlanificacionFamilia.objects.create(
                planificacion=planificacion,
                familia=familias[recomendacion.familia],
                demanda_hasta_llegada=recomendacion.demanda_hasta_llegada,
                demanda_cobertura=recomendacion.demanda_cobertura,
                limite_inferior_cobertura=recomendacion.limite_inferior_cobertura,
                limite_superior_cobertura=recomendacion.limite_superior_cobertura,
                stock_fisico=recomendacion.stock_fisico,
                cantidad_reservada=recomendacion.cantidad_reservada,
                stock_disponible=recomendacion.stock_disponible,
                stock_minimo=recomendacion.stock_minimo,
                ingresos_antes_llegada=recomendacion.ingresos_antes_llegada,
                ingresos_durante_cobertura=recomendacion.ingresos_durante_cobertura,
                stock_proyectado_llegada=recomendacion.stock_proyectado_llegada,
                necesidad_recomendada_base=recomendacion.necesidad_recomendada_base,
                estado_modelo=recomendacion.estado_modelo,
                estado_calculo=recomendacion.estado_calculo,
                origen_distribucion=recomendacion.origen_distribucion,
                suma_participacion=recomendacion.suma_participacion,
                advertencias=list(recomendacion.advertencias),
            )
            for producto in recomendacion.productos:
                ModeloPlanificacionProducto.objects.create(
                    planificacion_familia=detalle,
                    producto_id=producto.producto_id,
                    presentacion_id=producto.presentacion_id,
                    ventas_comparables=producto.ventas_comparables,
                    producto_nuevo_sin_historial=producto.producto_nuevo_sin_historial,
                    participacion_porcentual=producto.participacion_porcentual,
                    cantidad_objetivo_base=producto.cantidad_objetivo_base,
                    factor_base=producto.factor_base,
                    cantidad_presentaciones=producto.cantidad_presentaciones,
                    cantidad_compra_base=producto.cantidad_compra_base,
                    excedente_empaque_base=producto.excedente_empaque_base,
                )
        return self.obtener(planificacion.pk)

    def listar(self, limite=50):
        ids = list(
            ModeloPlanificacionCompra.objects.order_by("-creada_en")
            .values_list("pk", flat=True)[:limite]
        )
        return tuple(self.obtener(item) for item in ids)

    def obtener(self, planificacion_id):
        try:
            planificacion = (
                ModeloPlanificacionCompra.objects.select_related("pedido_borrador")
                .prefetch_related(
                    "familias__familia",
                    "familias__productos__producto",
                    "familias__productos__presentacion",
                )
                .get(pk=planificacion_id)
            )
        except ModeloPlanificacionCompra.DoesNotExist as exc:
            raise PlanificacionCompraNoDisponible() from exc

        recomendaciones = []
        for detalle in planificacion.familias.all():
            productos = tuple(
                DistribucionProductoCompra(
                    producto_id=item.producto_id,
                    codigo_interno=item.producto.codigo_interno,
                    nombre=item.producto.nombre,
                    ventas_comparables=item.ventas_comparables,
                    producto_nuevo_sin_historial=item.producto_nuevo_sin_historial,
                    participacion_porcentual=item.participacion_porcentual,
                    cantidad_objetivo_base=item.cantidad_objetivo_base,
                    presentacion_id=item.presentacion_id,
                    presentacion_nombre=item.presentacion.nombre,
                    factor_base=item.factor_base,
                    cantidad_presentaciones=item.cantidad_presentaciones,
                    cantidad_compra_base=item.cantidad_compra_base,
                    excedente_empaque_base=item.excedente_empaque_base,
                )
                for item in detalle.productos.all()
            )
            recomendaciones.append(
                RecomendacionCompraFamilia(
                    familia=detalle.familia.codigo,
                    demanda_hasta_llegada=detalle.demanda_hasta_llegada,
                    demanda_cobertura=detalle.demanda_cobertura,
                    stock_fisico=detalle.stock_fisico,
                    cantidad_reservada=detalle.cantidad_reservada,
                    stock_disponible=detalle.stock_disponible,
                    stock_minimo=detalle.stock_minimo,
                    ingresos_antes_llegada=detalle.ingresos_antes_llegada,
                    ingresos_durante_cobertura=detalle.ingresos_durante_cobertura,
                    stock_proyectado_llegada=detalle.stock_proyectado_llegada,
                    necesidad_recomendada_base=detalle.necesidad_recomendada_base,
                    estado_modelo=detalle.estado_modelo,
                    estado_calculo=detalle.estado_calculo,
                    origen_distribucion=detalle.origen_distribucion,
                    suma_participacion=detalle.suma_participacion,
                    advertencias=tuple(detalle.advertencias),
                    productos=productos,
                    limite_inferior_cobertura=detalle.limite_inferior_cobertura,
                    limite_superior_cobertura=detalle.limite_superior_cobertura,
                )
            )
        resultado = ResultadoNecesidadCompra(
            fecha_estimada_llegada=planificacion.fecha_estimada_llegada,
            fecha_inicio_pronostico=planificacion.fecha_inicio_pronostico,
            fecha_inicio_cobertura=planificacion.fecha_inicio_cobertura,
            semanas_cobertura=planificacion.semanas_cobertura,
            recomendaciones=tuple(recomendaciones),
        )
        return PlanificacionCompraGuardada(
            id_planificacion=planificacion.pk,
            escenario=planificacion.escenario,
            estado=planificacion.estado,
            creada_en=planificacion.creada_en.isoformat(),
            pedido_borrador_id=planificacion.pedido_borrador_id,
            resultado=resultado,
        )


class CreadorBorradorPedidoAbastecimiento(ICreadorBorradorPedido):
    @transaction.atomic
    def crear(self, planificacion_id, agente_compra_id, clave_idempotencia, usuario_id):
        try:
            planificacion = (
                ModeloPlanificacionCompra.objects.select_for_update()
                .prefetch_related(
                    "familias__productos__producto",
                    "familias__productos__presentacion",
                )
                .get(pk=planificacion_id)
            )
        except ModeloPlanificacionCompra.DoesNotExist as exc:
            raise PlanificacionCompraNoDisponible() from exc

        if planificacion.pedido_borrador_id:
            pedido = planificacion.pedido_borrador
            return BorradorPedidoCreado(
                planificacion.pk,
                pedido.pk,
                pedido.numero_pedido,
                pedido.estado,
                pedido.origen,
                False,
            )
        usada = ModeloPlanificacionCompra.objects.filter(
            clave_idempotencia_borrador=clave_idempotencia
        ).exclude(pk=planificacion.pk).exists()
        if usada:
            raise PlanificacionCompraIncompleta(
                "La clave de idempotencia ya pertenece a otra planificación."
            )

        familias = list(planificacion.familias.all())
        incompletas = [item.familia.codigo for item in familias if item.estado_calculo != "calculada"]
        if incompletas:
            raise PlanificacionCompraIncompleta(
                "Complete los datos o la distribución de: " + ", ".join(incompletas) + "."
            )
        productos = [
            item
            for familia in familias
            for item in familia.productos.all()
            if item.cantidad_presentaciones and item.cantidad_presentaciones > 0
        ]
        if not productos:
            raise PlanificacionCompraIncompleta(
                "La planificación no contiene cantidades recomendadas para crear un pedido."
            )

        servicio = _servicio_pedidos()
        pedido = servicio.crear_pedido(
            CrearPedidoDTO(
                agente_compra_id=agente_compra_id,
                nota_destino=(
                    f"Planificación predictiva #{planificacion.pk} · llegada estimada "
                    f"{planificacion.fecha_estimada_llegada.isoformat()}"
                ),
                etiqueta_avance="iniciado",
                origen="planificacion_predictiva",
            )
        )
        for producto in productos:
            linea = servicio.agregar_linea(
                pedido.id_pedido,
                CrearLineaDTO(
                    producto_id=producto.producto_id,
                    descripcion_nueva=producto.producto.nombre,
                    cantidad=Decimal(producto.cantidad_presentaciones),
                    unidad_texto=producto.presentacion.nombre,
                    indicaciones_compra=(
                        f"Origen: planificación predictiva #{planificacion.pk}. "
                        f"Presentación sugerida: {producto.presentacion.nombre} "
                        f"(factor {producto.factor_base}); equivalente a "
                        f"{producto.cantidad_compra_base} piezas base. Revisar proveedor y precio."
                    ),
                ),
            )
            producto.linea_pedido_id = linea.id_linea
            producto.save(update_fields=["linea_pedido"])

        planificacion.pedido_borrador_id = pedido.id_pedido
        planificacion.clave_idempotencia_borrador = clave_idempotencia
        planificacion.estado = "borrador_creado"
        planificacion.save(
            update_fields=[
                "pedido_borrador",
                "clave_idempotencia_borrador",
                "estado",
                "actualizada_en",
            ]
        )
        return BorradorPedidoCreado(
            planificacion.pk,
            pedido.id_pedido,
            pedido.numero_pedido,
            pedido.estado,
            pedido.origen,
            True,
        )
