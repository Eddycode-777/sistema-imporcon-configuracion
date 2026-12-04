"""Orquesta el registro de una cotización que ya fue acordada externamente."""

from decimal import Decimal

from apps.supply.application.dtos.cotizacion_dto import (
    CrearSolicitudCotizacionDTO,
    DecidirItemDTO,
    RegistrarCotizacionManualDTO,
    RegistrarItemCotizacionDTO,
    RegistrarRespuestaItemDTO,
    ResultadoCierreSolicitudDTO,
)
from apps.supply.application.dtos.pedido_dto import CrearLineaDTO
from apps.supply.application.interfaces import IUnitOfWork
from apps.supply.application.services.cotizacion_service import CotizacionService
from apps.supply.application.services.pedido_service import PedidoService
from apps.supply.domain.constants import TipoItemCotizacion
from apps.supply.domain.exceptions import LineaNoEncontradaError, OperacionNoPermitidaError


class RegistroCotizacionManualService:
    """Registra respuesta, aprobación y cierre sin generar un envío al agente."""

    def __init__(
        self,
        pedido_service: PedidoService,
        cotizacion_service: CotizacionService,
        uow: IUnitOfWork,
    ):
        self._pedidos = pedido_service
        self._cotizaciones = cotizacion_service
        self._uow = uow

    def registrar(
        self, dto: RegistrarCotizacionManualDTO, usuario_id: int
    ) -> ResultadoCierreSolicitudDTO:
        """Aplica todo el acuerdo o no aplica nada si alguna validación falla."""
        with self._uow.atomic():
            if dto.tipo == TipoItemCotizacion.NUEVO_PRODUCTO.value:
                producto_id = dto.producto_id
                descripcion_nueva = dto.descripcion_nueva
                if dto.id_linea is not None:
                    linea_origen = self._linea_existente(dto)
                    producto_id = linea_origen.producto_id
                    descripcion_nueva = linea_origen.descripcion
                linea = self._pedidos.agregar_linea(
                    dto.id_pedido,
                    CrearLineaDTO(
                        descripcion_nueva=descripcion_nueva,
                        producto_id=producto_id,
                        proveedor_id=dto.proveedor_id,
                        proveedor_texto=dto.proveedor_texto,
                        indicaciones_compra=dto.observacion,
                        cantidad=dto.cantidad,
                    ),
                )
                cantidad_final = dto.cantidad
                cantidad_adicional = None
            elif dto.tipo == TipoItemCotizacion.AUMENTO_CANTIDAD.value:
                linea = self._linea_existente(dto)
                self._validar_unidad_y_proveedor(linea, dto)
                cantidad_final = (linea.cantidad or Decimal("0")) + dto.cantidad
                cantidad_adicional = dto.cantidad
            else:
                raise OperacionNoPermitidaError(
                    "El registro manual permite un producto nuevo o un aumento de cantidad."
                )

            solicitud = self._cotizaciones.crear_solicitud(
                CrearSolicitudCotizacionDTO(id_pedido=dto.id_pedido)
            )
            item = self._cotizaciones.registrar_item(
                RegistrarItemCotizacionDTO(
                    id_linea=linea.id_linea,
                    tipo=dto.tipo,
                    id_solicitud=solicitud.id_solicitud,
                    cantidad_adicional=cantidad_adicional,
                )
            )
            self._cotizaciones.registrar_respuesta_manual(
                [
                    RegistrarRespuestaItemDTO(
                        id_item=item.id_item,
                        precio_unitario_rmb=dto.precio_unitario_rmb,
                        proveedor_id=dto.proveedor_id,
                        proveedor_texto=dto.proveedor_texto,
                    )
                ]
            )
            self._cotizaciones.decidir_item(
                DecidirItemDTO(
                    id_item=item.id_item,
                    aprobar=True,
                    cantidad_final=cantidad_final,
                    unidad=dto.unidad,
                    precio_unitario_rmb=dto.precio_unitario_rmb,
                    proveedor_id=dto.proveedor_id,
                    proveedor_texto=dto.proveedor_texto,
                    observacion=dto.observacion,
                ),
                usuario_id=usuario_id,
            )
            return self._cotizaciones.cerrar_solicitud(
                solicitud.id_solicitud, usuario_id
            )

    def _linea_existente(self, dto: RegistrarCotizacionManualDTO):
        if dto.id_linea is None:
            raise LineaNoEncontradaError("Selecciona un producto existente del pedido.")
        detalle = self._pedidos.obtener_detalle(dto.id_pedido)
        linea = next(
            (
                candidata
                for candidata in detalle.lineas
                if candidata.id_linea == dto.id_linea
                and candidata.estado_linea == "activa"
                and candidata.estado_incorporacion == "aprobada"
            ),
            None,
        )
        if linea is None:
            raise LineaNoEncontradaError(
                "La línea seleccionada no pertenece al pedido o no está aprobada."
            )
        return linea

    @staticmethod
    def _validar_unidad_y_proveedor(linea, dto: RegistrarCotizacionManualDTO) -> None:
        """Un aumento solo fusiona unidades bajo las mismas condiciones."""
        if linea.precio_unitario_rmb != dto.precio_unitario_rmb:
            raise OperacionNoPermitidaError(
                "El precio es diferente. Regístralo como una compra con condiciones "
                "diferentes para conservar ambos costos."
            )
        unidad_actual = (linea.unidad_texto or "unidades").strip().casefold()
        if unidad_actual != dto.unidad.strip().casefold():
            raise OperacionNoPermitidaError(
                "La unidad es distinta. Regístralo como producto nuevo."
            )
        if linea.proveedor_id != dto.proveedor_id:
            raise OperacionNoPermitidaError(
                "El proveedor es distinto. Regístralo como producto nuevo."
            )
        texto_actual = (linea.proveedor_texto or "").strip().casefold()
        texto_nuevo = (dto.proveedor_texto or "").strip().casefold()
        if linea.proveedor_id is None and texto_actual != texto_nuevo:
            raise OperacionNoPermitidaError(
                "La referencia del proveedor es distinta. Regístralo como producto nuevo."
            )
