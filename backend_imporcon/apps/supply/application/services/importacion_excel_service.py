"""Casos de uso de importación sin dependencias de Django ni del ORM."""

from apps.supply.application.interfaces import IImportacionExcelGateway


class ImportacionExcelService:
    def __init__(self, gateway: IImportacionExcelGateway):
        self._gateway = gateway

    def analizar(self, archivo) -> dict:
        return self._gateway.analizar(archivo)

    def preparar(self, pedido_id: int, archivo, decisiones: dict,
                 encabezado: dict) -> dict:
        return self._gateway.preparar(pedido_id, archivo, decisiones, encabezado)

    def obtener(self, sesion_id) -> dict:
        return self._gateway.obtener(sesion_id)

    def conciliar(self, sesion_id, decisiones: list) -> dict:
        return self._gateway.conciliar(sesion_id, decisiones)

    def confirmar(self, sesion_id) -> dict:
        return self._gateway.confirmar(sesion_id)
