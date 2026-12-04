"""
Servicio de cotización — ciclo formal con el agente.

Cubre los tres casos del ciclo formal (producto nuevo, aumento de cantidad y
recotización), el envío al agente con token de un solo uso y la respuesta del agente
por formulario público.

El servicio no importa Django. Recibe el reloj, el generador de tokens y la unidad de
trabajo por el constructor, y por eso la expiración del token y la fecha de la ronda
se pueden comprobar con un reloj fijo, sin esperar 72 horas.
"""

from datetime import timedelta
from decimal import Decimal
from typing import List, Optional
from urllib.parse import quote

from apps.supply.application.dtos.cotizacion_dto import (
    CrearSolicitudCotizacionDTO,
    ConfirmacionCotizacionDTO,
    DecidirItemDTO,
    EnviarSolicitudDTO,
    FormularioCotizacionDTO,
    ItemCotizacionDTO,
    ItemCotizacionFormularioDTO,
    RegistrarItemCotizacionDTO,
    RegistrarRespuestaItemDTO,
    ResponderFormularioDTO,
    ResultadoEnvioDTO,
    ResultadoCierreSolicitudDTO,
    RondaDTO,
    SolicitudCotizacionDTO,
)
from apps.supply.application.interfaces import (
    IEnviadorSolicitudCotizacion,
    IGeneradorToken,
    IGeneradorPdfConfirmacion,
    IReloj,
    IRepositorioEnvioCotizacion,
    IRepositorioHistorialPedido,
    IRepositorioConfirmacionCotizacion,
    IRepositorioPedido,
    IRepositorioAgenteCompra,
    IRepositorioSolicitudCotizacion,
    IUnitOfWork,
)
from apps.supply.domain.constants import (
    DecisionRonda,
    EstadoItemCotizacion,
    EstadoConfirmacionCotizacion,
    EstadoIncorporacionLinea,
    EstadoSolicitud,
    EstadoTokenFormulario,
    OrigenCambio,
    TipoItemCotizacion,
    ViaRespuestaCotizacion,
    MetodoEnvio,
)
from apps.supply.domain.exceptions import (
    CampoObligatorioError,
    ItemCotizacionNoEncontradoError,
    ItemNoAprobableError,
    LineaNoEncontradaError,
    OperacionNoPermitidaError,
    PedidoNoEncontradoError,
    SolicitudNoEncontradaError,
    TokenInvalidoError,
)
from apps.supply.domain.entities import ItemCotizacionEntidad
from apps.supply.domain.validators import (
    validar_creacion_item,
    validar_item_para_cotizar,
    validar_item_a_aprobar,
    validar_precio,
    validar_solicitud_editable,
    validar_token_envio,
)


class CotizacionService:
    """Servicio del ciclo de cotización con el agente."""

    def __init__(
        self,
        repo_pedido: IRepositorioPedido,
        repo_cotizacion: IRepositorioSolicitudCotizacion,
        repo_envio: IRepositorioEnvioCotizacion,
        repo_historial: IRepositorioHistorialPedido,
        generador_token: IGeneradorToken,
        reloj: IReloj,
        uow: IUnitOfWork,
        url_base_formulario: str = "/api/supply/publico/formulario",
        repo_confirmacion: Optional[IRepositorioConfirmacionCotizacion] = None,
        generador_pdf_confirmacion: Optional[IGeneradorPdfConfirmacion] = None,
        repo_agente: Optional[IRepositorioAgenteCompra] = None,
        enviador_solicitud: Optional[IEnviadorSolicitudCotizacion] = None,
    ):
        self._repo_pedido = repo_pedido
        self._repo_cotizacion = repo_cotizacion
        self._repo_envio = repo_envio
        self._repo_historial = repo_historial
        self._token = generador_token
        self._reloj = reloj
        self._uow = uow
        self._url_base = url_base_formulario
        self._repo_confirmacion = repo_confirmacion
        self._pdf_confirmacion = generador_pdf_confirmacion
        self._repo_agente = repo_agente
        self._enviador_solicitud = enviador_solicitud

    # ─── Solicitudes ───────────────────────────────────────────────────────────

    def crear_solicitud(self, dto: CrearSolicitudCotizacionDTO) -> SolicitudCotizacionDTO:
        """
        Abre una solicitud en `borrador`, vacía.

        Se crea vacía a propósito: la dueña todavía no sabe qué va a cotizar, y
        decidir el agrupamiento antes de ver los ítems la obligaría a adivinar.

        El agente se toma del pedido, no del DTO. La cotización siempre es para un
        pedido y por lo tanto para su agente; aceptar otro sería inconsistente.
        """
        pedido = self._obtener_pedido(dto.id_pedido)
        if not pedido.esta_en_gestion():
            raise OperacionNoPermitidaError(
                "Las cotizaciones se piden con el pedido en gestión con el agente."
            )
        solicitud = self._repo_cotizacion.crear_solicitud(
            id_pedido=pedido.id_pedido,
            agente_compra_id=pedido.agente_compra_id,
        )
        return SolicitudCotizacionDTO(
            id_solicitud=solicitud.id_solicitud,
            id_pedido=solicitud.pedido_id,
            estado=solicitud.estado.value,
            fecha_creacion=solicitud.fecha_creacion,
        )

    def obtener_solicitud(self, id_solicitud: int) -> SolicitudCotizacionDTO:
        """Solicitud con sus ítems, todas las rondas de cada uno y su última ronda."""
        agregado = self._repo_cotizacion.obtener_solicitud_con_items(id_solicitud)
        if not agregado:
            raise SolicitudNoEncontradaError()

        items_dto = []
        for item in agregado.items:
            rondas = [
                self._a_dto_ronda(r)
                for r in agregado.rondas_por_item.get(item.id_item, [])
            ]
            linea = agregado.lineas_por_id.get(item.linea_pedido_id)
            items_dto.append(
                ItemCotizacionDTO(
                    id_item=item.id_item,
                    id_linea=item.linea_pedido_id,
                    tipo=item.tipo.value,
                    estado_item=item.estado_item.value,
                    cantidad_adicional=item.cantidad_adicional,
                    descripcion_linea=linea.descripcion_nueva if linea else None,
                    cantidad_linea=linea.cantidad if linea else None,
                    precio_actual_linea=linea.precio_unitario_rmb if linea else None,
                    rondas=rondas,
                    ultima_ronda=rondas[-1] if rondas else None,
                    cantidad_antes_aprobacion=item.cantidad_antes_aprobacion,
                    cantidad_despues_aprobacion=item.cantidad_despues_aprobacion,
                    precio_antes_aprobacion=item.precio_antes_aprobacion,
                    precio_despues_aprobacion=item.precio_despues_aprobacion,
                    motivo_rechazo=item.motivo_rechazo,
                    fecha_decision=item.fecha_decision,
                )
            )

        pendientes = self._contar(items_dto, EstadoItemCotizacion.PENDIENTE)
        aprobados = self._contar(items_dto, EstadoItemCotizacion.APROBADO)
        rechazados = self._contar(items_dto, EstadoItemCotizacion.RECHAZADO)

        return SolicitudCotizacionDTO(
            id_solicitud=agregado.solicitud.id_solicitud,
            id_pedido=agregado.solicitud.pedido_id,
            estado=agregado.solicitud.estado.value,
            fecha_creacion=agregado.solicitud.fecha_creacion,
            items=items_dto,
            total_items=len(items_dto),
            items_pendientes=pendientes,
            items_aprobados=aprobados,
            items_rechazados=rechazados,
            confirmaciones=(
                [self._a_dto_confirmacion(c) for c in self._repo_confirmacion.listar_por_solicitud(id_solicitud)]
                if self._repo_confirmacion else []
            ),
        )

    def listar_solicitudes(self, id_pedido: Optional[int] = None,
                           estado: Optional[str] = None) -> List[SolicitudCotizacionDTO]:
        return [
            self.obtener_solicitud(s.id_solicitud)
            for s in self._repo_cotizacion.listar_solicitudes(id_pedido=id_pedido, estado=estado)
        ]

    def eliminar_solicitud_vacia(self, id_solicitud: int) -> None:
        """Elimina únicamente un borrador que todavía no contiene productos."""
        with self._uow.atomic():
            solicitud = self._repo_cotizacion.obtener_solicitud(id_solicitud)
            if not solicitud:
                raise SolicitudNoEncontradaError()
            detalle = self.obtener_solicitud(id_solicitud)
            if solicitud.estado != EstadoSolicitud.BORRADOR or detalle.total_items:
                raise OperacionNoPermitidaError(
                    "Solo se puede eliminar una cotización en borrador y sin productos."
                )
            self._repo_cotizacion.eliminar_solicitud(id_solicitud)

    def eliminar_item_borrador(self, id_item: int) -> None:
        """Quita un producto antes de que la cotización sea enviada al agente."""
        with self._uow.atomic():
            item = self._repo_cotizacion.obtener_item(id_item)
            if not item:
                raise ItemCotizacionNoEncontradoError()
            if item.solicitud_id is None:
                raise OperacionNoPermitidaError("El producto no pertenece a una cotización.")
            solicitud = self._repo_cotizacion.obtener_solicitud(item.solicitud_id)
            if not solicitud or solicitud.estado != EstadoSolicitud.BORRADOR:
                raise OperacionNoPermitidaError(
                    "Solo se pueden quitar productos de una cotización en borrador."
                )
            self._repo_cotizacion.eliminar_item(id_item)

    def cerrar_solicitud(self, id_solicitud: int, usuario_id: int) -> ResultadoCierreSolicitudDTO:
        """Cierra la solicitud y genera una confirmación si hubo aprobaciones."""
        with self._uow.atomic():
            solicitud = self._repo_cotizacion.obtener_solicitud(
                id_solicitud, bloquear=True
            )
            if not solicitud:
                raise SolicitudNoEncontradaError()
            if solicitud.esta_cerrada():
                confirmaciones = self._repo_confirmacion.listar_por_solicitud(
                    id_solicitud
                ) if self._repo_confirmacion else []
                confirmacion = (
                    self._a_dto_confirmacion(confirmaciones[-1])
                    if confirmaciones else None
                )
                return ResultadoCierreSolicitudDTO(
                    solicitud=self.obtener_solicitud(id_solicitud),
                    confirmacion=confirmacion,
                    mensaje="La solicitud ya estaba cerrada; no se duplicó la confirmación.",
                )

            detalle = self.obtener_solicitud(id_solicitud)
            if not detalle.items:
                raise OperacionNoPermitidaError("La solicitud no tiene productos.")
            if detalle.items_pendientes:
                raise OperacionNoPermitidaError(
                    "Todos los productos deben estar aprobados o rechazados antes de cerrar."
                )

            confirmacion = None
            if detalle.items_aprobados:
                if not self._repo_confirmacion or not self._pdf_confirmacion:
                    raise RuntimeError("El generador de confirmaciones no está configurado.")
                pedido = self._obtener_pedido(solicitud.pedido_id)
                numero = self._repo_confirmacion.siguiente_numero(pedido.id_pedido)
                contenido = self._crear_snapshot_confirmacion(detalle, pedido, usuario_id)
                archivo_url = self._pdf_confirmacion.generar(contenido, numero, 1)
                creada = self._repo_confirmacion.crear(
                    id_pedido=pedido.id_pedido,
                    id_solicitud=id_solicitud,
                    numero=numero,
                    version=1,
                    estado=EstadoConfirmacionCotizacion.GENERADA.value,
                    token_publico=self._token.generar(),
                    fecha_expiracion=self._reloj.ahora() + timedelta(days=30),
                    archivo_url=archivo_url,
                    contenido=contenido,
                    usuario_id=usuario_id,
                )
                confirmacion = self._a_dto_confirmacion(creada)

            self._repo_envio.invalidar_tokens_de_solicitud(id_solicitud)
            self._repo_cotizacion.actualizar_solicitud(
                id_solicitud, estado=EstadoSolicitud.CERRADA.value
            )
        mensaje = (
            "Solicitud cerrada y confirmación generada."
            if confirmacion else
            "Solicitud cerrada sin confirmación porque todos los productos fueron rechazados."
        )
        return ResultadoCierreSolicitudDTO(
            solicitud=self.obtener_solicitud(id_solicitud),
            confirmacion=confirmacion,
            mensaje=mensaje,
        )

    # ─── Ítems a cotizar ───────────────────────────────────────────────────────

    def registrar_item(self, dto: RegistrarItemCotizacionDTO) -> ItemCotizacionDTO:
        """
        Registra un ítem a cotizar sobre una línea que ya existe.

        Los tres casos del spec se atienden acá de la misma forma; lo que cambia entre
        ellos es el efecto de la aprobación, que aplica `_aplicar_aprobacion`:

          · `nuevo_producto`   → al aprobar se le pone precio y proveedor a la línea.
          · `aumento_cantidad` → al aprobar se suma `cantidad_adicional`, sin tocar
                                 el precio ya acordado.
          · `recotizacion`     → al approving se crea una ronda nueva con el precio
                                 vigente, sin sobrescribir la anterior.

        `registro_directo` NO se crea por esta vía: lo genera el paso a gestión con el
        agente, porque su precio ya está acordado y no espera respuesta de nadie.
        """
        if dto.tipo == TipoItemCotizacion.REGISTRO_DIRECTO.value:
            raise OperacionNoPermitidaError(
                "El tipo 'registro_directo' solo lo genera el paso a gestión con el "
                "agente; no se registra a mano."
            )

        linea = self._repo_pedido.obtener_linea(dto.id_linea)
        if not linea:
            raise LineaNoEncontradaError()

        pedido = self._obtener_pedido(linea.pedido_id)

        if dto.tipo == TipoItemCotizacion.NUEVO_PRODUCTO.value:
            if not linea.agregada_post_gestion:
                raise OperacionNoPermitidaError(
                    "Un producto del armado original no puede registrarse como nuevo; "
                    "use aumento de cantidad o recotización."
                )
        elif linea.estado_incorporacion != EstadoIncorporacionLinea.APROBADA.value:
            raise OperacionNoPermitidaError(
                "Una línea pendiente de incorporación primero debe cotizarse como producto nuevo."
            )

        solicitud = None
        if dto.id_solicitud is not None:
            solicitud = self._repo_cotizacion.obtener_solicitud(dto.id_solicitud)
            if not solicitud:
                raise SolicitudNoEncontradaError()
            # La solicitud tiene que ser del MISMO pedido que la línea. Sin esta
            # comprobación se podría meter la línea de un pedido en la solicitud de
            # otro, y la aprobación aplicaría el precio en el lugar equivocado.
            if solicitud.pedido_id != pedido.id_pedido:
                raise OperacionNoPermitidaError(
                    "La solicitud pertenece a otro pedido que el de la línea cotizada."
                )
            validar_solicitud_editable(solicitud)
            if solicitud.estado != EstadoSolicitud.BORRADOR:
                raise OperacionNoPermitidaError(
                    "Solo se pueden agregar productos mientras la cotización está en borrador."
                )

        validar_creacion_item(pedido, solicitud)

        # Validar antes de persistir. Si se comprobara después, un aumento sin
        # cantidad quedaría guardado aunque la operación terminara con un 422.
        validar_item_para_cotizar(
            ItemCotizacionEntidad(
                id_item=None,
                solicitud_id=dto.id_solicitud,
                linea_pedido_id=dto.id_linea,
                tipo=TipoItemCotizacion(dto.tipo),
                cantidad_adicional=dto.cantidad_adicional,
            )
        )

        item = self._repo_cotizacion.crear_item(
            id_linea=dto.id_linea,
            tipo=dto.tipo,
            id_solicitud=dto.id_solicitud,
            cantidad_adicional=dto.cantidad_adicional,
        )

        return self._obtener_item_dto(item.id_item)

    def registrar_item_suelto(self, id_linea: int, tipo: str,
                              cantidad_adicional: Optional[Decimal] = None) -> ItemCotizacionDTO:
        """
        Crea un ítem sin solicitud, para mandarlo a cotizar por separado.

        Es el camino para cuando la dueña quiere cotizar una sola cosa y no ensuciar
        una solicitud de grupo.
        """
        return self.registrar_item(
            RegistrarItemCotizacionDTO(
                id_linea=id_linea,
                tipo=tipo,
                id_solicitud=None,
                cantidad_adicional=cantidad_adicional,
            )
        )

    # ─── Envío al agente ───────────────────────────────────────────────────────

    def enviar_solicitud(self, dto: EnviarSolicitudDTO) -> ResultadoEnvioDTO:
        """
        Genera el acceso público de un solo uso para representarlo como código QR.

        El sistema no envía correos al agente. La propietaria descarga el QR y lo
        comparte por WeChat. El token aleatorio de la URL es lo único que autoriza al
        agente a responder sin una cuenta del sistema.
        """
        if dto.metodo != MetodoEnvio.LINK_MANUAL.value:
            raise OperacionNoPermitidaError(
                "La cotización solo puede compartirse mediante un código QR."
            )

        with self._uow.atomic():
            solicitud = self._repo_cotizacion.obtener_solicitud(dto.id_solicitud)
            if not solicitud:
                raise SolicitudNoEncontradaError()
            if solicitud.esta_cerrada():
                raise OperacionNoPermitidaError(
                    "La solicitud está cerrada: no se puede reenviar al agente."
                )

            agregado = self._repo_cotizacion.obtener_solicitud_con_items(dto.id_solicitud)
            if not agregado.items:
                raise OperacionNoPermitidaError(
                    "La solicitud no tiene ítems: no hay nada que enviar al agente."
                )
            if not any(
                item.estado_item == EstadoItemCotizacion.PENDIENTE
                for item in agregado.items
            ):
                raise OperacionNoPermitidaError(
                    "La cotización ya está resuelta. Ciérrela para conservarla en el historial."
                )

            ahora = self._reloj.ahora()
            expiracion = ahora + timedelta(hours=dto.horas_validez)
            token = self._token.generar()
            url_formulario = self._armar_url(token)

            envio = self._repo_envio.crear_envio(
                id_solicitud=dto.id_solicitud,
                metodo=dto.metodo,
                token_formulario=token,
                fecha_expiracion=expiracion,
            )

            # La solicitud queda `enviada` solo si estaba en `borrador`. Si ya estaba
            # `cotizada` porque el agente respondió de a medias, reenviarla la deja
            # como estaba: la nueva ida no borra lo que ya se sabe.
            if solicitud.estado == EstadoSolicitud.BORRADOR:
                self._repo_cotizacion.actualizar_solicitud(
                    dto.id_solicitud, estado=EstadoSolicitud.ENVIADA.value
                )

        return ResultadoEnvioDTO(
            id_envio=envio.id_envio,
            metodo=envio.metodo.value,
            token_formulario=token,
            url_formulario=url_formulario,
            fecha_expiracion=expiracion,
            cantidad_items=len(agregado.items),
            correo_enviado=False,
            email_destino=None,
        )

    def _armar_url(self, token: str) -> str:
        """
        Arma el enlace del formulario con el token en la ruta, no en la query.

        En la query el token acabaría en los logs de acceso del servidor y en el
        historial del navegador del agente. Un enlace de un solo uso queda en la URL
        de todas formas, y así no se conserva en un log al que tiene acceso gente que
        no debería verlo.
        """
        return "%s/%s" % (self._url_base.rstrip("/"), quote(token, safe=""))

    # ─── Formulario público del agente ─────────────────────────────────────────

    def abrir_formulario_agente(self, token: str) -> FormularioCotizacionDTO:
        """
        Abre el formulario con el token. Endpoint PÚBLICO: el agente no se autentica.

        La única autorización es el token, así que la validación tiene que cubrir los
        tres motivos de rechazo —usado, expirado o solicitud cerrada— antes de
        devolver cualquier dato del pedido.

        El enlace es de la solicitud COMPLETA, sin filtrar por ítems: si el agente
        viera solo una parte no podría saber qué se está cotizando y qué no.
        """
        envio = self._repo_envio.obtener_envio_por_token(token)
        if not envio:
            raise TokenInvalidoError()

        ahora = self._reloj.ahora()
        validar_token_envio(envio.estado_token, envio.fecha_expiracion, ahora)

        solicitud = self._repo_cotizacion.obtener_solicitud(envio.solicitud_id)
        if not solicitud or solicitud.esta_cerrada():
            raise TokenInvalidoError("Este enlace ya no es válido.")

        pedido = self._repo_pedido.obtener_por_id(solicitud.pedido_id)

        items = []
        for item in self._repo_cotizacion.obtener_solicitud_con_items(envio.solicitud_id).items:
            linea = self._repo_pedido.obtener_linea(item.linea_pedido_id)
            items.append(
                ItemCotizacionFormularioDTO(
                    id_item=item.id_item,
                    descripcion=self._describir_linea(linea),
                    tipo=item.tipo.value,
                    cantidad_actual=linea.cantidad if linea else None,
                    cantidad_adicional=item.cantidad_adicional,
                    precio_referencia_rmb=(
                        self._repo_pedido.obtener_referencia_precio_mas_reciente(
                            item.linea_pedido_id
                        )
                    ),
                )
            )

        return FormularioCotizacionDTO(
            id_solicitud=solicitud.id_solicitud,
            numero_pedido=pedido.numero_pedido if pedido else None,
            nota_destino=pedido.nota_destino if pedido else None,
            fecha_expiracion=envio.fecha_expiracion,
            items=items,
        )

    def registrar_respuesta_agente(self, dto: ResponderFormularioDTO) -> dict:
        """
        Registra la respuesta del agente enviada desde el formulario público y
        consume el token.

        Endpoint PÚBLICO. Todo va en una transacción porque registrar las respuestas y
        luego invalidar el token es atómico: si la tercera falla, el token tiene que
        seguir activo para que el agente reintente sin perder las dos primeras.

        El token se marca `usado` al final aunque la solicitud quede responded, y
        siempre: es de un solo uso por definición, y dejarlo activo permitiría
        reescribir precios que ya se decidieron.
        """
        with self._uow.atomic():
            envio = self._repo_envio.obtener_envio_por_token(
                dto.token,
                bloquear=True,
            )
            if not envio:
                raise TokenInvalidoError()

            ahora = self._reloj.ahora()
            # Se valida antes de escribir nada: un token usado o vencido no registra
            # ni una respuesta parcial.
            validar_token_envio(envio.estado_token, envio.fecha_expiracion, ahora)

            if not dto.respuestas:
                raise CampoObligatorioError("respuestas")

            solicitud = self._repo_cotizacion.obtener_solicitud(envio.solicitud_id)
            if not solicitud or solicitud.esta_cerrada():
                raise TokenInvalidoError("Este enlace ya no es válido.")

            rondas = self._registrar_rondas(
                dto.respuestas,
                id_solicitud_esperada=envio.solicitud_id,
                fecha_default=ahora.date(),
            )

            self._repo_envio.actualizar_envio(
                envio.id_envio, estado_token=EstadoTokenFormulario.USADO.value
            )
            if solicitud.estado in (
                EstadoSolicitud.BORRADOR.value,
                EstadoSolicitud.ENVIADA.value,
            ):
                self._repo_cotizacion.actualizar_solicitud(
                    solicitud.id_solicitud, estado=EstadoSolicitud.COTIZADA.value
                )

        return {
            "id_solicitud": envio.solicitud_id,
            "rondas_registradas": len(rondas),
            "respuestas": [
                {
                    "id_item": id_item,
                    "id_ronda": ronda.id_ronda,
                    "precio_unitario_rmb": ronda.precio_unitario_rmb,
                }
                for id_item, ronda in rondas
            ],
        }

    def registrar_respuesta_manual(self, respuestas: List[RegistrarRespuestaItemDTO]) -> dict:
        """
        Registra la respuesta que la dueña transcribe de lo que el agente le dijo.

        Mismo camino que el formulario pero con `via_respuesta = manual`. La vía queda
        guardada porque más adelante hay que poder distinguir de dónde salió cada
        precio.
        """
        via_defecto = ViaRespuestaCotizacion.MANUAL.value
        normalizadas = [
            RegistrarRespuestaItemDTO(
                id_item=respuesta.id_item,
                precio_unitario_rmb=respuesta.precio_unitario_rmb,
                proveedor_id=respuesta.proveedor_id,
                proveedor_texto=respuesta.proveedor_texto,
                foto_producto=respuesta.foto_producto,
                disponibilidad=respuesta.disponibilidad,
                comentario_agente=respuesta.comentario_agente,
                via_respuesta=via_defecto,
                fecha_respuesta=respuesta.fecha_respuesta,
            )
            for respuesta in respuestas
        ]

        with self._uow.atomic():
            rondas = self._registrar_rondas(
                normalizadas,
                id_solicitud_esperada=None,
                fecha_default=self._reloj.ahora().date(),
            )

        return {
            "rondas_registradas": len(rondas),
            "respuestas": [
                {
                    "id_item": id_item,
                    "id_ronda": ronda.id_ronda,
                    "precio_unitario_rmb": ronda.precio_unitario_rmb,
                }
                for id_item, ronda in rondas
            ],
        }

    def _registrar_rondas(self, respuestas, id_solicitud_esperada, fecha_default) -> List[tuple]:
        """
        Crea una ronda por respuesta, sin sobrescribir las anteriores.

        Devuelve una lista de tuplas `(id_item, ronda)`. El `id_item` viaja junto a la
        ronda porque la entidad de la ronda no lo expone y sin él el resumen de
        respuesta no podría decir qué ítem quedó con qué precio.

        `id_solicitud_esperada` es el control anti-abuso del formulario público: si se
        espera una solicitud concreta, un ítem de otra se rechaza. En el registro
        manual vale `None` porque ahí la dueña puede registrar precios de varias
        solicitudes mezcladas.
        """
        rondas = []
        for respuesta in respuestas:
            item = self._repo_cotizacion.obtener_item(respuesta.id_item)
            if not item:
                raise ItemCotizacionNoEncontradoError()
            if (
                id_solicitud_esperada is not None
                and item.solicitud_id != id_solicitud_esperada
            ):
                raise TokenInvalidoError("Este enlace ya no es válido.")

            if respuesta.disponibilidad == "disponible":
                validar_precio(respuesta.precio_unitario_rmb)

            ronda = self._repo_cotizacion.crear_ronda(
                id_item=item.id_item,
                numero_ronda=self._repo_pedido.siguiente_numero_ronda(item.id_item),
                precio_unitario_rmb=respuesta.precio_unitario_rmb,
                via_respuesta=respuesta.via_respuesta,
                proveedor_id=respuesta.proveedor_id,
                proveedor_texto=respuesta.proveedor_texto,
                foto_producto=respuesta.foto_producto,
                disponibilidad=respuesta.disponibilidad,
                comentario_agente=respuesta.comentario_agente,
                fecha_respuesta=respuesta.fecha_respuesta or fecha_default,
                decision=DecisionRonda.PENDIENTE.value,
            )
            rondas.append((item.id_item, ronda))
        return rondas

    # ─── Decisiones de la dueña ────────────────────────────────────────────────

    def convertir_a_compra_separada(
        self, id_item: int, usuario_id: int
    ) -> ItemCotizacionDTO:
        """Convierte un aumento con otro precio en una línea nueva aprobada.

        La ronda recibida permanece en el mismo ítem. Solo cambia la línea sobre la
        que se aplica la decisión, de modo que el producto original conserva cantidad
        y precio mientras la cantidad adicional queda registrada con su propio costo.
        """
        with self._uow.atomic():
            item = self._repo_cotizacion.obtener_item(id_item)
            if not item:
                raise ItemCotizacionNoEncontradoError()
            validar_item_a_aprobar(item)
            if item.tipo != TipoItemCotizacion.AUMENTO_CANTIDAD:
                raise OperacionNoPermitidaError(
                    "Solo un aumento de cantidad puede convertirse en compra separada."
                )

            linea_original = self._repo_pedido.obtener_linea(item.linea_pedido_id)
            if not linea_original:
                raise LineaNoEncontradaError()
            ronda = self._repo_cotizacion.ultima_ronda_pendiente(item.id_item)
            if not ronda or ronda.disponibilidad != "disponible":
                raise ItemNoAprobableError(
                    "El aumento necesita una respuesta disponible antes de separarlo."
                )
            validar_precio(ronda.precio_unitario_rmb)
            if linea_original.precio_unitario_rmb == ronda.precio_unitario_rmb:
                raise OperacionNoPermitidaError(
                    "El precio no cambió; este aumento puede aprobarse sobre la línea existente."
                )
            if not item.cantidad_adicional or item.cantidad_adicional <= 0:
                raise CampoObligatorioError("cantidad_adicional")

            proveedor_id = (
                ronda.proveedor_id
                if ronda.proveedor_id is not None
                else linea_original.proveedor_id
            )
            proveedor_texto = (
                (ronda.proveedor_texto or "").strip()
                or (linea_original.proveedor_texto or "").strip()
            )
            linea_nueva = self._repo_pedido.crear_linea(
                id_pedido=linea_original.pedido_id,
                producto_id=linea_original.producto_id,
                descripcion_nueva=linea_original.descripcion_nueva,
                proveedor_id=proveedor_id,
                proveedor_texto="" if proveedor_id is not None else proveedor_texto,
                indicaciones_compra=linea_original.indicaciones_compra,
                cantidad=item.cantidad_adicional,
                agregada_post_gestion=True,
                estado_incorporacion=EstadoIncorporacionLinea.PENDIENTE.value,
            )
            self._repo_cotizacion.convertir_item_a_producto_nuevo(
                item.id_item, linea_nueva.id_linea
            )

            resultado = self.decidir_item(
                DecidirItemDTO(
                    id_item=item.id_item,
                    aprobar=True,
                    cantidad_final=item.cantidad_adicional,
                    unidad=linea_original.unidad_texto or "unidades",
                    precio_unitario_rmb=ronda.precio_unitario_rmb,
                    proveedor_id=proveedor_id,
                    proveedor_texto="" if proveedor_id is not None else proveedor_texto,
                    observacion=(
                        "Compra separada de la línea #%s por cambio de precio."
                        % linea_original.id_linea
                    ),
                ),
                usuario_id=usuario_id,
            )
            self._repo_historial.registrar(
                id_pedido=linea_original.pedido_id,
                descripcion_cambio=(
                    "El aumento del ítem #%s se registró como compra separada: "
                    "línea original #%s, nueva línea #%s."
                    % (item.id_item, linea_original.id_linea, linea_nueva.id_linea)
                ),
                origen_cambio=OrigenCambio.COTIZACION_POSTERIOR.value,
                usuario_id=usuario_id,
            )
            return resultado

    def decidir_item(self, dto: DecidirItemDTO, usuario_id: int) -> ItemCotizacionDTO:
        """
        Aprueba o rechaza UN ítem. Nunca en bloque.

        Aprobar un `aumento_cantidad` suma `cantidad_adicional` sin cambiar el precio.
        Si el agente ofrece otro precio, corresponde registrarlo como una compra
        separada para no mezclar costos distintos en la misma línea.

        Rechazar no toca la línea. Un rechazo significa "no me sirve este precio", no
        "dejemos de pedir este producto". La línea sigue como estaba y hace falta una
        ronda nueva para volver a intentarlo.
        """
        with self._uow.atomic():
            item = self._repo_cotizacion.obtener_item(dto.id_item)
            if not item:
                raise ItemCotizacionNoEncontradoError()
            validar_item_a_aprobar(item)

            linea = self._repo_pedido.obtener_linea(item.linea_pedido_id)
            if not linea:
                raise LineaNoEncontradaError()

            ronda = self._repo_cotizacion.ultima_ronda_pendiente(item.id_item)
            if not ronda:
                raise ItemNoAprobableError(
                    "Este ítem no tiene respuesta del agente: no hay nada que aprobar."
                )
            if ronda.decision != DecisionRonda.PENDIENTE:
                raise ItemNoAprobableError(
                    "La ronda %s de este ítem ya fue decidida." % ronda.numero_ronda
                )

            if dto.aprobar:
                if ronda.disponibilidad != "disponible":
                    raise ItemNoAprobableError(
                        "El agente indicó que el producto no está disponible."
                    )
                cantidad_antes = linea.cantidad
                precio_antes = linea.precio_unitario_rmb
                cantidad_final = dto.cantidad_final
                if cantidad_final is None:
                    cantidad_final = (
                        (linea.cantidad or Decimal("0")) + (item.cantidad_adicional or Decimal("0"))
                        if item.tipo == TipoItemCotizacion.AUMENTO_CANTIDAD
                        else linea.cantidad
                    )
                if not cantidad_final or cantidad_final <= 0:
                    raise CampoObligatorioError("cantidad_final")
                if item.tipo == TipoItemCotizacion.AUMENTO_CANTIDAD and cantidad_final <= (linea.cantidad or Decimal("0")):
                    raise OperacionNoPermitidaError("La cantidad final debe ser mayor que la cantidad actual.")
                if item.tipo == TipoItemCotizacion.RECOTIZACION and cantidad_final != linea.cantidad:
                    raise OperacionNoPermitidaError("Una recotización no puede cambiar la cantidad del producto.")
                precio_aprobado = dto.precio_unitario_rmb or ronda.precio_unitario_rmb
                validar_precio(precio_aprobado)
                unidad = (dto.unidad or linea.unidad_texto or "unidades").strip()
                proveedor_texto = (dto.proveedor_texto or ronda.proveedor_texto or "").strip()
                proveedor_id = dto.proveedor_id if dto.proveedor_id is not None else ronda.proveedor_id
                self._aplicar_aprobacion(
                    item, linea, ronda, cantidad_final, precio_aprobado,
                    unidad, proveedor_id, proveedor_texto,
                )
                linea_actualizada = self._repo_pedido.obtener_linea(item.linea_pedido_id)
                self._repo_cotizacion.actualizar_item(
                    item.id_item,
                    estado_item=EstadoItemCotizacion.APROBADO.value,
                    cantidad_antes_aprobacion=cantidad_antes,
                    cantidad_despues_aprobacion=linea_actualizada.cantidad,
                    precio_antes_aprobacion=precio_antes,
                    precio_despues_aprobacion=precio_aprobado,
                    unidad_aprobada=unidad,
                    proveedor_aprobado_texto=proveedor_texto or None,
                    observacion_aprobacion=(dto.observacion or "").strip() or None,
                    fecha_decision=self._reloj.ahora(),
                )
                if item.tipo == TipoItemCotizacion.NUEVO_PRODUCTO:
                    self._repo_pedido.actualizar_linea(
                        item.linea_pedido_id,
                        estado_incorporacion=EstadoIncorporacionLinea.APROBADA.value,
                    )
                self._repo_cotizacion.actualizar_ronda(
                    ronda.id_ronda, decision=DecisionRonda.APROBADO.value
                )
                descripcion = (
                    "Ítem #%s aprobado (%s) a %s RMB."
                    % (item.id_item, item.tipo.value, ronda.precio_unitario_rmb)
                )
            else:
                motivo = (dto.motivo_rechazo or "").strip()
                if not motivo:
                    raise CampoObligatorioError("motivo_rechazo")
                self._repo_cotizacion.actualizar_item(
                    item.id_item,
                    estado_item=EstadoItemCotizacion.RECHAZADO.value,
                    motivo_rechazo=motivo,
                    fecha_decision=self._reloj.ahora(),
                )
                if item.tipo == TipoItemCotizacion.NUEVO_PRODUCTO:
                    self._repo_pedido.actualizar_linea(
                        item.linea_pedido_id,
                        estado_incorporacion=EstadoIncorporacionLinea.RECHAZADA.value,
                    )
                self._repo_cotizacion.actualizar_ronda(
                    ronda.id_ronda, decision=DecisionRonda.RECHAZADO.value
                )
                descripcion = (
                    "Ítem #%s rechazado (%s). Motivo: %s. Para reintentarlo hay que "
                    "generar una ronda nueva." % (item.id_item, item.tipo.value, motivo)
                )

            self._repo_historial.registrar(
                id_pedido=linea.pedido_id,
                descripcion_cambio=descripcion,
                origen_cambio=OrigenCambio.COTIZACION_POSTERIOR.value,
                usuario_id=usuario_id,
            )

        return self._obtener_item_dto(dto.id_item)

    def actualizar_aprobacion(self, dto: DecidirItemDTO, usuario_id: int) -> ItemCotizacionDTO:
        """Corrige una aprobación mientras su cotización aún no tenga confirmación."""
        with self._uow.atomic():
            item = self._repo_cotizacion.obtener_item(dto.id_item)
            if not item or item.estado_item != EstadoItemCotizacion.APROBADO:
                raise ItemNoAprobableError("Solo se puede editar una decisión aprobada.")
            if item.solicitud_id is None:
                raise OperacionNoPermitidaError("Un registro directo no se edita desde cotizaciones.")
            solicitud = self._repo_cotizacion.obtener_solicitud(item.solicitud_id)
            if not solicitud or solicitud.estado == EstadoSolicitud.CERRADA:
                raise OperacionNoPermitidaError("La cotización ya está cerrada.")
            if self._repo_confirmacion and self._repo_confirmacion.listar_por_solicitud(item.solicitud_id):
                raise OperacionNoPermitidaError("La aprobación ya forma parte de una confirmación.")
            posteriores = [
                otro for otro in self._repo_cotizacion.listar_items_por_linea(item.linea_pedido_id)
                if otro.id_item > item.id_item and otro.estado_item == EstadoItemCotizacion.APROBADO
            ]
            if posteriores:
                raise OperacionNoPermitidaError("Existe una aprobación posterior para este producto.")
            linea = self._repo_pedido.obtener_linea(item.linea_pedido_id)
            ronda = self._repo_cotizacion.ultima_ronda_pendiente(item.id_item)
            if not linea or not ronda:
                raise ItemNoAprobableError("No se encontró la respuesta aprobada.")
            cantidad_final = dto.cantidad_final or item.cantidad_despues_aprobacion
            base = item.cantidad_antes_aprobacion or Decimal("0")
            if not cantidad_final or cantidad_final <= 0:
                raise CampoObligatorioError("cantidad_final")
            if item.tipo == TipoItemCotizacion.AUMENTO_CANTIDAD and cantidad_final <= base:
                raise OperacionNoPermitidaError("La cantidad final debe ser mayor que la cantidad anterior.")
            if item.tipo == TipoItemCotizacion.RECOTIZACION and cantidad_final != linea.cantidad:
                raise OperacionNoPermitidaError("Una recotización no puede cambiar la cantidad.")
            precio = dto.precio_unitario_rmb or item.precio_despues_aprobacion or ronda.precio_unitario_rmb
            validar_precio(precio)
            unidad = (dto.unidad or item.unidad_aprobada or linea.unidad_texto or "unidades").strip()
            proveedor_texto = (dto.proveedor_texto or item.proveedor_aprobado_texto or ronda.proveedor_texto or "").strip()
            proveedor_id = dto.proveedor_id if dto.proveedor_id is not None else ronda.proveedor_id
            self._aplicar_aprobacion(item, linea, ronda, cantidad_final, precio, unidad, proveedor_id, proveedor_texto)
            self._repo_cotizacion.actualizar_item(
                item.id_item,
                cantidad_despues_aprobacion=cantidad_final,
                precio_despues_aprobacion=precio,
                unidad_aprobada=unidad,
                proveedor_aprobado_texto=proveedor_texto or None,
                observacion_aprobacion=(dto.observacion or item.observacion_aprobacion or "").strip() or None,
            )
            self._repo_historial.registrar(
                id_pedido=linea.pedido_id,
                descripcion_cambio="Se actualizó la decisión aprobada del ítem #%s." % item.id_item,
                origen_cambio=OrigenCambio.COTIZACION_POSTERIOR.value,
                usuario_id=usuario_id,
            )
        return self._obtener_item_dto(dto.id_item)

    def _aplicar_aprobacion(self, item, linea, ronda, cantidad_final, precio_aprobado,
                            unidad, proveedor_id, proveedor_texto) -> None:
        """
        Aplica sobre la línea el efecto de aprobar el ítem.

        Cada tipo toca columnas distintas, y por eso se distinguen acá. Lo que NO
        ocurre en ninguno de los tres casos es borrar la ronda anterior: el historial
        de precios se conserva siempre.
        """
        campos = {}

        if item.tipo in (TipoItemCotizacion.AUMENTO_CANTIDAD, TipoItemCotizacion.NUEVO_PRODUCTO):
            campos["cantidad"] = cantidad_final
        if item.tipo == TipoItemCotizacion.AUMENTO_CANTIDAD:
            if linea.precio_unitario_rmb != precio_aprobado:
                raise OperacionNoPermitidaError(
                    "El precio del aumento es diferente. Regístralo como una compra "
                    "con condiciones diferentes para conservar ambos costos."
                )
        else:
            # Producto nuevo y recotización sí fijan el precio vigente. Las rondas
            # anteriores permanecen disponibles como historial.
            campos["precio_unitario_rmb"] = precio_aprobado

        campos["unidad_texto"] = unidad

        if proveedor_id is not None:
            campos["proveedor_id"] = proveedor_id
            campos["proveedor_texto"] = ""
        elif proveedor_texto:
            # Sin proveedor vinculado se conserva la referencia textual. Nunca se crea
            # un proveedor automáticamente.
            campos["proveedor_texto"] = proveedor_texto

        if campos:
            self._repo_pedido.actualizar_linea(linea.id_linea, **campos)

    def re_registrar_item_para_recotizar(self, id_item: int) -> ItemCotizacionDTO:
        """
        Prepara una cotización nueva a partir de un ítem ya decidido.

        Un rechazo deja el ítem en `rechazado` y no se puede volver a decidir. Para
        Reintentarlo no reabre ni modifica la cotización anterior: crea un borrador
        independiente con un ítem del mismo tipo. Así el historial conserva cada ciclo.
        """
        item = self._repo_cotizacion.obtener_item(id_item)
        if not item:
            raise ItemCotizacionNoEncontradoError()
        if item.estado_item == EstadoItemCotizacion.PENDIENTE:
            raise ItemNoAprobableError(
                "Este ítem todavía está pendiente: no hace falta volver a cotizarlo."
            )

        if item.solicitud_id is None:
            raise OperacionNoPermitidaError(
                "El producto no pertenece a una cotización formal."
            )
        anterior = self._repo_cotizacion.obtener_solicitud(item.solicitud_id)
        if not anterior:
            raise SolicitudNoEncontradaError()
        validar_creacion_item(self._obtener_pedido(anterior.pedido_id), anterior)
        with self._uow.atomic():
            nueva_solicitud = self._repo_cotizacion.crear_solicitud(
                id_pedido=anterior.pedido_id,
                agente_compra_id=anterior.agente_compra_id,
            )
            nuevo = self._repo_cotizacion.crear_item(
                id_linea=item.linea_pedido_id,
                tipo=item.tipo.value,
                id_solicitud=nueva_solicitud.id_solicitud,
                cantidad_adicional=item.cantidad_adicional,
            )
            if item.tipo == TipoItemCotizacion.NUEVO_PRODUCTO:
                self._repo_pedido.actualizar_linea(
                    item.linea_pedido_id,
                    estado_incorporacion=EstadoIncorporacionLinea.PENDIENTE.value,
                )
        return self._obtener_item_dto(nuevo.id_item)

    # ─── Consultas de apoyo ────────────────────────────────────────────────────

    def listar_items_pendientes(self, id_pedido: int) -> List[ItemCotizacionDTO]:
        """
        Ítems sin decidir de un pedido: la cola de trabajo de la dueña.

        Cada uno trae su última ronda, que es la que hay que decidir.
        """
        self._obtener_pedido(id_pedido)
        pendientes = []
        for solicitud in self._repo_cotizacion.listar_solicitudes(id_pedido=id_pedido):
            for item in self.obtener_solicitud(solicitud.id_solicitud).items:
                if item.estado_item == EstadoItemCotizacion.PENDIENTE.value:
                    pendientes.append(item)
        return pendientes

    def total_items_pendientes(self, id_pedido: int) -> int:
        """Cuántas decisiones de cotización esperan a la dueña."""
        return len(self.listar_items_pendientes(id_pedido))

    # ─── Helpers privados ──────────────────────────────────────────────────────

    def marcar_confirmacion_enviada(self, id_confirmacion: int) -> ConfirmacionCotizacionDTO:
        if not self._repo_confirmacion:
            raise OperacionNoPermitidaError("Las confirmaciones no están configuradas.")
        confirmacion = self._repo_confirmacion.obtener(id_confirmacion)
        if not confirmacion:
            raise OperacionNoPermitidaError("La confirmación no existe.")
        if confirmacion["estado"] == EstadoConfirmacionCotizacion.ENVIADA.value:
            return self._a_dto_confirmacion(confirmacion)
        actualizada = self._repo_confirmacion.actualizar(
            id_confirmacion,
            estado=EstadoConfirmacionCotizacion.ENVIADA.value,
            fecha_envio=self._reloj.ahora(),
        )
        return self._a_dto_confirmacion(actualizada)

    def crear_nueva_version_confirmacion(
        self, id_confirmacion: int, nota_version: str, usuario_id: int
    ) -> ConfirmacionCotizacionDTO:
        with self._uow.atomic():
            return self._crear_nueva_version_confirmacion(
                id_confirmacion, nota_version, usuario_id
            )

    def _crear_nueva_version_confirmacion(
        self, id_confirmacion: int, nota_version: str, usuario_id: int
    ) -> ConfirmacionCotizacionDTO:
        """Genera una corrección nueva sin alterar el documento previo."""
        if not self._repo_confirmacion or not self._pdf_confirmacion:
            raise OperacionNoPermitidaError("Las confirmaciones no están configuradas.")
        anterior = self._repo_confirmacion.obtener(id_confirmacion)
        if not anterior:
            raise OperacionNoPermitidaError("La confirmación no existe.")
        nota = (nota_version or "").strip()
        if not nota:
            raise CampoObligatorioError("nota_version")
        if anterior.get("reemplazada_por_id"):
            raise OperacionNoPermitidaError(
                "Esta confirmación ya fue reemplazada; use la versión más reciente."
            )
        version = self._repo_confirmacion.siguiente_version(anterior["id_solicitud"])
        # La numeración anterior bloquea la solicitud. Se vuelve a leer el origen
        # dentro del mismo bloqueo para impedir dos ramas de reemplazo simultáneas.
        anterior = self._repo_confirmacion.obtener(id_confirmacion)
        if anterior.get("reemplazada_por_id"):
            raise OperacionNoPermitidaError(
                "Esta confirmación ya fue reemplazada; use la versión más reciente."
            )
        contenido = dict(anterior["contenido"])
        contenido["nota_version"] = nota
        contenido["fecha_generacion"] = self._reloj.ahora().isoformat()
        archivo_url = self._pdf_confirmacion.generar(contenido, anterior["numero"], version)
        nueva = self._repo_confirmacion.crear(
            id_pedido=anterior["id_pedido"], id_solicitud=anterior["id_solicitud"],
            numero=anterior["numero"], version=version,
            estado=EstadoConfirmacionCotizacion.GENERADA.value,
            token_publico=self._token.generar(),
            fecha_expiracion=self._reloj.ahora() + timedelta(days=30),
            archivo_url=archivo_url, contenido=contenido,
            reemplaza_id=id_confirmacion, nota_version=nota, usuario_id=usuario_id,
        )
        return self._a_dto_confirmacion(nueva)

    def abrir_confirmacion_publica(self, token: str) -> ConfirmacionCotizacionDTO:
        """Consulta de solo lectura; el enlace no acepta decisiones ni cambios."""
        if not self._repo_confirmacion:
            raise TokenInvalidoError()
        confirmacion = self._repo_confirmacion.obtener_por_token(token)
        if not confirmacion or self._reloj.ahora() > confirmacion["fecha_expiracion"]:
            raise TokenInvalidoError("Este enlace de confirmación venció o no es válido.")
        return self._a_dto_confirmacion(confirmacion)

    def _crear_snapshot_confirmacion(self, solicitud, pedido, usuario_id: int) -> dict:
        etiquetas = {
            "nuevo_producto": "Producto nuevo",
            "aumento_cantidad": "Aumento de cantidad",
            "recotizacion": "Recotización",
        }
        items = []
        for item in solicitud.items:
            if item.estado_item != EstadoItemCotizacion.APROBADO.value:
                continue
            ronda = item.ultima_ronda
            cantidad = (
                (item.cantidad_despues_aprobacion or Decimal("0"))
                - (item.cantidad_antes_aprobacion or Decimal("0"))
                if item.tipo == "aumento_cantidad"
                else (item.cantidad_despues_aprobacion or item.cantidad_linea)
            )
            precio = item.precio_despues_aprobacion or (
                ronda.precio_unitario_rmb if ronda else item.precio_actual_linea
            )
            proveedor = item.proveedor_aprobado_texto or ""
            if ronda:
                proveedor = proveedor or ronda.proveedor_texto or (
                    "Proveedor #%s" % ronda.proveedor_id if ronda.proveedor_id else ""
                )
            items.append({
                "id_item": item.id_item, "tipo": item.tipo,
                "tipo_etiqueta": etiquetas.get(item.tipo, item.tipo),
                "descripcion": item.descripcion_linea or "Producto",
                "cantidad_confirmada": str(cantidad or ""),
                "cantidad_antes": str(item.cantidad_antes_aprobacion or ""),
                "cantidad_despues": str(item.cantidad_despues_aprobacion or ""),
                "precio_confirmado_rmb": str(precio or ""),
                "precio_antes_rmb": str(item.precio_antes_aprobacion or ""),
                "proveedor": proveedor,
                "unidad": item.unidad_aprobada or "unidades",
                "observacion": item.observacion_aprobacion or "",
            })
        return {
            "id_pedido": pedido.id_pedido, "numero_pedido": pedido.numero_pedido,
            "id_solicitud": solicitud.id_solicitud,
            "fecha_generacion": self._reloj.ahora().isoformat(),
            "responsable": "Usuario #%s" % usuario_id,
            "items_aprobados": items,
        }

    @staticmethod
    def _a_dto_confirmacion(confirmacion: dict) -> ConfirmacionCotizacionDTO:
        return ConfirmacionCotizacionDTO(**confirmacion)

    def _obtener_pedido(self, id_pedido: int):
        pedido = self._repo_pedido.obtener_por_id(id_pedido)
        if not pedido:
            raise PedidoNoEncontradoError()
        return pedido

    def _obtener_item_dto(self, id_item: int) -> ItemCotizacionDTO:
        item = self._repo_cotizacion.obtener_item(id_item)
        if not item:
            raise ItemCotizacionNoEncontradoError()
        linea = self._repo_pedido.obtener_linea(item.linea_pedido_id)
        rondas = [
            self._a_dto_ronda(r) for r in self._repo_cotizacion.listar_rondas(item.id_item)
        ]
        return ItemCotizacionDTO(
            id_item=item.id_item,
            id_linea=item.linea_pedido_id,
            tipo=item.tipo.value,
            estado_item=item.estado_item.value,
            cantidad_adicional=item.cantidad_adicional,
            descripcion_linea=linea.descripcion_nueva if linea else None,
            cantidad_linea=linea.cantidad if linea else None,
            precio_actual_linea=linea.precio_unitario_rmb if linea else None,
            rondas=rondas,
            ultima_ronda=rondas[-1] if rondas else None,
            cantidad_antes_aprobacion=item.cantidad_antes_aprobacion,
            cantidad_despues_aprobacion=item.cantidad_despues_aprobacion,
            precio_antes_aprobacion=item.precio_antes_aprobacion,
            precio_despues_aprobacion=item.precio_despues_aprobacion,
            motivo_rechazo=item.motivo_rechazo,
            unidad_aprobada=item.unidad_aprobada,
            proveedor_aprobado_texto=item.proveedor_aprobado_texto,
            observacion_aprobacion=item.observacion_aprobacion,
            fecha_decision=item.fecha_decision,
        )

    def _describir_linea(self, linea) -> str:
        """Texto que ve el agente. Nunca devuelve una línea en blanco."""
        if linea is None:
            return "Línea no encontrada"
        if linea.descripcion_nueva:
            return linea.descripcion_nueva
        if linea.producto_id:
            return "Producto #%s" % linea.producto_id
        return "Línea sin descripción"

    def _contar(self, items, estado) -> int:
        return sum(1 for i in items if i.estado_item == estado.value)

    def _a_dto_ronda(self, ronda) -> RondaDTO:
        return RondaDTO(
            id_ronda=ronda.id_ronda,
            numero_ronda=ronda.numero_ronda,
            precio_unitario_rmb=ronda.precio_unitario_rmb,
            decision=ronda.decision.value,
            disponibilidad=ronda.disponibilidad,
            comentario_agente=ronda.comentario_agente,
            proveedor_id=ronda.proveedor_id,
            proveedor_texto=ronda.proveedor_texto,
            foto_producto=ronda.foto_producto,
            via_respuesta=ronda.via_respuesta.value,
            fecha_respuesta=ronda.fecha_respuesta,
        )
