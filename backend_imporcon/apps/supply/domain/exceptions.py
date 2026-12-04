"""
Errores del dominio — Módulo de Abastecimiento e Importaciones.

Cada error lleva el código HTTP que le corresponde a la respuesta. La razón es que
el frontend necesita distinguir "esto ya no se puede" (409) de "esto está mal escrito"
(422) para decidir qué mensaje mostrar, y adivinarlo por el texto del mensaje sería
frágil.

`ErrorAbastecimiento` es la única base. Los errores de Django o DRF no se lanzan
desde aquí.
"""


class ErrorAbastecimiento(Exception):
    """Base de todos los errores del módulo."""

    codigo_http = 400
    mensaje_defecto = "Error en el módulo de abastecimiento."

    def __init__(self, mensaje: str = None):
        self.mensaje = mensaje or self.mensaje_defecto
        super().__init__(self.mensaje)


# ─── Entidades base ───────────────────────────────────────────────────────────

class EntidadNoEncontradaError(ErrorAbastecimiento):
    """La entidad solicitada no existe."""

    codigo_http = 404
    mensaje_defecto = "El registro solicitado no existe."


class AgenteNoEncontradoError(EntidadNoEncontradaError):
    """El agente de compra no existe."""

    mensaje_defecto = "El agente de compra no existe."


class ProveedorNoEncontradoError(EntidadNoEncontradaError):
    """El proveedor no existe."""

    mensaje_defecto = "El proveedor no existe."


class PedidoNoEncontradoError(EntidadNoEncontradaError):
    """El pedido no existe."""

    mensaje_defecto = "El pedido no existe."


class LineaNoEncontradaError(EntidadNoEncontradaError):
    """La línea de pedido no existe."""

    mensaje_defecto = "La línea del pedido no existe."


class SolicitudNoEncontradaError(EntidadNoEncontradaError):
    """La solicitud de cotización no existe."""

    mensaje_defecto = "La solicitud de cotización no existe."


class ItemCotizacionNoEncontradoError(EntidadNoEncontradaError):
    """El ítem de cotización no existe."""

    mensaje_defecto = "El ítem de cotización no existe."


class RondaCotizacionNoEncontradaError(EntidadNoEncontradaError):
    """La ronda de cotización no existe."""

    mensaje_defecto = "La ronda de cotización no existe."


class SesionImportacionNoEncontradaError(EntidadNoEncontradaError):
    """La sesión temporal de importación no existe."""

    mensaje_defecto = "La sesión de importación no existe."


# ─── Transiciones de estado ───────────────────────────────────────────────────

class TransicionInvalidaError(ErrorAbastecimiento):
    """La transición de estado solicitada no está permitida."""

    codigo_http = 409
    mensaje_defecto = "El cambio de estado no está permitido en esta situación."


class EstadoInvalidoError(ErrorAbastecimiento):
    """El estado indicado no pertenece a la enumeración del dominio."""

    codigo_http = 422
    mensaje_defecto = "El estado indicado no es válido."


class OperacionNoPermitidaError(ErrorAbastecimiento):
    """
    La operación no corresponde al estado actual.

    Un 409 y no un 403: el usuario sí tiene permiso, lo que no puede es hacer esto
    aquí y ahora. El frontend usa esta diferencia para mostrar "terminá de confirmar
    el Excel" en lugar de un error de permisos que confundiría.
    """

    codigo_http = 409
    mensaje_defecto = "Esta operación no está disponible en el estado actual."


# ─── Ventana de 48 horas ──────────────────────────────────────────────────────

class Ventana48hVencidaError(ErrorAbastecimiento):
    """
    Se intentó anular una línea del armado original fuera de las 48 horas.

    Un 409 porque el plazo es una cuestión de estado del pedido, no de permisos: el
    usuario puede anular otras líneas ahora mismo.
    """

    codigo_http = 409
    mensaje_defecto = "Venció la ventana de 48 horas para anular líneas del armado original."


# ─── Cotización ───────────────────────────────────────────────────────────────

class ItemNoAprobableError(ErrorAbastecimiento):
    """
    Se intentó aprobar o rechazar un ítem que no está pendiente.

    El caso real es volver a decidir algo ya decidido: la interfaz debería haberlo
    bloqueado, y si llegó aquí es que algo se desincronizó.
    """

    codigo_http = 409
    mensaje_defecto = "El ítem de cotización ya fue decidido."


class SolicitudNoEditableError(ErrorAbastecimiento):
    """La solicitud de cotización está cerrada y no admite cambios."""

    codigo_http = 409
    mensaje_defecto = "La solicitud de cotización está cerrada."


class TokenInvalidoError(ErrorAbastecimiento):
    """
    El token del formulario público no sirve: ya se usó, expiró o la solicitud se
    canceló.

    Un 404 y no un 401. No hay sesión ni la habrá — el agente no se autentica — así
    que un 401 sugeriría que le falta algo que nunca va a tener. Con 404 el mensaje
    puede ser honesto: "este enlace ya no funciona".
    """

    codigo_http = 404
    mensaje_defecto = "Este enlace de cotización ya no es válido."


class ItemSinCantidadAdicionalError(ErrorAbastecimiento):
    """Un ítem de `aumento_cantidad` se envió sin cantidad adicional."""

    codigo_http = 422
    mensaje_defecto = "Debe indicar la cantidad adicional para este tipo de cotización."


# ─── Validación de datos ──────────────────────────────────────────────────────

class CampoObligatorioError(ErrorAbastecimiento):
    """Falta un campo que la operación necesita."""

    codigo_http = 422
    mensaje_defecto = "Falta un campo obligatorio."

    def __init__(self, campo: str = None):
        self.campo = campo
        mensaje = "Falta el campo '%s'." % campo if campo else self.mensaje_defecto
        super().__init__(mensaje)


class CantidadInvalidaError(ErrorAbastecimiento):
    """La cantidad es cero, negativa o no numérica."""

    codigo_http = 422
    mensaje_defecto = "La cantidad debe ser un número mayor que cero."


class PrecioInvalidoError(ErrorAbastecimiento):
    """El precio es negativo o no numérico."""

    codigo_http = 422
    mensaje_defecto = "El precio debe ser un número mayor o igual a cero."


class LineaNoModificableError(ErrorAbastecimiento):
    """
    Se intentó editar directamente una línea con el pedido fuera de
    `en_preparacion`.

    La excepción son las tres operaciones de cotización, que no editan la línea
    directamente: crean un ítem y esperan aprobación.
    """

    codigo_http = 409
    mensaje_defecto = (
        "Las líneas solo se editan directamente mientras el pedido esté en "
        "preparación."
    )


class RevisionSinMotivoError(ErrorAbastecimiento):
    """
    Se marcó una línea para revisión sin explicar qué hay que revisar.

    El motivo es obligatorio a propósito: una marca de revisión sin explicación es
    un aviso que nadie sabe cómo atender.
    """

    codigo_http = 422
    mensaje_defecto = "Debe indicar qué se debe revisar en la línea."
