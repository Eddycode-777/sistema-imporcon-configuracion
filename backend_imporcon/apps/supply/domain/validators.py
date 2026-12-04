"""
Validadores del dominio — Módulo de Abastecimiento e Importaciones.

Funciones puras: reciben datos y devuelven `None` o lanzan un error del dominio. Sin
acceso a base de datos y sin Django.

La comprobación vive aquí y no en la capa de presentación por una razón concreta:
ocultar un botón en el frontend es una cortesía, no una protección. La ventana de 48
horas, el estado del pedido y la pertenencia de una línea se validan siempre en el
backend, porque el frontend se puede saltar.
"""

from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Optional

from apps.supply.domain.constants import (
    VENTANA_48H,
    DecisionRonda,
    EstadoItemCotizacion,
    EstadoPedido,
    EstadoSolicitud,
    EstadoTokenFormulario,
    TipoItemCotizacion,
)
from apps.supply.domain.entities import (
    ItemCotizacionEntidad,
    LineaPedidoEntidad,
    PedidoEntidad,
    SolicitudCotizacionEntidad,
)
from apps.supply.domain.exceptions import (
    CampoObligatorioError,
    CantidadInvalidaError,
    EstadoInvalidoError,
    ItemNoAprobableError,
    ItemSinCantidadAdicionalError,
    LineaNoModificableError,
    OperacionNoPermitidaError,
    PrecioInvalidoError,
    RevisionSinMotivoError,
    SolicitudNoEditableError,
    TokenInvalidoError,
    TransicionInvalidaError,
    Ventana48hVencidaError,
)


# ─── Transiciones de estado ───────────────────────────────────────────────────

#: Transiciones permitidas de `pedido`.
#:
#: `en_preparacion → en_gestion_con_agente` ocurre por el paso a gestión con el
#: agente. `en_gestion_con_agente → confirmado` SOLO por confirmar el Excel de
#: cierre, que es la razón de que `confirmado` sea una transición tan difícil de
#: alcanzar: es la garantía de que el pedido refleja lo facturado.
TRANSICIONES_PEDIDO = {
    EstadoPedido.EN_PREPARACION: {EstadoPedido.EN_GESTION_CON_AGENTE, EstadoPedido.CANCELADO},
    EstadoPedido.EN_GESTION_CON_AGENTE: {EstadoPedido.CONFIRMADO, EstadoPedido.CANCELADO},
    EstadoPedido.CONFIRMADO: set(),
    EstadoPedido.CANCELADO: set(),
}


def validar_transicion_pedido(estado_actual: EstadoPedido, estado_nuevo: EstadoPedido) -> None:
    """Valida que la transición esté permitida."""
    permitidos = TRANSICIONES_PEDIDO.get(estado_actual, set())
    if estado_nuevo not in permitidos:
        raise TransicionInvalidaError(
            "No se puede pasar un pedido de '%s' a '%s'."
            % (estado_actual.value, estado_nuevo.value)
        )


def validar_cancelacion(pedido: PedidoEntidad) -> None:
    """
    Solo se cancela en `en_preparacion` o `en_gestion_con_agente`.

    No hay condición relacionada con pagos a propósito. El pago vive en otro
    documento de alcance, y atar la cancelación a un saldo haría que un pedido con
    anticipo quedara atrapado sin salida, que es peor que dejarlo registrado como
    cancelado con dinero movements que la dueña puede conciliar en otro lado.
    """
    if pedido.estado not in (EstadoPedido.EN_PREPARACION, EstadoPedido.EN_GESTION_CON_AGENTE):
        raise OperacionNoPermitidaError(
            "Un pedido '%s' ya no se puede cancelar." % pedido.estado.value
        )


# ─── Ventana de 48 horas ──────────────────────────────────────────────────────

def calcular_fecha_limite_modificacion(fecha_paso_gestion: datetime) -> datetime:
    """`fecha_limite_modificacion` = `fecha_paso_gestion` + 48 horas."""
    return fecha_paso_gestion + VENTANA_48H


def validar_ventana_48h(fecha_limite_modificacion: Optional[datetime], ahora: datetime) -> None:
    """
    Valida que la ventana de 48 horas siga abierta.

    Si el pedido nunca pasó por gestión con el agente no hay ventana, y eso es un
    error distinto de "la ventana ya venció": en el primer caso no se debería haber
    solicitado la operación; en el segundo la dueña llegó tarde.
    """
    if fecha_limite_modificacion is None:
        raise Ventana48hVencidaError(
            "El pedido no tiene ventana de 48 horas activa porque todavía no pasó "
            "a gestión con el agente."
        )
    if ahora > fecha_limite_modificacion:
        raise Ventana48hVencidaError(
            "La ventana de 48 horas venció el %s."
            % fecha_limite_modificacion.strftime("%d/%m/%Y %H:%M")
        )


def validar_anulacion_linea(pedido: PedidoEntidad, linea: LineaPedidoEntidad, ahora: datetime) -> None:
    """
    Reglas para anular una línea del pedido.

    Tres condiciones, todas necesarias:

      1. El pedido tiene que estar en `en_gestion_con_agente`. En `en_preparacion`
         las líneas se quitan directamente, sin marcar como anuladas: el registro del
         armado provisional no necesita historia.
      2. La ventana de 48 horas tiene que estar abierta.
      3. Solo aplica al armado original. Una línea agregada después se quita por la
         vía de cotización, no por anulación: se creó precisamente para cambiar el
         pedido, así que anularla por la ventana de 48 horas contradiría su razón
         de ser.
    """
    if not pedido.esta_en_gestion():
        raise OperacionNoPermitidaError(
            "Solo se anulan líneas con el pedido en gestión con el agente."
        )

    if linea.agregada_post_gestion:
        raise OperacionNoPermitidaError(
            "Esta línea se agregó después de pasar a gestión con el agente, así que "
            "no se anula por la ventana de 48 horas."
        )

    validar_ventana_48h(pedido.fecha_limite_modificacion, ahora)


# ─── Edición de líneas ────────────────────────────────────────────────────────

def validar_edicion_directa_linea(pedido: PedidoEntidad, linea: LineaPedidoEntidad) -> None:
    """
    La edición directa de una línea solo existe en `en_preparacion`.

    Fuera de ese estado la única vía para cambiar precio o cantidad es la
    cotización. Ni dentro de las 48 horas: la ventana de 48 horas es exclusivamente
    para anular, y mezclar las dos cosas haría que "cambiar un precio" fuera una
    operación silenciosa en vez de un ítem que la dueña ve y aprueba.
    """
    if not pedido.esta_en_preparacion():
        raise LineaNoModificableError(
            "Con el pedido en '%s' los cambios de precio o cantidad se hacen por "
            "cotización, no editando la línea." % pedido.estado.value
        )


def validar_eliminacion_linea(pedido: PedidoEntidad, linea: LineaPedidoEntidad) -> None:
    """Quitar una línea del armado provisional. Solo en `en_preparacion`."""
    if not pedido.esta_en_preparacion():
        raise LineaNoModificableError(
            "Con el pedido en '%s' las líneas no se eliminan, se anulan."
            % pedido.estado.value
        )


# ─── Cotización ───────────────────────────────────────────────────────────────

def validar_item_a_aprobar(item: ItemCotizacionEntidad) -> None:
    """Solo un ítem pendiente se decide."""
    if item.estado_item != EstadoItemCotizacion.PENDIENTE:
        raise ItemNoAprobableError(
            "Este ítem ya está '%s'." % item.estado_item.value
        )


def validar_ronda_para_decidir(ronda_decision: DecisionRonda) -> None:
    """La ronda que se decide tiene que ser la última del ítem."""
    if ronda_decision not in (DecisionRonda.APROBADO, DecisionRonda.RECHAZADO):
        raise ItemNoAprobableError("La decisión debe ser 'aprobado' o 'rechazado'.")


def validar_item_para_cotizar(item: ItemCotizacionEntidad) -> None:
    """
    Valida lo específico de cada tipo de cotización.

    `aumento_cantidad` exige cantidad adicional porque sin ella el agente no
    entiende qué producir de más. Los demás tipos no la necesitan y rechazarla
    sobrante dejaría datos basura en la tabla.
    """
    if item.tipo == TipoItemCotizacion.AUMENTO_CANTIDAD:
        if item.cantidad_adicional is None:
            raise ItemSinCantidadAdicionalError()
        validar_cantidad(item.cantidad_adicional)


def validar_solicitud_editable(solicitud: SolicitudCotizacionEntidad) -> None:
    """Una solicitud cerrada no admite cambios."""
    if solicitud.esta_cerrada():
        raise SolicitudNoEditableError(
            "La solicitud está cerrada. Ábrela de nuevo para modificarla."
        )


def validar_creacion_item(pedido: PedidoEntidad, solicitud: Optional[SolicitudCotizacionEntidad]) -> None:
    """
    Requisitos para pedir una cotización.

    Tiene que haber un pedido en `en_gestion_con_agente`. En `en_preparacion` no
    tiene sentido: aún no se conoce el precio real, que es justo lo que la
    cotización obtiene.

    Y `confirmado` o `cancelado` cierran el ciclo: desde ahí el pedido ya refleja lo
    facturado, y cotizar algo nuevo significaría renegociar con el contenedor ya
    embarcado.
    """
    if not pedido.esta_en_gestion():
        raise OperacionNoPermitidaError(
            "Las cotizaciones se piden con el pedido en gestión con el agente."
        )


# ─── Token del formulario público ─────────────────────────────────────────────

def validar_token_envio(estado_token: EstadoTokenFormulario, fecha_expiracion: Optional[datetime], ahora: datetime) -> None:
    """
    Valida que el token del formulario sirva ahora.

    Tres motivos de rechazo, todos con el mismo error y el mismo 404. Distinguirlos
    en el mensaje no aporta nada al agente —de todas formas no puede hacer nada— y
    sí revela información sobre el estado de la solicitud.
    """
    if estado_token == EstadoTokenFormulario.USADO:
        raise TokenInvalidoError("Este enlace ya se usó.")
    if estado_token == EstadoTokenFormulario.EXPIRADO:
        raise TokenInvalidoError("Este enlace expiró.")
    if fecha_expiracion is not None and ahora >= fecha_expiracion:
        raise TokenInvalidoError("Este enlace expiró.")


# ─── Validación de datos ──────────────────────────────────────────────────────

def validar_cantidad(cantidad) -> None:
    """La cantidad debe ser un número mayor que cero."""
    try:
        valor = Decimal(str(cantidad))
    except (InvalidOperation, ValueError, TypeError):
        raise CantidadInvalidaError()
    if valor <= 0:
        raise CantidadInvalidaError()


def validar_precio(precio, permitir_cero: bool = True) -> None:
    """
    El precio debe ser un número no negativo.

    `permitir_cero` distingue los dos casos: un precio de cotización de cero puede
    significar "sin costo" (muestras), pero una cantidad de cero siempre es un error
    de captura.
    """
    try:
        valor = Decimal(str(precio))
    except (InvalidOperation, ValueError, TypeError):
        raise PrecioInvalidoError()
    if valor < 0:
        raise PrecioInvalidoError()
    if valor == 0 and not permitir_cero:
        raise PrecioInvalidoError()


def validar_descripcion_linea(producto_id: Optional[int], descripcion: Optional[str]) -> None:
    """
    Una línea tiene que ser identificable.

    O un `producto_id` del catálogo, o una descripción. Nunca ambas vacías: una línea
    sin producto ni descripción es un renglón en blanco que nadie sabrá qué es ni al
    importar el Excel ni al consultarlo dentro de seis meses.
    """
    if producto_id is None and not (descripcion or "").strip():
        raise CampoObligatorioError(
            "producto o una descripción de lo que se necesita"
        )


def validar_motivo_revision(requiere_revision: bool, motivo: Optional[str]) -> None:
    """
    Marcar una línea para revisión exige decir qué hay que revisar.

    El motivo obligatorio evita la marca de revisión decorativa, que es la que
    aparece en todos los pedidos y por eso nadie lee.
    """
    if requiere_revision and not (motivo or "").strip():
        raise RevisionSinMotivoError()


# ─── Transiciones de solicitud ────────────────────────────────────────────────

TRANSICIONES_SOLICITUD = {
    EstadoSolicitud.BORRADOR: {EstadoSolicitud.ENVIADA, EstadoSolicitud.CERRADA},
    EstadoSolicitud.ENVIADA: {EstadoSolicitud.COTIZADA, EstadoSolicitud.CERRADA},
    EstadoSolicitud.COTIZADA: {EstadoSolicitud.CERRADA},
    EstadoSolicitud.CERRADA: set(),
}


def validar_transicion_solicitud(estado_actual: EstadoSolicitud, estado_nuevo: EstadoSolicitud) -> None:
    """Valida que la transición de la solicitud esté permitida."""
    permitidos = TRANSICIONES_SOLICITUD.get(estado_actual, set())
    if estado_nuevo not in permitidos:
        raise TransicionInvalidaError(
            "No se puede pasar una solicitud de '%s' a '%s'."
            % (estado_actual.value, estado_nuevo.value)
        )
