"""
Módulo de constantes del dominio de seguridad.

Define los enumerados del negocio utilizados en todo el módulo de seguridad.
Esta capa es pura Python: no importa Django ni ninguna librería externa.

Principio SOLID aplicado:
    - Single Responsibility: cada Enum agrupa constantes de una sola categoría.
    - Open/Closed: nuevos valores se agregan como nuevos miembros del Enum,
      sin modificar el código que ya los consume.
"""

from enum import Enum


class EstadoUsuario(str, Enum):
    """Estados posibles de una cuenta de usuario en el sistema."""
    ACTIVO = "ACTIVO"
    INACTIVO = "INACTIVO"
    BLOQUEADO = "BLOQUEADO"


class NombreRol(str, Enum):
    """Roles fijos del sistema. No se permiten roles personalizados."""
    ADMINISTRADOR = "ADMINISTRADOR"
    ENCARGADO = "ENCARGADO"
    AUXILIAR = "AUXILIAR"


class TipoOTP(str, Enum):
    """
    Propósito del código OTP generado.
    El mismo mecanismo (6 dígitos, 10 min, máx. 5 intentos) aplica a todos,
    pero el tipo determina qué acción se habilita al validarlo.
    """
    LOGIN = "LOGIN"
    RECUPERACION = "RECUPERACION"
    ACTIVACION = "ACTIVACION"
    CAMBIO_EMAIL = "CAMBIO_EMAIL"


class EstadoToken(str, Enum):
    """Estado del refresh token de sesión."""
    ACTIVO = "ACTIVO"
    REVOCADO = "REVOCADO"
    EXPIRADO = "EXPIRADO"


class TipoPermiso(str, Enum):
    """Nivel de acceso de un permiso sobre un recurso/módulo."""
    LECTURA = "LECTURA"
    ESCRITURA = "ESCRITURA"
    ADMIN = "ADMIN"


class TipoEvento(str, Enum):
    """
    Tipos de eventos registrados en la auditoría de acceso.
    Cubre todos los eventos críticos definidos en el spec v3.
    """
    LOGIN = "LOGIN"
    LOGOUT = "LOGOUT"
    BLOQUEO = "BLOQUEO"
    CAMBIO_PASSWORD = "CAMBIO_PASSWORD"
    CAMBIO_ESTADO = "CAMBIO_ESTADO"
    CAMBIO_EMAIL = "CAMBIO_EMAIL"
    BOTON_PANICO = "BOTON_PANICO"
    ACTIVACION_CUENTA = "ACTIVACION_CUENTA"
    REENVIO_INVITACION = "REENVIO_INVITACION"
    CREACION_USUARIO = "CREACION_USUARIO"
    ACTUALIZACION_USUARIO = "ACTUALIZACION_USUARIO"
    ACTUALIZACION_POLITICA = "ACTUALIZACION_POLITICA"
    REVOCACION_SESION = "REVOCACION_SESION"
    OTP_GENERADO = "OTP_GENERADO"
    OTP_VALIDADO = "OTP_VALIDADO"
    OTP_FALLIDO = "OTP_FALLIDO"
    RECUPERACION_PASSWORD = "RECUPERACION_PASSWORD"
    CREACION_CLIENTE = "CREACION_CLIENTE"
    ACTUALIZACION_CLIENTE = "ACTUALIZACION_CLIENTE"
    CREDITO_CLIENTE = "CREDITO_CLIENTE"
    ESTADO_CLIENTE = "ESTADO_CLIENTE"
    DESCUENTO_CLIENTE = "DESCUENTO_CLIENTE"
    CAMBIO_ROL = "CAMBIO_ROL"
    MODIFICACION_PERMISOS = "MODIFICACION_PERMISOS"
    PRODUCTO_CREADO = "PRODUCTO_CREADO"
    PRODUCTO_MODIFICADO = "PRODUCTO_MODIFICADO"
    PRODUCTO_DESACTIVADO = "PRODUCTO_DESACTIVADO"
    RECEPCION_REGISTRADA = "RECEPCION_REGISTRADA"
    RECEPCION_CORREGIDA = "RECEPCION_CORREGIDA"
    INVENTARIO_AJUSTADO = "INVENTARIO_AJUSTADO"
    INVENTARIO_PERDIDA = "INVENTARIO_PERDIDA"
    INVENTARIO_RECUPERACION = "INVENTARIO_RECUPERACION"
    INVENTARIO_CORRECCION = "INVENTARIO_CORRECCION"
    VENTA_CONFIRMADA = "VENTA_CONFIRMADA"
    VENTA_ANULADA = "VENTA_ANULADA"
    COBRO_REGISTRADO = "COBRO_REGISTRADO"
    COBRO_ANULADO = "COBRO_ANULADO"


class SeveridadEvento(str, Enum):
    """Nivel de criticidad del evento de auditoría."""
    BAJA = "BAJA"
    MEDIA = "MEDIA"
    ALTA = "ALTA"


class ResultadoEvento(str, Enum):
    """Resultado de la operación registrada en auditoría."""
    EXITO = "EXITO"
    FALLA = "FALLA"


class AlgoritmoHash(str, Enum):
    """Algoritmos de hash de contraseña soportados."""
    ARGON2 = "argon2"
    PBKDF2_SHA256 = "pbkdf2_sha256"
