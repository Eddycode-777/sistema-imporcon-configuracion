from dataclasses import dataclass


@dataclass
class FilaMovimientoDTO:
    presentacion_id: int
    cantidad: int


@dataclass
class AperturaDTO:
    producto_id: int
    filas: list[FilaMovimientoDTO]
    confirma_cero: bool
    clave_idempotencia: str
    usuario_id: int


@dataclass
class IngresoRecepcionDTO:
    producto_id: int
    filas: list[FilaMovimientoDTO]
    referencia_origen: str
    clave_idempotencia: str
    usuario_id: int


@dataclass
class FilaSalidaDTO:
    producto_id: int
    presentacion_id: int
    cantidad: int


@dataclass
class SalidaVentaDTO:
    filas: list[FilaSalidaDTO]
    referencia_origen: str
    clave_idempotencia: str
    usuario_id: int


@dataclass
class UbicacionDTO:
    tipo: str
    numero: int
    referencia: str = ""
    padre_id: int | None = None


@dataclass
class CasoInventarioDTO:
    producto_id: int
    motivo: str
    explicacion: str
    usuario_id: int
    presentacion_id: int | None = None
    cantidad: int | None = None
    fotografia: object | None = None
    clave_idempotencia: str = ""


@dataclass
class AccionCasoDTO:
    caso_id: int
    presentacion_id: int
    cantidad: int
    explicacion: str
    clave_idempotencia: str
    usuario_id: int
    fotografia: object | None = None
    direccion: str | None = None
    accion_corregida_id: int | None = None


@dataclass
class FilaCorreccionDTO:
    producto_id: int
    presentacion_id: int
    cantidad: int
    direccion: str


@dataclass
class CorreccionInventarioDTO:
    operacion_origen_id: int
    filas: list[FilaCorreccionDTO]
    explicacion: str
    clave_idempotencia: str
    usuario_id: int
    fotografia: object | None = None


@dataclass
class AumentoInventarioDTO:
    producto_id: int
    presentacion_id: int
    cantidad: int
    explicacion: str
    clave_idempotencia: str
    usuario_id: int

