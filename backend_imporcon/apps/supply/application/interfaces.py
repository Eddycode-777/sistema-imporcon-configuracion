"""
Interfaces (contratos) de la capa Application — Abastecimiento e Importaciones.

Define los contratos abstractos que la capa Infrastructure debe implementar.
Los servicios de Application solo dependen de estas interfaces, nunca de las
implementaciones concretas. Eso es la Inyección de Dependencias: un servicio se
puede probar con un repositorio falso, sin base de datos.

Principio SOLID aplicado:
    - Dependency Inversion: los servicios dependen de abstracciones (estas
      interfaces), no de implementaciones concretas (repositorios, generadores).
    - Interface Segregation: cada interfaz es específica y pequeña. No hay un
      contrato gigante de "repositorio de supply" porque obligaría a las clases de
      prueba a implementar métodos que no usan.

Ninguna interfaz importa Django. Si aparece un `django.db` acá, se rompió la
dependencia.
"""

from abc import ABC, abstractmethod
from contextlib import AbstractContextManager
from datetime import date, datetime
from decimal import Decimal
from typing import Dict, List, Optional

from apps.supply.domain.entities import (
    AgenteCompraEntidad,
    DocumentoPdfPedidoEntidad,
    EnvioSolicitudCotizacionEntidad,
    HistorialCambioPedidoEntidad,
    ItemCotizacionEntidad,
    LineaPedidoEntidad,
    PedidoConLineasEntidad,
    PedidoEntidad,
    ProveedorEntidad,
    RondaCotizacionEntidad,
    SolicitudConItemsEntidad,
    SolicitudCotizacionEntidad,
)


# ─── Repositorios de catálogos ────────────────────────────────────────────────

class IRepositorioAgenteCompra(ABC):
    """Contrato de persistencia de agentes de compra."""

    @abstractmethod
    def crear(self, nombre: str, empresa: Optional[str] = None,
              telefono_wechat: Optional[str] = None,
              email: Optional[str] = None) -> AgenteCompraEntidad:
        pass

    @abstractmethod
    def obtener_por_id(self, id_agente: int) -> Optional[AgenteCompraEntidad]:
        pass

    @abstractmethod
    def listar(self) -> List[AgenteCompraEntidad]:
        pass

    @abstractmethod
    def actualizar(self, id_agente: int, **campos) -> AgenteCompraEntidad:
        pass


class IRepositorioProveedor(ABC):
    """
    Contrato de persistencia de proveedores.

    No existe `crear_desde_excel`. El alta de proveedor es exclusivamente manual
    (sección 5 del spec), y no exponer un método de alta masiva en el contrato es la
    forma de que ninguna capa de arriba pueda invocarlo por accidente.
    """

    @abstractmethod
    def crear(self, codigo_tienda: str, nombre: Optional[str] = None,
              telefono: Optional[str] = None, linea_producto: Optional[str] = None,
              agente_compra_id: Optional[int] = None) -> ProveedorEntidad:
        pass

    @abstractmethod
    def obtener_por_id(self, id_proveedor: int) -> Optional[ProveedorEntidad]:
        pass

    @abstractmethod
    def obtener_por_codigo(self, codigo_tienda: str) -> Optional[ProveedorEntidad]:
        pass

    @abstractmethod
    def listar(self, agente_compra_id: Optional[int] = None) -> List[ProveedorEntidad]:
        pass

    @abstractmethod
    def actualizar(self, id_proveedor: int, **campos) -> ProveedorEntidad:
        pass


# ─── Repositorio de pedido ────────────────────────────────────────────────────

class IRepositorioPedido(ABC):
    """Contrato de persistencia de pedidos y sus líneas."""

    # ── Lectura ──

    @abstractmethod
    def obtener_por_id(self, id_pedido: int) -> Optional[PedidoEntidad]:
        pass

    @abstractmethod
    def obtener_por_numero(self, numero_pedido: str) -> Optional[PedidoEntidad]:
        pass

    @abstractmethod
    def obtener_con_lineas(self, id_pedido: int) -> Optional[PedidoConLineasEntidad]:
        """Pedido con sus líneas en una sola consulta."""
        pass

    @abstractmethod
    def listar(self, estado: Optional[str] = None,
              agente_compra_id: Optional[int] = None) -> List[PedidoEntidad]:
        pass

    @abstractmethod
    def listar_lineas(self, id_pedido: int, solo_activas: bool = False) -> List[LineaPedidoEntidad]:
        pass

    @abstractmethod
    def obtener_linea(self, id_linea: int) -> Optional[LineaPedidoEntidad]:
        pass

    @abstractmethod
    def obtener_referencia_precio_mas_reciente(self, id_linea: int) -> Optional[Decimal]:
        """
        Último precio de referencia registrado para la línea.

        Vive en el repositorio y no en un servicio porque es una consulta de
        historial: obtener el ORDER BY DESC sobre las consultas de esa línea.
        """
        pass

    @abstractmethod
    def listar_origenes_excel(self, id_pedido: int) -> Dict[int, list]:
        """Origen exacto en Excel de las líneas finales importadas, agrupado por línea."""
        pass

    # ── Escritura ──

    @abstractmethod
    def crear(self, agente_compra_id: int, nota_destino: Optional[str] = None,
              etiqueta_avance: Optional[str] = None,
              origen: str = "manual") -> PedidoEntidad:
        """Crea el pedido en `en_preparacion` con número autogenerado."""
        pass

    @abstractmethod
    def actualizar_pedido(self, id_pedido: int, **campos) -> PedidoEntidad:
        pass

    @abstractmethod
    def crear_linea(self, id_pedido: int, producto_id: Optional[int] = None,
                    descripcion_nueva: Optional[str] = None,
                    proveedor_id: Optional[int] = None,
                    proveedor_texto: Optional[str] = None,
                    indicaciones_compra: Optional[str] = None,
                    foto_planificacion=None,
                    cantidad: Decimal = Decimal("0"),
                    unidad_texto: Optional[str] = None,
                    agregada_post_gestion: bool = False,
                    estado_incorporacion: str = "aprobada") -> LineaPedidoEntidad:
        pass

    @abstractmethod
    def actualizar_linea(self, id_linea: int, **campos) -> LineaPedidoEntidad:
        """
        Actualización PARCIAL de la línea: los campos con valor `None` se ignoran.

        En una actualización parcial, `None` significa "no me fijes en este campo".
        Por eso existe `actualizar_revision` para los casos en que sí hay que vaciar
        una columna.
        """
        pass

    @abstractmethod
    def actualizar_revision(self, id_linea: int, requiere: bool,
                            motivo: Optional[str]) -> LineaPedidoEntidad:
        """
        Fija `requiere_revision` y `motivo_revision` juntos.

        Tiene que ser un método aparte porque `motivo_revision` se BORRA al desmarcar,
        y la actualización parcial de arriba no puede expresar "vacíame esta columna".
        """
        pass

    @abstractmethod
    def actualizar_estado_planificacion(
        self, id_linea: int, estado: str
    ) -> LineaPedidoEntidad:
        """Actualiza la validación interna de una línea del pedido."""
        pass

    @abstractmethod
    def eliminar_foto_planificacion(self, id_linea: int) -> LineaPedidoEntidad:
        """Elimina únicamente la fotografía opcional de planificación."""
        pass

    @abstractmethod
    def eliminar_linea(self, id_linea: int) -> None:
        """
        Borrado FÍSICO de la línea. Solo válido en `en_preparacion`, donde la línea
        es un borrador del armado. Fuera de ese estado se usa `anular_linea`.
        """
        pass

    @abstractmethod
    def anular_linea(self, id_linea: int) -> LineaPedidoEntidad:
        """Marca `estado_linea = anulada`. Nunca borra."""
        pass

    @abstractmethod
    def marcar_lineas_como_armado_original(self, id_pedido: int) -> int:
        """
        Fija `agregada_post_gestion = False` en las líneas vigentes al momento del
        paso a gestión.

        Devuelve cuántas tocó. Que sea una operación de conjunto y no un bucle en el
        servicio evita la posibilidad de que quede una línea sin marcar por un error
        a mitad de camino.
        """
        pass

    @abstractmethod
    def siguiente_numero_ronda(self, id_item: int) -> int:
        """
        Número de ronda siguiente para un ítem.

        Lo calcula el repositorio y no el servicio porque necesita el máximo
        persistido. Nunca sobrescribe: una recotización crea la ronda N+1.
        """
        pass


# ─── Repositorios de cotización ───────────────────────────────────────────────

class IRepositorioConsultaPrecioReferencia(ABC):
    """Contrato de persistencia de consultas informales de precio."""

    @abstractmethod
    def crear(self, id_linea: int, agente_compra_id: int,
              precio_referencia_rmb: Decimal, disponible: bool,
              nota: Optional[str] = None,
              fecha_consulta: Optional[date] = None) -> None:
        pass

    @abstractmethod
    def listar_por_linea(self, id_linea: int) -> List[dict]:
        pass


class IRepositorioSolicitudCotizacion(ABC):
    """Contrato de persistencia de solicitudes e ítems de cotización."""

    @abstractmethod
    def crear_solicitud(self, id_pedido: int, agente_compra_id: int) -> SolicitudCotizacionEntidad:
        pass

    @abstractmethod
    def obtener_solicitud(
        self, id_solicitud: int, bloquear: bool = False
    ) -> Optional[SolicitudCotizacionEntidad]:
        pass

    @abstractmethod
    def obtener_solicitud_con_items(self, id_solicitud: int) -> Optional[SolicitudConItemsEntidad]:
        pass

    @abstractmethod
    def actualizar_solicitud(self, id_solicitud: int, **campos) -> SolicitudCotizacionEntidad:
        pass

    @abstractmethod
    def eliminar_solicitud(self, id_solicitud: int) -> None:
        pass

    @abstractmethod
    def listar_solicitudes(self, id_pedido: Optional[int] = None,
                           estado: Optional[str] = None) -> List[SolicitudCotizacionEntidad]:
        pass

    @abstractmethod
    def crear_item(self, id_linea: int, tipo: str,
                   id_solicitud: Optional[int] = None,
                   cantidad_adicional: Optional[Decimal] = None) -> ItemCotizacionEntidad:
        pass

    @abstractmethod
    def obtener_item(self, id_item: int) -> Optional[ItemCotizacionEntidad]:
        pass

    @abstractmethod
    def actualizar_item(self, id_item: int, **campos) -> ItemCotizacionEntidad:
        pass

    @abstractmethod
    def convertir_item_a_producto_nuevo(
        self, id_item: int, id_linea_nueva: int
    ) -> ItemCotizacionEntidad:
        """Reasigna un aumento respondido a una compra separada y limpia su incremento."""
        pass

    @abstractmethod
    def eliminar_item(self, id_item: int) -> None:
        pass

    @abstractmethod
    def listar_items_por_linea(self, id_linea: int) -> List[ItemCotizacionEntidad]:
        pass

    @abstractmethod
    def crear_ronda(self, id_item: int, numero_ronda: int, precio_unitario_rmb: Decimal,
                    via_respuesta: str, proveedor_id: Optional[int] = None,
                    proveedor_texto: Optional[str] = None,
                    foto_producto: Optional[str] = None,
                    disponibilidad: str = "disponible",
                    comentario_agente: Optional[str] = None,
                    fecha_respuesta: Optional[date] = None,
                    decision: str = "pendiente") -> RondaCotizacionEntidad:
        pass

    @abstractmethod
    def obtener_ronda(self, id_ronda: int) -> Optional[RondaCotizacionEntidad]:
        pass

    @abstractmethod
    def listar_rondas(self, id_item: int) -> List[RondaCotizacionEntidad]:
        pass

    @abstractmethod
    def actualizar_ronda(self, id_ronda: int, **campos) -> RondaCotizacionEntidad:
        pass

    @abstractmethod
    def ultima_ronda_pendiente(self, id_item: int) -> Optional[RondaCotizacionEntidad]:
        """
        Última ronda registrada del ítem, sin importar su decisión.

        Es la que se muestra y la que se decide. Traer "la última ronda pendiente"
        en vez de "la última ronda" importa cuando la dueña ya rechazó una: en ese
        caso la última ronda es la rechazada y la interfaz debe mostrar la rechazada
        con su motivo, no saltarse a una anterior que quizá nunca se vio.
        """
        pass


class IRepositorioEnvioCotizacion(ABC):
    """Contrato de persistencia de envíos y tokens del formulario público."""

    @abstractmethod
    def crear_envio(self, id_solicitud: int, metodo: str, token_formulario: str,
                    pdf_url: Optional[str] = None,
                    fecha_expiracion: Optional[datetime] = None) -> EnvioSolicitudCotizacionEntidad:
        pass

    @abstractmethod
    def obtener_envio_por_token(
        self, token: str, bloquear: bool = False
    ) -> Optional[EnvioSolicitudCotizacionEntidad]:
        pass

    @abstractmethod
    def actualizar_envio(self, id_envio: int, **campos) -> EnvioSolicitudCotizacionEntidad:
        pass

    @abstractmethod
    def invalidar_tokens_de_solicitud(self, id_solicitud: int) -> int:
        """
        Pasa a `expirado` todos los tokens activos de la solicitud.

        Se ejecuta al cancelar o cerrar la solicitud. Sin esto, un enlace ya enviado
        seguiría funcionando contra una solicitud que la dueña dio por terminada.
        """
        pass


class IRepositorioConfirmacionCotizacion(ABC):
    """Persistencia de confirmaciones inalterables y sus versiones."""

    @abstractmethod
    def siguiente_numero(self, id_pedido: int) -> int:
        pass

    @abstractmethod
    def siguiente_version(self, id_solicitud: int) -> int:
        pass

    @abstractmethod
    def crear(self, **campos) -> dict:
        pass

    @abstractmethod
    def obtener(self, id_confirmacion: int) -> Optional[dict]:
        pass

    @abstractmethod
    def obtener_por_token(self, token: str) -> Optional[dict]:
        pass

    @abstractmethod
    def listar_por_solicitud(self, id_solicitud: int) -> List[dict]:
        pass

    @abstractmethod
    def actualizar(self, id_confirmacion: int, **campos) -> dict:
        pass


class IRepositorioDocumentoPedido(ABC):
    """Contrato de persistencia de los PDF del pedido."""

    @abstractmethod
    def crear_documento(self, id_pedido: int, archivo_url: str) -> DocumentoPdfPedidoEntidad:
        pass

    @abstractmethod
    def listar_documentos(self, id_pedido: int) -> List[DocumentoPdfPedidoEntidad]:
        pass


class IRepositorioHistorialPedido(ABC):
    """Contrato de persistencia del historial de cambios."""

    @abstractmethod
    def registrar(self, id_pedido: int, descripcion_cambio: str, origen_cambio: str,
                  usuario_id: int) -> HistorialCambioPedidoEntidad:
        pass

    @abstractmethod
    def listar(self, id_pedido: int) -> List[HistorialCambioPedidoEntidad]:
        pass


# ─── Servicios externos ───────────────────────────────────────────────────────

class IGeneradorPdfPedido(ABC):
    """
    Contrato del generador del PDF formal del pedido.

    El PDF se genera al pasar a gestión con el agente y es lo que se lleva a las
    gestiones posteriores. Vive detrás de un contrato porque generar el archivo es
    una operación de filesystem, y los servicios no deberían saber si termina en un
    PDF, en un HTML o en nada.
    """

    @abstractmethod
    def generar(self, pedido: PedidoConLineasEntidad) -> str:
        """Devuelve la URL o ruta del archivo generado."""
        pass


class IGeneradorPdfConfirmacion(ABC):
    """Genera el PDF inalterable de una confirmación de compra."""

    @abstractmethod
    def generar(self, contenido: dict, numero: int, version: int) -> str:
        """Devuelve la URL del archivo generado."""
        pass


class IGeneradorToken(ABC):
    """Contrato del generador de tokens de un solo uso del formulario público."""

    @abstractmethod
    def generar(self) -> str:
        """
        Devuelve un token impredecible.

        La longitud la fija la implementación, no el llamador. Mencionarlo acá sería
        documentación que puede quedar desactualizada sin romper nada.
        """
        pass


class IEnviadorSolicitudCotizacion(ABC):
    """Contrato para entregar por correo el enlace público al agente."""

    @abstractmethod
    def enviar(self, email_destino: str, nombre_agente: str, numero_pedido: str,
               url_formulario: str, fecha_expiracion: datetime,
               cantidad_items: int) -> None:
        pass


class IReloj(ABC):
    """
    Contrato del reloj del sistema.

    Existe porque la ventana de 48 horas es la regla más sensible del módulo y
    necesita ser comprobable sin esperar dos días. Con un reloj inyectado, un test
    puede fijar "ahora" y afirmar que a las 47 horas la ventana sigue abierta y a las
    49 ya no. Con `datetime.now()` dentro del servicio, ese test solo se puede
    escribir con `mock.patch`, que verifica el código y no la regla.

    No se usa `datetime.now()` directo en ningún servicio.
    """

    @abstractmethod
    def ahora(self) -> datetime:
        """Instante actual, con zona horaria si el proyecto usa `USE_TZ`."""
        pass


class IUnitOfWork(ABC):
    """
    Contrato de la unidad de trabajo transaccional.

    Varias operaciones del módulo escriben en más de una tabla y tienen que ser
    atómicas: el paso a gestión con el agente toca pedido, líneas, ítems, rondas,
    historial y documento. Si fallara a mitad de camino, el pedido quedaría en
    `en_gestion_con_agente` sin los ítems de precio que el spec dice que genera, y
    ese estado es inconsistente de forma irreversible.

    Vive detrás de un contrato para que el servicio no dependa de `django.db`. La
    implementación real es `transaction.atomic()`.
    """

    @abstractmethod
    def atomic(self) -> AbstractContextManager[None]:
        """Devuelve un context manager que abre una transacción."""
        pass


class IImportacionExcelGateway(ABC):
    """Puerto para analizar y persistir la importación del Excel de cierre."""

    @abstractmethod
    def analizar(self, archivo) -> dict:
        pass

    @abstractmethod
    def preparar(self, pedido_id: int, archivo, decisiones: dict,
                 encabezado: dict) -> dict:
        pass

    @abstractmethod
    def obtener(self, sesion_id) -> dict:
        pass

    @abstractmethod
    def conciliar(self, sesion_id, decisiones: list) -> dict:
        pass

    @abstractmethod
    def confirmar(self, sesion_id) -> dict:
        pass
