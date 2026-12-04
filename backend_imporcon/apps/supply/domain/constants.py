"""
Constantes del dominio — Módulo de Abastecimiento e Importaciones.

Toda enumeración del módulo vive aquí. Las capas de arriba (application,
infrastructure, presentation) referencian estos enums; ninguno define los suyos.

Fuera de este archivo no se escribe un string de estado. Si un estado nuevo aparece
en una pantalla, primero se agrega aquí como `Enum` y después se usa.
"""

from datetime import timedelta
from enum import Enum


# ─── Ciclo de vida del pedido ─────────────────────────────────────────────────

class EstadoPedido(str, Enum):
    """
    Los únicos cuatro estados del pedido.

        en_preparacion ──► en_gestion_con_agente ──► confirmado
             │                      │
             └──────────────────────┴──────────────► cancelado

    `confirmado` SOLO se alcanza al confirmar la importación del Excel de cierre. No
    existe forma de llegar a `confirmado` por otro camino: no hay un botón de
    "confirmar pedido", y esa es la garantía de que el pedido refleja lo que el
    proveedor realmente facturó.

    `cancelado` es final. No hay reversión, ni siquiera desde `confirmado`.
    """

    EN_PREPARACION = "en_preparacion"
    EN_GESTION_CON_AGENTE = "en_gestion_con_agente"
    CONFIRMADO = "confirmado"
    CANCELADO = "cancelado"


class OrigenPedido(str, Enum):
    """Identifica cómo nació el pedido sin alterar su ciclo de estados."""

    MANUAL = "manual"
    PLANIFICACION_PREDICTIVA = "planificacion_predictiva"


class EstadoSolicitud(str, Enum):
    """
    Ciclo de una solicitud de cotización al agente.

        borrador ──► enviada ──► cotizada ──► cerrada

    `borrador` existe para que la dueña agrupe ítems y luego envíe. `cerrada` es
    manual: una solicitud queda `cotizada` cuando el agente responde, y pasa a
    `cerrada` cuando la dueña deja de trabajar en ella.
    """

    BORRADOR = "borrador"
    ENVIADA = "enviada"
    COTIZADA = "cotizada"
    CERRADA = "cerrada"


class EstadoItemCotizacion(str, Enum):
    """
    Decisión de la dueña sobre UN ítem.

    La decisión es por ítem y nunca en bloque: el agente suele responder bien a ocho
    ítems y mal a dos, y aprobar todo junto convertiría un error en un pedido entero
    equivocado.
    """

    PENDIENTE = "pendiente"
    APROBADO = "aprobado"
    RECHAZADO = "rechazado"


class EstadoIncorporacionLinea(str, Enum):
    """Situación de una línea agregada mientras el pedido está en gestión."""

    APROBADA = "aprobada"
    PENDIENTE = "pendiente"
    RECHAZADA = "rechazada"


class EstadoConfirmacionCotizacion(str, Enum):
    """Estado de comunicación de una confirmación dirigida al agente."""

    GENERADA = "generada"
    ENVIADA = "enviada"


class DecisionRonda(str, Enum):
    """Decisión sobre una ronda de cotización concreta."""

    PENDIENTE = "pendiente"
    APROBADO = "aprobado"
    RECHAZADO = "rechazado"


class DisponibilidadCotizacion(str, Enum):
    """Disponibilidad informada por el agente para un producto cotizado."""

    DISPONIBLE = "disponible"
    AGOTADO = "agotado"
    NO_ENCONTRADO = "no_encontrado"


class ViaRespuestaCotizacion(str, Enum):
    """
    Cómo llegó la respuesta del agente.

    `formulario`  → el agente llenó el formulario público con el token.
    `manual`      → la dueña transcribe lo que el agente le dijo por WeChat.
    `manual_directa` → el paso a gestión con el agente (registro masivo en China).
    """

    FORMULARIO = "formulario"
    MANUAL = "manual"
    MANUAL_DIRECTA = "manual_directa"


class TipoItemCotizacion(str, Enum):
    """
    Por qué se cotiza un ítem.

    Los tres primeros son los procedimientos que la dueña puede pedir en cualquier
    momento del estado `en_gestion_con_agente`. `registro_directo` es distinto: lo
    genera el propio paso a gestión con el agente y nace ya `aprobado`, porque en
    ese momento el precio ya se cerró en persona y no hay nada que consultar.
    """

    NUEVO_PRODUCTO = "nuevo_producto"
    AUMENTO_CANTIDAD = "aumento_cantidad"
    RECOTIZACION = "recotizacion"
    REGISTRO_DIRECTO = "registro_directo"


class MetodoEnvio(str, Enum):
    """Cómo se mandó la solicitud al agente."""

    EMAIL = "email"
    LINK_MANUAL = "link_manual"


class EstadoTokenFormulario(str, Enum):
    """
    Ciclo de vida del token de un solo uso.

        activo ──► usado     (el agente abrió el formulario y envió)
              └──► expirado  (pasaron las horas, o la dueña canceló)
    """

    ACTIVO = "activo"
    USADO = "usado"
    EXPIRADO = "expirado"


class OrigenCambio(str, Enum):
    """
    Qué mechanism habilitó un cambio sobre una línea del pedido.

    `ventana_48h`           → anulación del armado original dentro de las 48h.
    `cotizacion_posterior`  → producto nuevo, aumento o recotización.
    """

    VENTANA_48H = "ventana_48h"
    COTIZACION_POSTERIOR = "cotizacion_posterior"


# ─── Línea de pedido ──────────────────────────────────────────────────────────

class EstadoLinea(str, Enum):
    """
    Estado de una línea del pedido.

    `anulada` NUNCA se borra. Si se eliminara el registro no habría forma de saber
    qué se pidió, qué se anuló y por qué — y en una auditoría de aduana esa
    diferencia importa.
    """

    ACTIVA = "activa"
    ANULADA = "anulada"


class EstadoPlanificacionLinea(str, Enum):
    """Validación interna de un producto mientras se arma el pedido."""

    POR_REVISAR = "por_revisar"
    LISTO = "listo"


class EstadoCumplimiento(str, Enum):
    """
    Qué pasó con la mercadería de una línea concreta.

    NO es el estado del pedido. Se llena al importar el Excel y se actualiza en
    recepción: un pedido puede estar `confirmado` con líneas embarcadas, en bodega y
    no entregadas al mismo tiempo.
    """

    EMBARCADA = "embarcada"
    EN_BODEGA = "en_bodega"
    NO_ENTREGADA = "no_entregada"


class EtiquetaAvance(str, Enum):
    """
    Etiqueta informativa para ordenar el trabajo de la dueña.

    No dispara ninguna lógica. Existe porque la dueña maneja entre 6 y 12 pedidos en
    paralelo con meses de anticipación y necesita saber de un vistazo cuál tiene
    listo para el próximo viaje.
    """

    INICIADO = "iniciado"
    AVANZADO = "avanzado"
    LISTO_PARA_VIAJE = "listo_para_viaje"


class TipoFuenteExcel(str, Enum):
    COTIZACION_INTERNA = "cotizacion_interna"
    PACKING_LIST = "packing_list"
    INVOICE = "invoice"
    ESTADO = "estado"


class DecisionConciliacion(str, Enum):
    PENDIENTE = "pendiente"
    CONCILIADA = "conciliada"
    NO_CONCILIADA = "no_conciliada"


class EstadoRecepcion(str, Enum):
    PENDIENTE = "pendiente"
    EN_PROCESO = "en_proceso"
    FINALIZADA = "finalizada"


class TipoIncidencia(str, Enum):
    DANADO = "danado"
    FALTANTE = "faltante"


class EstadoResolucionIncidencia(str, Enum):
    PENDIENTE = "pendiente"
    RESUELTO = "resuelto"
    ASUMIDO_PERDIDA = "asumido_perdida"


class EstadoRegistroIncidencia(str, Enum):
    VIGENTE = "vigente"
    ANULADA = "anulada"


class AccionHistorialRecepcion(str, Enum):
    REGISTRO_CONTEO = "registro_conteo"
    CORRECCION_CONTEO = "correccion_conteo"
    REGISTRO_INCIDENCIA = "registro_incidencia"
    CORRECCION_INCIDENCIA = "correccion_incidencia"
    ACTUALIZACION_RESOLUCION_NOTA = "actualizacion_resolucion_nota"
    ANULACION_INCIDENCIA = "anulacion_incidencia"
    FINALIZACION = "finalizacion"
    REAPERTURA = "reapertura"


# ─── Ventana de 48 horas ──────────────────────────────────────────────────────

#: Plazo para anular líneas del armado original tras pasar a gestión con el agente.
VENTANA_48H = timedelta(hours=48)

#: Vigencia del token del formulario público del agente.
VIGENCIA_TOKEN_FORMULARIO = timedelta(hours=72)

#: Longitud del token de un solo uso, en caracteres.
LONGITUD_TOKEN = 43
