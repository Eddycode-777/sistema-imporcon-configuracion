from abc import ABC, abstractmethod
from contextlib import contextmanager


class IRepositorioClientes(ABC):
    @abstractmethod
    def listar(self, filtros): ...
    @abstractmethod
    def obtener(self, cliente_id): ...
    @abstractmethod
    def crear(self, entidad): ...
    @abstractmethod
    def actualizar(self, cliente_id, campos, usuario_id): ...
    @abstractmethod
    def existe_ci(self, ci_normalizada, excluir_id=None): ...
    @abstractmethod
    def coincidencias(self, texto, limite=8): ...
    @abstractmethod
    def metricas(self): ...
    @abstractmethod
    def obtener_descuentos(self): ...
    @abstractmethod
    def actualizar_descuentos(self, nuevo, fijo, version, usuario_id): ...


class IUnitOfWorkClientes(ABC):
    @abstractmethod
    @contextmanager
    def atomic(self):
        yield


class IAuditoriaClientes(ABC):
    @abstractmethod
    def registrar(self, tipo, usuario_id, ip_origen, detalle): ...

