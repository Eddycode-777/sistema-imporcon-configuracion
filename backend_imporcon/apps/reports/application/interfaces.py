from abc import ABC, abstractmethod
from datetime import date


class IRepositorioReportes(ABC):
    @abstractmethod
    def ventas(self, filtros) -> dict: ...

    @abstractmethod
    def inventario_existencias(self, filtros) -> dict: ...

    @abstractmethod
    def inventario_movimientos(self, filtros) -> dict: ...

    @abstractmethod
    def cuentas_por_cobrar(self, filtros, hoy: date) -> dict: ...

    @abstractmethod
    def abastecimiento(self, filtros) -> dict: ...


class IRelojReportes(ABC):
    @abstractmethod
    def hoy(self) -> date: ...


class IGeneradorDocumentosReportes(ABC):
    @abstractmethod
    def generar(self, tipo: str, formato: str, datos: dict) -> bytes: ...
