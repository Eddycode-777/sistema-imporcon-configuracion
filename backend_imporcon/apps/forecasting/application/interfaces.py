from abc import ABC, abstractmethod
from datetime import date
from pathlib import Path

from apps.forecasting.domain.entities import DatasetDemanda
from apps.forecasting.domain.entities import (
    ConfiguracionModeloPredictivo,
    EntradaModeloPredictivo,
    PrediccionModeloPredictivo,
)


class IRepositorioFamiliasPredictivas(ABC):
    @abstractmethod
    def listar(self, solo_activas: bool = True): ...

    @abstractmethod
    def obtener(self, familia_id: int): ...


class IRepositorioDatosPlanificacionCompra(ABC):
    @abstractmethod
    def consultar(
        self,
        familias: tuple[str, ...],
        fecha_inicio_cobertura: date,
        semanas_cobertura: int,
    ): ...


class IRepositorioPlanificacionesCompra(ABC):
    @abstractmethod
    def guardar(
        self,
        resultado,
        escenario: str,
        usuario_id: int,
        trazabilidad: dict | None = None,
    ): ...

    @abstractmethod
    def listar(self, limite: int = 50): ...

    @abstractmethod
    def obtener(self, planificacion_id: int): ...


class ICreadorBorradorPedido(ABC):
    @abstractmethod
    def crear(
        self,
        planificacion_id: int,
        agente_compra_id: int,
        clave_idempotencia: str,
        usuario_id: int,
    ): ...


class IFuenteDatasetDemanda(ABC):
    @abstractmethod
    def generar(self, desde: date, hasta: date, semilla: int) -> DatasetDemanda: ...


class IExportadorDatasetDemanda(ABC):
    @abstractmethod
    def exportar(
        self,
        dataset: DatasetDemanda,
        demanda_semanal: list[dict],
        resumen_series: list[dict],
        directorio: Path,
        metadatos: dict,
    ) -> list[Path]: ...


class IRepositorioModelosPredictivos(ABC):
    @abstractmethod
    def listar_configuraciones(self) -> tuple[ConfiguracionModeloPredictivo, ...]: ...

    @abstractmethod
    def obtener_configuracion(self, familia: str) -> ConfiguracionModeloPredictivo: ...

    @abstractmethod
    def obtener_trazabilidad(self, familias: tuple[str, ...]) -> dict: ...

    @abstractmethod
    def predecir(
        self,
        configuracion: ConfiguracionModeloPredictivo,
        entradas: tuple[EntradaModeloPredictivo, ...],
    ) -> tuple[PrediccionModeloPredictivo, ...]: ...


class ICalendarioPredictivo(ABC):
    @abstractmethod
    def construir(
        self,
        fecha_desde: date,
        semanas: int,
        regresores: tuple[str, ...],
    ) -> tuple[EntradaModeloPredictivo, ...]: ...
