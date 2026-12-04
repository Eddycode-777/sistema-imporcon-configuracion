"""
Servicio de pedidos — ciclo de vida de la dueña con sus pedidos.

Contiene el flujo completo de preparación y el paso a gestión con el agente
(sección 4.4 del spec). El ciclo de cotización vive en `cotizacion_service.py`.

Este servicio no importa Django. Recibe todos sus colaboradores por el
constructor, incluido el reloj, y por eso se puede probar entero sin base de datos.
"""

from decimal import Decimal
from typing import List, Optional

from apps.supply.application.dtos.cotizacion_dto import RegistrarConsultaReferenciaDTO
from apps.supply.application.dtos.pedido_dto import (
    ActualizarLineaDTO,
    ActualizarPedidoDTO,
    AgenteCompraDTO,
    CrearLineaDTO,
    CrearPedidoDTO,
    CrearProveedorDTO,
    LineaDTO,
    PedidoDetalleDTO,
    PedidoDTO,
    ProveedorDTO,
    RegistrarPrecioNegociadoDTO,
    ResultadoPasoGestionDTO,
)
from apps.supply.application.interfaces import (
    IGeneradorPdfPedido,
    IReloj,
    IRepositorioAgenteCompra,
    IRepositorioConsultaPrecioReferencia,
    IRepositorioDocumentoPedido,
    IRepositorioHistorialPedido,
    IRepositorioPedido,
    IRepositorioProveedor,
    IRepositorioSolicitudCotizacion,
    IUnitOfWork,
)
from apps.supply.domain.constants import (
    DecisionRonda,
    EstadoItemCotizacion,
    EstadoPedido,
    EstadoPlanificacionLinea,
    OrigenPedido,
    OrigenCambio,
    TipoItemCotizacion,
    ViaRespuestaCotizacion,
)
from apps.supply.domain.entities import PedidoConLineasEntidad
from apps.supply.domain.exceptions import (
    AgenteNoEncontradoError,
    CampoObligatorioError,
    LineaNoEncontradaError,
    OperacionNoPermitidaError,
    PedidoNoEncontradoError,
    ProveedorNoEncontradoError,
)
from apps.supply.domain.validators import (
    validar_cancelacion,
    validar_cantidad,
    validar_descripcion_linea,
    validar_edicion_directa_linea,
    validar_eliminacion_linea,
    validar_motivo_revision,
    validar_precio,
    validar_transicion_pedido,
)


class PedidoService:
    """Servicio del ciclo de vida del pedido."""

    def __init__(
        self,
        repo_pedido: IRepositorioPedido,
        repo_proveedor: IRepositorioProveedor,
        repo_agente: IRepositorioAgenteCompra,
        repo_consulta_referencia: IRepositorioConsultaPrecioReferencia,
        repo_cotizacion: IRepositorioSolicitudCotizacion,
        repo_documentos: IRepositorioDocumentoPedido,
        repo_historial: IRepositorioHistorialPedido,
        generador_pdf: IGeneradorPdfPedido,
        reloj: IReloj,
        uow: IUnitOfWork,
    ):
        self._repo_pedido = repo_pedido
        self._repo_proveedor = repo_proveedor
        self._repo_agente = repo_agente
        self._repo_consulta = repo_consulta_referencia
        self._repo_cotizacion = repo_cotizacion
        self._repo_documentos = repo_documentos
        self._repo_historial = repo_historial
        self._pdf = generador_pdf
        self._reloj = reloj
        self._uow = uow

    # ─── Agentes y proveedores ─────────────────────────────────────────────────

    def registrar_agente(self, nombre: str, empresa: Optional[str] = None,
                         telefono_wechat: Optional[str] = None,
                         email: Optional[str] = None) -> int:
        """Alta de agente de compra. El nombre es el único dato obligatorio."""
        if not (nombre or "").strip():
            raise CampoObligatorioError("nombre")
        entidad = self._repo_agente.crear(nombre.strip(), empresa, telefono_wechat, email)
        return self._id_persistido(entidad.id_agente, "agente de compra")

    def listar_agentes(self) -> List[AgenteCompraDTO]:
        """
        Agentes de compra registrados, para el selector del formulario de pedido.

        Es un método del servicio y no un acceso directo al repositorio desde la
        vista: si la vista leyera el repositorio, la forma de la respuesta quedaría
        atada al modelo interno y cambiar una columna rompería el contrato con el
        frontend sin que nadie se entere.
        """
        return [
            AgenteCompraDTO(
                id_agente=self._id_persistido(a.id_agente, "agente de compra"),
                nombre=a.nombre,
                empresa=a.empresa,
                telefono_wechat=a.telefono_wechat,
                email=a.email,
            )
            for a in self._repo_agente.listar()
        ]

    def listar_proveedores(self, agente_compra_id: Optional[int] = None) -> List[ProveedorDTO]:
        """Proveedores registrados, opcionalmente los de un agente concreto."""
        return [
            ProveedorDTO(
                id_proveedor=self._id_persistido(p.id_proveedor, "proveedor"),
                codigo_tienda=p.codigo_tienda,
                nombre=p.nombre,
                telefono=p.telefono,
                linea_producto=p.linea_producto,
                agente_compra_id=p.agente_compra_id,
            )
            for p in self._repo_proveedor.listar(agente_compra_id=agente_compra_id)
        ]

    def registrar_proveedor(self, dto: CrearProveedorDTO) -> int:
        """
        Alta manual de proveedor.

        El codigo de tienda es obligatorio y único porque es como la dueña
        identifica la tienda en China. No hay alta automática desde el Excel: un
        proveedor creado sin teléfono ni producto asociado no sirve para reorderar.
        """
        if not (dto.codigo_tienda or "").strip():
            raise CampoObligatorioError("codigo_tienda")
        codigo_tienda = dto.codigo_tienda.strip()
        if self._repo_proveedor.obtener_por_codigo(codigo_tienda):
            raise OperacionNoPermitidaError(
                "Ya existe un proveedor con el código de tienda '%s'." % dto.codigo_tienda
            )
        entidad = self._repo_proveedor.crear(
            codigo_tienda=codigo_tienda,
            nombre=dto.nombre,
            telefono=dto.telefono,
            linea_producto=dto.linea_producto,
            agente_compra_id=dto.agente_compra_id,
        )
        return self._id_persistido(entidad.id_proveedor, "proveedor")

    # ─── Alta y edición del pedido ─────────────────────────────────────────────

    def crear_pedido(self, dto: CrearPedidoDTO) -> PedidoDTO:
        """
        Crea el pedido en `en_preparacion`.

        El estado no viene en el DTO a propósito: el pedido siempre nace en
        preparación. Aceptar un estado de nacimiento permitiría crear un pedido ya
        confirmado, que es justo lo que el spec prohíbe.
        """
        agente = self._repo_agente.obtener_por_id(dto.agente_compra_id)
        if not agente:
            raise AgenteNoEncontradoError(
                "No existe el agente de compra #%s." % dto.agente_compra_id
            )
        try:
            origen = OrigenPedido(dto.origen).value
        except ValueError as exc:
            raise OperacionNoPermitidaError("El origen del pedido no es válido.") from exc
        pedido = self._repo_pedido.crear(
            agente_compra_id=dto.agente_compra_id,
            nota_destino=dto.nota_destino,
            etiqueta_avance=dto.etiqueta_avance,
            origen=origen,
        )
        return self._a_dto_pedido(pedido)

    def actualizar_pedido(self, id_pedido: int, dto: ActualizarPedidoDTO) -> PedidoDTO:
        """
        Edita los datos del pedido.

        Solo se permite en `en_preparacion`. Fuera de ese estado el pedido ya se le
        mostró al agente: cambiarle la nota o la etiqueta sin que quede registrado
        haría que el documento y la pantalla dejaran de coincidir.
        """
        pedido = self._obtener_pedido(id_pedido)
        if not pedido.esta_en_preparacion():
            raise OperacionNoPermitidaError(
                "El pedido ya pasó a gestión con el agente; sus datos no se editan."
            )
        pedido = self._repo_pedido.actualizar_pedido(
            id_pedido,
            nota_destino=dto.nota_destino,
            etiqueta_avance=dto.etiqueta_avance,
            agente_compra_id=dto.agente_compra_id,
        )
        return self._a_dto_pedido(pedido)

    def listar_pedidos(self, estado: Optional[str] = None,
                       agente_compra_id: Optional[int] = None) -> List[PedidoDTO]:
        return [
            self._a_dto_pedido(p)
            for p in self._repo_pedido.listar(estado=estado, agente_compra_id=agente_compra_id)
        ]

    def obtener_detalle(self, id_pedido: int) -> PedidoDetalleDTO:
        """
        Devuelve el pedido con sus líneas y el estado calculado de la ventana de 48
        horas.

        `ventana_48h_abierta` y `minutos_restantes_ventana` se calculan acá y no en
        el frontend: la dueña no debería tener que restar 48 horas en su cabeza, y el
        cálculo tiene que estar junto a la regla que lo hace cumplir.
        """
        agregado = self._obtener_pedido_con_lineas(id_pedido)

        origenes = self._repo_pedido.listar_origenes_excel(id_pedido)
        lineas_dto = [
            self._a_dto_linea(
                linea,
                origenes.get(self._id_persistido(linea.id_linea, "línea de pedido"), []),
            )
            for linea in agregado.lineas
        ]
        lineas_solicitadas = [l for l in lineas_dto if not l.es_detalle_excel]
        detalles_excel = [l for l in lineas_dto if l.es_detalle_excel]

        # Cuántas decisiones de cotización esperan a la dueña. Se cuenta acá y no en el
        # frontend porque el conteo tiene que ver con los ítems de cotización del
        # pedido, que no vienen en la respuesta de sus líneas.
        pendientes = sum(
            1
            for linea in agregado.lineas
            for item in self._repo_cotizacion.listar_items_por_linea(
                self._id_persistido(linea.id_linea, "línea de pedido")
            )
            if item.estado_item == EstadoItemCotizacion.PENDIENTE
        )

        return PedidoDetalleDTO(
            pedido=self._a_dto_pedido(agregado.pedido),
            lineas=lineas_dto,
            armado_original=[l for l in lineas_solicitadas if not l.agregada_post_gestion],
            agregadas_post_gestion=[l for l in lineas_solicitadas if l.agregada_post_gestion],
            detalles_excel=detalles_excel,
            detalles_embarcados=[
                l for l in detalles_excel if l.estado_cumplimiento == "embarcada"
            ],
            detalles_en_bodega=[
                l for l in detalles_excel if l.estado_cumplimiento == "en_bodega"
            ],
            detalles_no_entregados=[
                l for l in detalles_excel if l.estado_cumplimiento == "no_entregada"
            ],
            hay_lineas_en_revision=agregado.hay_lineas_en_revision,
            total_rondas_pendientes=pendientes,
        )

    # ─── Líneas en preparación ─────────────────────────────────────────────────

    def agregar_linea(self, id_pedido: int, dto: CrearLineaDTO) -> LineaDTO:
        """
        Agrega una línea al armado.

        Disponible en `en_preparacion` sin restricción, y en `en_gestion_con_agente`
        SOLO para líneas nuevas. Una línea agregada en gestión nace marcada como
        `agregada_post_gestion`, que es lo que permite mostrarla separada del armado
        original y comunicarle al agente "esto es lo nuevo".
        """
        pedido = self._obtener_pedido(id_pedido)
        en_preparacion = pedido.esta_en_preparacion()
        en_gestion = pedido.esta_en_gestion()

        if not (en_preparacion or en_gestion):
            raise OperacionNoPermitidaError(
                "Un pedido '%s' ya no acepta líneas nuevas." % pedido.estado.value
            )

        validar_descripcion_linea(dto.producto_id, dto.descripcion_nueva)
        if dto.cantidad is not None and dto.cantidad != Decimal("0"):
            validar_cantidad(dto.cantidad)
        if dto.precio_unitario_rmb is not None:
            validar_precio(dto.precio_unitario_rmb, permitir_cero=False)

        self._validar_proveedor_de_linea(pedido, dto.proveedor_id)

        linea = self._repo_pedido.crear_linea(
            id_pedido=id_pedido,
            producto_id=dto.producto_id,
            descripcion_nueva=dto.descripcion_nueva,
            proveedor_id=dto.proveedor_id,
            proveedor_texto=dto.proveedor_texto,
            indicaciones_compra=dto.indicaciones_compra,
            foto_planificacion=dto.foto_planificacion,
            cantidad=dto.cantidad or Decimal("0"),
            precio_unitario_rmb=dto.precio_unitario_rmb if en_preparacion else None,
            unidad_texto=dto.unidad_texto,
            agregada_post_gestion=not en_preparacion,
            estado_incorporacion="aprobada" if en_preparacion else "pendiente",
        )
        return self._a_dto_linea(linea)

    def actualizar_linea(self, id_linea: int, dto: ActualizarLineaDTO) -> LineaDTO:
        """
        Edición directa de una línea. Solo en `en_preparacion`.

        En `en_gestion_con_agente` los cambios de precio o cantidad van por
        cotización, sin excepción. La validación vive en
        el dominio y se llama igual desde acá para que el frontend no pueda saltarse
        la regla por mucho que oculte el botón.
        """
        linea = self._obtener_linea(id_linea)
        pedido = self._obtener_pedido(linea.pedido_id)
        validar_edicion_directa_linea(pedido, linea)

        producto_id = dto.producto_id if dto.producto_id is not None else linea.producto_id
        descripcion = dto.descripcion_nueva if dto.descripcion_nueva is not None else linea.descripcion_nueva
        validar_descripcion_linea(producto_id, descripcion)
        if dto.proveedor_id is not None:
            self._validar_proveedor_de_linea(pedido, dto.proveedor_id)
        if dto.precio_unitario_rmb is not None:
            validar_precio(dto.precio_unitario_rmb, permitir_cero=False)

        actualizada = self._repo_pedido.actualizar_linea(
            id_linea,
            producto_id=producto_id,
            descripcion_nueva=descripcion,
            proveedor_id=dto.proveedor_id,
            proveedor_texto=dto.proveedor_texto,
            indicaciones_compra=dto.indicaciones_compra,
            foto_planificacion=dto.foto_planificacion,
            cantidad=dto.cantidad,
            precio_unitario_rmb=dto.precio_unitario_rmb,
            unidad_texto=dto.unidad_texto,
            estado_planificacion=EstadoPlanificacionLinea.POR_REVISAR.value,
        )
        if dto.eliminar_foto_planificacion:
            actualizada = self._repo_pedido.eliminar_foto_planificacion(id_linea)
        return self._a_dto_linea(actualizada)

    def eliminar_linea(self, id_linea: int) -> None:
        """
        Quita una línea del armado provisional. Solo en `en_preparacion`.

        Aquí sí se borra físicamente, a diferencia de la anulación. En preparación la
        línea es un borrador que la dueña está armando; no hay historia que
        preservar porque todavía no se le mostró a nadie. Una vez en gestión, la
        línea se anula y nunca se borra.
        """
        linea = self._obtener_linea(id_linea)
        pedido = self._obtener_pedido(linea.pedido_id)
        validar_eliminacion_linea(pedido, linea)
        self._repo_pedido.eliminar_linea(id_linea)

    def marcar_requiere_revision(self, id_linea: int, requiere: bool,
                                 motivo: Optional[str] = None) -> LineaDTO:
        """
        Marca una línea para revisión, indicando qué hay que revisar.

        El motivo es obligatorio cuando la marca está activa. Una marca sin
        explicación aparece en todos los pedidos y por eso nadie la lee.
        """
        self._obtener_linea(id_linea)
        validar_motivo_revision(requiere, motivo)
        actualizada = self._repo_pedido.actualizar_revision(
            id_linea,
            requiere=requiere,
            motivo=motivo if requiere else None,
        )
        return self._a_dto_linea(actualizada)

    def cambiar_estado_planificacion(self, id_linea: int, estado: str) -> LineaDTO:
        """Clasifica una línea como por revisar o lista."""
        linea = self._obtener_linea(id_linea)
        pedido = self._obtener_pedido(linea.pedido_id)
        validar_edicion_directa_linea(pedido, linea)
        try:
            estado_valido = EstadoPlanificacionLinea(estado)
        except ValueError as exc:
            raise OperacionNoPermitidaError(
                "El estado de planificación indicado no es válido."
            ) from exc
        if estado_valido == EstadoPlanificacionLinea.LISTO:
            if not linea.tiene_descripcion_valida():
                raise CampoObligatorioError("producto o descripción")
            validar_cantidad(linea.cantidad)
            if linea.precio_unitario_rmb is None:
                raise CampoObligatorioError("precio RMB")
            validar_precio(linea.precio_unitario_rmb, permitir_cero=False)
        actualizada = self._repo_pedido.actualizar_estado_planificacion(
            id_linea, estado_valido.value
        )
        return self._a_dto_linea(actualizada)

    # ─── Consulta informal de precio ───────────────────────────────────────────

    def registrar_consulta_referencia(self, dto: RegistrarConsultaReferenciaDTO) -> None:
        """
        Guarda un precio de referencia consultado al agente.

        Se admite en cualquier estado del pedido salvo `confirmado` y `cancelado`:
        consultar un precio no compromete nada, y tiene sentido incluso con el pedido
        ya cerrado, cuando la dueña está mirando el siguiente contenedor.

        No genera rondas ni ítems. Por eso no toca el ciclo formal.
        """
        linea = self._obtener_linea(dto.id_linea)
        pedido = self._obtener_pedido(linea.pedido_id)

        if pedido.esta_cerrado():
            raise OperacionNoPermitidaError(
                "Un pedido '%s' ya no admite consultas de precio." % pedido.estado.value
            )

        validar_precio(dto.precio_referencia_rmb)

        self._repo_consulta.crear(
            id_linea=dto.id_linea,
            agente_compra_id=pedido.agente_compra_id,
            precio_referencia_rmb=dto.precio_referencia_rmb,
            disponible=dto.disponible,
            nota=dto.nota,
            fecha_consulta=dto.fecha_consulta,
        )

    def obtener_ultimo_precio_referencia(self, id_linea: int) -> Optional[Decimal]:
        """Último precio de referencia registrado para la línea, si hubo alguno."""
        self._obtener_linea(id_linea)
        return self._repo_pedido.obtener_referencia_precio_mas_reciente(id_linea)

    # ─── Paso a gestión con el agente (sección 4.4) ────────────────────────────

    def pasar_a_gestion_con_agente(
        self,
        id_pedido: int,
        precios: List[RegistrarPrecioNegociadoDTO],
        usuario_id: int,
    ) -> ResultadoPasoGestionDTO:
        """
        Paso a gestión con el agente: el registro manual masivo de precios reales.

        Es la operación con más efectos del módulo, y todo lo que hace en una sola
        transacción porque un estado intermedio sería inconsistente de forma
        irreversible:

          1. Verifica que el pedido esté en `en_preparacion` y valida la transición.
          2. Exige que TODA línea activa tenga precio. Ver la nota del método
             `_exigir_precios_de_todas_las_lineas`.
          3. Por cada línea: fija el precio real y crea un ítem `registro_directo`
             ya aprobado con su ronda de fecha de hoy. Así queda el historial de
             precios en el tiempo, que es el motivo por el que el spec pide este
             registro aunque no haya nada que cotizar.
          4. Marca las líneas vigentes como armado original.
          5. Cambia el estado y fija `fecha_paso_gestion`.
          6. Genera el PDF formal del pedido y lo registra.

        NO cambia el pedido a `confirmado`. Ese estado solo se alcanza al confirmar el
        Excel de cierre, que es lo que el spec garantiza al decir que `confirmado`
        significa "esto es lo que el proveedor facturó".
        """
        with self._uow.atomic():
            pedido = self._obtener_pedido(id_pedido)
            validar_transicion_pedido(pedido.estado, EstadoPedido.EN_GESTION_CON_AGENTE)

            lineas_activas = self._repo_pedido.listar_lineas(id_pedido, solo_activas=True)
            for linea in lineas_activas:
                if not linea.tiene_descripcion_valida():
                    raise CampoObligatorioError("producto o descripción")
                validar_cantidad(linea.cantidad)
                if linea.precio_unitario_rmb is None:
                    raise CampoObligatorioError("precio RMB")
                validar_precio(linea.precio_unitario_rmb, permitir_cero=False)
                if linea.estado_planificacion != EstadoPlanificacionLinea.LISTO:
                    raise OperacionNoPermitidaError(
                        "Todas las líneas activas deben estar en estado Listo antes de pasar a gestión."
                    )
            precios_por_linea = self._exigir_precios_de_todas_las_lineas(
                lineas_activas, precios, pedido
            )

            ahora = self._reloj.ahora()
            items_creados = 0

            for linea in lineas_activas:
                id_linea = self._id_persistido(linea.id_linea, "línea de pedido")
                dto_precio = precios_por_linea[id_linea]

                campos = {"precio_unitario_rmb": dto_precio.precio_unitario_rmb}
                if dto_precio.proveedor_id is not None:
                    campos["proveedor_id"] = dto_precio.proveedor_id
                if dto_precio.proveedor_texto:
                    campos["proveedor_texto"] = dto_precio.proveedor_texto
                self._repo_pedido.actualizar_linea(id_linea, **campos)

                # El ítem va SIN solicitud: el precio ya se cerró en persona y no hay
                # nada que enviar al agente. Por eso `tipo` es `registro_directo` y la
                # ronda nace con `via_respuesta=manual_directa` y `decision=aprobado`.
                item = self._repo_cotizacion.crear_item(
                    id_linea=id_linea,
                    tipo=TipoItemCotizacion.REGISTRO_DIRECTO.value,
                    id_solicitud=None,
                    cantidad_adicional=None,
                )
                id_item_opcional = item.id_item
                if id_item_opcional is None:
                    raise RuntimeError(
                        "El repositorio devolvió ítem de cotización sin identificador."
                    )
                id_item: int = id_item_opcional
                self._repo_cotizacion.crear_ronda(
                    id_item=id_item,
                    numero_ronda=1,
                    precio_unitario_rmb=dto_precio.precio_unitario_rmb,
                    via_respuesta=ViaRespuestaCotizacion.MANUAL_DIRECTA.value,
                    proveedor_id=dto_precio.proveedor_id,
                    proveedor_texto=dto_precio.proveedor_texto,
                    fecha_respuesta=ahora.date(),
                    decision=DecisionRonda.APROBADO.value,
                )
                # El ítem nace aprobado porque el precio ya se acordó; dejarlo
                # pendiente obligaría a la dueña a aprobar algo que ya ocurrió.
                self._repo_cotizacion.actualizar_item(
                    id_item, estado_item=EstadoItemCotizacion.APROBADO.value
                )
                items_creados += 1

            lineas_armado = self._repo_pedido.marcar_lineas_como_armado_original(id_pedido)

            pedido_actualizado = self._repo_pedido.actualizar_pedido(
                id_pedido,
                estado=EstadoPedido.EN_GESTION_CON_AGENTE.value,
                fecha_paso_gestion=ahora,
            )

            # El PDF se genera con las líneas ya marcadas y con los precios puestos.
            # El repositorio se vuelve a leer porque el objeto recibido tiene el estado
            # anterior, y un PDF con el estado viejo sería una contradicción visible
            # en la primera pantalla donde se abra.
            agregado = self._obtener_pedido_con_lineas(
                id_pedido,
                "El pedido dejó de estar disponible antes de generar el PDF.",
            )
            url_pdf = self._pdf.generar(agregado)
            self._repo_documentos.crear_documento(id_pedido, url_pdf)

            self._repo_historial.registrar(
                id_pedido=id_pedido,
                descripcion_cambio=(
                    "Paso a gestión con el agente. %d línea(s) con precio real "
                    "registrado y %d cotización(es) de registro directo."
                    % (lineas_armado, items_creados)
                ),
                origen_cambio=OrigenCambio.COTIZACION_POSTERIOR.value,
                usuario_id=usuario_id,
            )

        return ResultadoPasoGestionDTO(
            pedido=self._a_dto_pedido(pedido_actualizado),
            lineas_armado_original=lineas_armado,
            items_registro_directo=items_creados,
            url_pdf=url_pdf,
        )

    def _exigir_precios_de_todas_las_lineas(self, lineas_activas, precios, pedido) -> dict:
        """
        Exige un precio para cada línea activa y devuelve un mapa `id_linea → dto`.

        Por qué se exige que estén TODAS, y no solo las que vengan en el payload:

        El spec dice que el paso "por cada línea" genera un registro de cotización tipo
        `registro_directo`. Si se aceptara un payload parcial, las líneas faltantes
        quedarían en `en_gestion_con_agente` sin precio real registrado y sin ítem de
        historial, y la única forma de completarlas después sería el ciclo formal de
        cotización. Eso es peor que pedirle a la dueña que confirme, durante el mismo
        paso en que está revisando el pedido, que esa línea no se cotizó.

        El caso legítimo de cero líneas se acepta: un pedido sin productos puede pasar
        a gestión, y no tiene nada que registrar.
        """
        precios_por_linea = {}
        for dto in precios:
            if dto.id_linea in precios_por_linea:
                raise OperacionNoPermitidaError(
                    "La línea #%s aparece dos veces en el registro de precios." % dto.id_linea
                )
            validar_precio(dto.precio_unitario_rmb, permitir_cero=False)
            precios_por_linea[dto.id_linea] = dto

        ids_activas = {
            self._id_persistido(linea.id_linea, "línea de pedido")
            for linea in lineas_activas
        }
        faltantes = sorted(ids_activas - set(precios_por_linea))
        if faltantes:
            raise OperacionNoPermitidaError(
                "Falta registrar el precio real de %d línea(s) activa(s): %s. "
                "Todas las líneas del pedido deben quedar con su precio de China "
                "antes de pasar a gestión con el agente."
                % (len(faltantes), ", ".join("#%s" % i for i in faltantes))
            )

        sobrantes = sorted(set(precios_por_linea) - ids_activas)
        if sobrantes:
            raise LineaNoEncontradaError(
                "Se informó precio para línea(s) que no están activas en este pedido: %s."
                % ", ".join("#%s" % i for i in sobrantes)
            )

        return precios_por_linea

    # ─── Ventana de 48 horas ───────────────────────────────────────────────────

    # ─── Cancelación ───────────────────────────────────────────────────────────

    def cancelar_pedido(self, id_pedido: int, usuario_id: int, motivo: Optional[str] = None) -> PedidoDTO:
        """
        Cancela el pedido. Es un estado final y no reversible.

        Solo se admite en `en_preparacion` o `en_gestion_con_agente`, sin condiciones
        relacionadas con pagos: el pago vive fuera de este módulo y atar la
        cancelación a un saldo dejaría pedidos con anticipo atrapados sin salida.
        """
        with self._uow.atomic():
            pedido = self._obtener_pedido(id_pedido)
            validar_cancelacion(pedido)

            detalle = (motivo or "").strip()
            descripcion = "Pedido cancelado."
            if detalle:
                descripcion += " Motivo: " + detalle

            cancelado = self._repo_pedido.actualizar_pedido(
                id_pedido, estado=EstadoPedido.CANCELADO.value
            )
            self._repo_historial.registrar(
                id_pedido=id_pedido,
                descripcion_cambio=descripcion,
                origen_cambio=OrigenCambio.COTIZACION_POSTERIOR.value,
                usuario_id=usuario_id,
            )

        return self._a_dto_pedido(cancelado)

    # ─── Consultas de apoyo ────────────────────────────────────────────────────

    def listar_historial(self, id_pedido: int) -> List[dict]:
        """Historial de cambios del pedido, del más reciente al más antiguo."""
        self._obtener_pedido(id_pedido)
        return [
            {
                "id_cambio": h.id_cambio,
                "descripcion_cambio": h.descripcion_cambio,
                "origen_cambio": h.origen_cambio.value,
                "usuario_id": h.usuario_id,
                "fecha_cambio": h.fecha_cambio,
            }
            for h in self._repo_historial.listar(id_pedido)
        ]

    def listar_documentos(self, id_pedido: int) -> List[dict]:
        """Versiones del PDF formal generadas para el pedido."""
        self._obtener_pedido(id_pedido)
        return [
            {
                "id_documento": d.id_documento,
                "archivo_url": d.archivo_url,
                "fecha_generacion": d.fecha_generacion,
            }
            for d in self._repo_documentos.listar_documentos(id_pedido)
        ]

    def listar_lineas_para_revision(self, id_pedido: int) -> List[LineaDTO]:
        """Líneas marcadas para revisión, que son las que la dueña tiene que mirar."""
        self._obtener_pedido(id_pedido)
        return [
            self._a_dto_linea(l)
            for l in self._repo_pedido.listar_lineas(id_pedido, solo_activas=True)
            if l.estado_planificacion == EstadoPlanificacionLinea.POR_REVISAR
        ]

    # ─── Helpers privados ──────────────────────────────────────────────────────

    def _obtener_pedido(self, id_pedido: int):
        pedido = self._repo_pedido.obtener_por_id(id_pedido)
        if not pedido:
            raise PedidoNoEncontradoError()
        return pedido

    def _obtener_linea(self, id_linea: int):
        linea = self._repo_pedido.obtener_linea(id_linea)
        if not linea:
            raise LineaNoEncontradaError()
        return linea

    def _validar_proveedor_de_linea(self, pedido, proveedor_id) -> None:
        """
        Verifica que el proveedor exista, si se indicó alguno.

        La regla es deliberadamente floja: el spec (sección `linea_pedido.proveedor_id`)
        dice que la línea "solo vincula proveedores existentes o creados manualmente",
        sin ninguna condición sobre los demás proveedores del pedido. Cada línea puede
        venir de una tienda distinta —de hecho es lo normal, porque los precios se
        cierran producto por producto en tiendas diferentes—, así que exigir que un
        proveedor ya estuviera en otra línea del mismo pedido impediría registrar el
        pedido real.

        Lo que sí se verifica, siempre, es que el proveedor exista de verdad: vincular
        un id inexistente dejaría una línea que muestra un proveedor que no se puede
        consultar ni reorderar.

        No se crea ningún proveedor automáticamente. Si solo hay una referencia escrita,
        va en `proveedor_texto`.
        """
        if proveedor_id is None:
            return
        if not self._repo_proveedor.obtener_por_id(proveedor_id):
            raise ProveedorNoEncontradoError(
                "El proveedor #%s no existe. Registralo primero, o dejá el campo "
                "vacío y poné la referencia en el texto del proveedor." % proveedor_id
            )

    def _a_dto_pedido(self, pedido) -> PedidoDTO:
        return PedidoDTO(
            id_pedido=self._id_persistido(pedido.id_pedido, "pedido"),
            numero_pedido=self._texto_persistido(pedido.numero_pedido, "número de pedido"),
            estado=pedido.estado.value,
            agente_compra_id=pedido.agente_compra_id,
            origen=pedido.origen,
            nota_destino=pedido.nota_destino,
            etiqueta_avance=pedido.etiqueta_avance.value if pedido.etiqueta_avance else None,
            fecha_creacion=pedido.fecha_creacion,
            fecha_paso_gestion=pedido.fecha_paso_gestion,
            fecha_excel_confirmado=pedido.fecha_excel_confirmado,
            total_productos=pedido.total_productos,
        )

    def _a_dto_linea(self, linea, origenes_excel=None) -> LineaDTO:
        """
        Convierte una línea a DTO.

        `descripcion` se resuelve acá y no en el repositorio porque la regla es de
        presentación: si hay `producto_id` se muestra el producto, y si no, la
        descripción. Lo que importa es que la dueña nunca vea una línea en blanco.
        """
        descripcion = linea.descripcion_nueva
        if not descripcion and linea.producto_id:
            descripcion = "Producto #%s" % linea.producto_id

        return LineaDTO(
            id_linea=self._id_persistido(linea.id_linea, "línea de pedido"),
            descripcion=descripcion or "Línea sin descripción",
            producto_id=linea.producto_id,
            proveedor_id=linea.proveedor_id,
            proveedor_texto=linea.proveedor_texto,
            indicaciones_compra=linea.indicaciones_compra,
            foto_planificacion=linea.foto_planificacion,
            cantidad=linea.cantidad,
            cantidad_pedida=linea.cantidad_pedida,
            precio_unitario_rmb=linea.precio_unitario_rmb,
            precio_fob_usd=linea.precio_fob_usd,
            codigo_item_excel=linea.codigo_item_excel,
            grupo_carton_id=linea.grupo_carton_id,
            cartones=linea.cartones,
            cbm_total=linea.cbm_total,
            estado_linea=linea.estado_linea.value,
            estado_planificacion=linea.estado_planificacion.value,
            estado_cumplimiento=(
                linea.estado_cumplimiento.value if linea.estado_cumplimiento else None
            ),
            es_detalle_excel=linea.es_detalle_excel,
            estado_conciliacion=(
                linea.estado_conciliacion.value
                if linea.estado_conciliacion else None
            ),
            unidad_texto=linea.unidad_texto,
            origenes_excel=origenes_excel or [],
            agregada_post_gestion=linea.agregada_post_gestion,
            estado_incorporacion=linea.estado_incorporacion,
            requiere_revision=linea.requiere_revision,
            motivo_revision=linea.motivo_revision,
            precio_referencia_rmb=self._repo_pedido.obtener_referencia_precio_mas_reciente(
                self._id_persistido(linea.id_linea, "línea de pedido")
            ),
            fecha_creacion=str(linea.fecha_creacion) if linea.fecha_creacion else None,
        )

    @staticmethod
    def _id_persistido(valor: Optional[int], entidad: str) -> int:
        """Valida el contrato de los repositorios antes de exponer o reutilizar un ID."""
        if valor is None:
            raise RuntimeError(f"El repositorio devolvió {entidad} sin identificador.")
        return valor

    def _obtener_pedido_con_lineas(
        self,
        id_pedido: int,
        mensaje_error: Optional[str] = None,
    ) -> PedidoConLineasEntidad:
        """Obtiene el agregado completo y garantiza un retorno no opcional."""
        agregado = self._repo_pedido.obtener_con_lineas(id_pedido)
        if agregado is None:
            if mensaje_error:
                raise PedidoNoEncontradoError(mensaje_error)
            raise PedidoNoEncontradoError()
        return agregado

    @staticmethod
    def _texto_persistido(valor: Optional[str], campo: str) -> str:
        if valor is None:
            raise RuntimeError(f"El repositorio devolvió {campo} sin valor.")
        return valor
