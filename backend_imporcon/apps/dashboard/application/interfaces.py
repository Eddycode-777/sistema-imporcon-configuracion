from abc import ABC, abstractmethod
from datetime import date, datetime


class IRepositorioDashboard(ABC):
    @abstractmethod
    def resumen_administrador(self, contexto: dict) -> dict:
        raise NotImplementedError


class IRelojDashboard(ABC):
    @abstractmethod
    def hoy(self) -> date:
        raise NotImplementedError

    @abstractmethod
    def ahora(self) -> datetime:
        raise NotImplementedError
