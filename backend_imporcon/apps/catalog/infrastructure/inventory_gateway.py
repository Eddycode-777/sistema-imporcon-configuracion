"""Adaptador entre los contratos de Catálogo y los casos de uso de Inventario."""

from apps.catalog.application.interfaces import IInventarioCatalogo
from apps.inventory.application.dtos import (
    AperturaDTO,
    FilaMovimientoDTO,
    IngresoRecepcionDTO,
)


class AdaptadorInventarioCatalogo(IInventarioCatalogo):
    def __init__(self, servicio_inventario):
        self._servicio = servicio_inventario

    @staticmethod
    def _filas(filas):
        return [
            FilaMovimientoDTO(
                int(fila["presentacion_id"]),
                int(fila["cantidad"]),
            )
            for fila in filas
        ]

    def confirmar_apertura(self, producto_id, filas, confirmar_cero,
                           clave_idempotencia, usuario_id):
        return self._servicio.confirmar_apertura(
            AperturaDTO(
                producto_id,
                self._filas(filas),
                confirmar_cero,
                clave_idempotencia,
                usuario_id,
            )
        )

    def resumen(self, producto_id):
        return self._servicio.resumen(producto_id)

    def registrar_ingreso(self, producto_id, filas, referencia_origen,
                          clave_idempotencia, usuario_id):
        return self._servicio.registrar_ingreso(
            IngresoRecepcionDTO(
                producto_id,
                self._filas(filas),
                referencia_origen,
                clave_idempotencia,
                usuario_id,
            )
        )
