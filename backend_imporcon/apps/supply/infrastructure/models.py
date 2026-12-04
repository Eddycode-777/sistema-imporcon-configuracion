"""
Modelos Django ORM del Módulo de Abastecimiento e Importaciones — IMPORCON S.R.L.

Define las tablas del ciclo Pedido + Cotización, la importación temporal y la
recepción. Los nombres de tabla (Meta.db_table) coinciden con el documento.

IMPORTANTE: Esta capa es la única que puede usar Django ORM.
Los servicios de Application nunca importan desde este archivo.

Las referencias a Producto y Grupo de cartón son claves foráneas reales. El módulo
conserva solamente sus identificadores en las entidades de dominio para no acoplar
Application al ORM de los módulos vecinos.
"""

from django.db import models
from django.db.models.functions import Lower

from apps.security.infrastructure.models import ModeloUsuario
from apps.catalog.infrastructure.models import ModeloProducto
from apps.supply.domain.constants import (
    DecisionRonda,
    EstadoCumplimiento,
    EstadoItemCotizacion,
    EstadoIncorporacionLinea,
    EstadoConfirmacionCotizacion,
    EstadoLinea,
    EstadoPlanificacionLinea,
    EstadoPedido,
    EstadoSolicitud,
    EstadoTokenFormulario,
    EtiquetaAvance,
    MetodoEnvio,
    OrigenCambio,
    TipoItemCotizacion,
    TipoFuenteExcel,
    EstadoRecepcion,
    TipoIncidencia,
    EstadoResolucionIncidencia,
    EstadoRegistroIncidencia,
    AccionHistorialRecepcion,
    DecisionConciliacion,
    ViaRespuestaCotizacion,
)


def _opciones(enum):
    """Convierte un Enum del dominio en el formato `choices` de Django."""
    return [(e.value, e.value) for e in enum]


# ─── Catálogos base ───────────────────────────────────────────────────────────

class ModeloAgenteCompra(models.Model):
    """
    Tabla: agente_compra — Intermediaria en China.

    No es un proveedor: cotiza, coordina y responde. Es una entidad aparte porque
    su rol en el flujo es distinto al de la tienda que vende.
    """

    id_agente = models.AutoField(primary_key=True)
    nombre = models.CharField(max_length=150)
    empresa = models.CharField(max_length=150, null=True, blank=True)
    telefono_wechat = models.CharField(max_length=100, null=True, blank=True)
    # Obligatorio solo si se usa envío automático de PDF. Por eso es nullable y la
    # validación queda en la capa de aplicación, no en el NOT NULL de la columna.
    email = models.EmailField(max_length=254, null=True, blank=True)
    fecha_registro = models.DateField(null=True, blank=True)

    class Meta:
        db_table = "agente_compra"
        verbose_name = "Agente de compra"
        verbose_name_plural = "Agentes de compra"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class ModeloProveedor(models.Model):
    """
    Tabla: proveedor — Tienda en China de la que se compran productos.

    El alta es exclusivamente manual. No existe `creado_automaticamente` ni se
    crean proveedores al importar un Excel: un alta automática sin teléfono ni
    producto asociado no sirve para reorderar después.
    """

    id_proveedor = models.AutoField(primary_key=True)
    # «Shop N°». La dueña reconoce la tienda por este código antes que por el
    # nombre, así que es único y obligatorio.
    codigo_tienda = models.CharField(max_length=60)
    nombre = models.CharField(max_length=200, null=True, blank=True)
    telefono = models.CharField(max_length=100, null=True, blank=True)
    linea_producto = models.CharField(max_length=200, null=True, blank=True)
    # SET_NULL y no CASCADE: un proveedor puede quedar sin agente y eso no debe
    # borrar el historial de precios ya registrado contra él.
    id_agente = models.ForeignKey(
        ModeloAgenteCompra,
        on_delete=models.SET_NULL,
        db_column="agente_compra_id",
        related_name="proveedores",
        null=True,
        blank=True,
    )
    fecha_registro = models.DateField(null=True, blank=True)

    class Meta:
        db_table = "proveedor"
        verbose_name = "Proveedor"
        verbose_name_plural = "Proveedores"
        ordering = ["codigo_tienda"]
        constraints = [
            models.UniqueConstraint(
                Lower("codigo_tienda"),
                name="uq_proveedor_codigo_ci",
            ),
        ]

    def __str__(self):
        return "%s (%s)" % (self.nombre or "Sin nombre", self.codigo_tienda)


# ─── Pedido ───────────────────────────────────────────────────────────────────

class ModeloPedido(models.Model):
    """
    Tabla: pedido — Un pedido en preparación para un viaje a China.

    `numero_pedido` lo genera el sistema, no la dueña: un número manual se repite y
    un pedido sin número no se puede citar en una conversación con el agente.

    `etiqueta_avance` es informativa y no dispara ninguna lógica. Existe porque la
    dueña maneja entre 6 y 12 pedidos en paralelo con meses de anticipación y
    necesita ver de un vistazo cuál tiene listo para el próximo viaje.
    """

    id_pedido = models.AutoField(primary_key=True)
    numero_pedido = models.CharField(max_length=30, unique=True)
    # PROTECT: no se puede dejar un pedido sin agente, porque `confirmado` significa
    # "esto se pidió a través de este agente". Un borrado en cascada dejaría pedidos
    # huérfanos sin explicación.
    id_agente = models.ForeignKey(
        ModeloAgenteCompra,
        on_delete=models.PROTECT,
        db_column="agente_compra_id",
        related_name="pedidos",
    )
    # Texto libre y no fecha rígida: la dueña escribe «Viaje de octubre» y no le
    # importa que el viaje se corra.
    nota_destino = models.CharField(max_length=200, null=True, blank=True)
    etiqueta_avance = models.CharField(
        max_length=20,
        choices=_opciones(EtiquetaAvance),
        null=True,
        blank=True,
    )
    estado = models.CharField(
        max_length=25,
        choices=_opciones(EstadoPedido),
        default=EstadoPedido.EN_PREPARACION.value,
    )
    origen = models.CharField(
        max_length=30,
        choices=[
            ("manual", "manual"),
            ("planificacion_predictiva", "planificacion_predictiva"),
        ],
        default="manual",
    )
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    # Momento del paso a gestión con el agente (registro manual masivo, sección 4.4).
    fecha_paso_gestion = models.DateTimeField(null=True, blank=True)
    # fecha_paso_gestion + 48 horas. Limita SOLO la anulación del armado original;
    # los procedimientos de cotización no lo consultan.
    # Momento real del cierre, al confirmar el Excel de cierre (sección 4.6).
    fecha_excel_confirmado = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "pedido"
        verbose_name = "Pedido"
        verbose_name_plural = "Pedidos"
        ordering = ["-fecha_creacion"]
        indexes = [models.Index(fields=["estado", "fecha_creacion"], name="idx_pedido_estado_fecha")]

    def __str__(self):
        return self.numero_pedido or "Pedido sin número"


class ModeloLineaPedido(models.Model):
    """
    Tabla: linea_pedido — Un producto dentro de un pedido.

    Puede ser un producto ya identificado del catálogo o una descripción
    provisional. Por eso `descripcion_nueva` es obligatoria cuando `producto_id`
    es nulo, y por eso no se exige ninguno de los dos: una necesidad general
    ("decoración de mesa") se anota ahora y se desglosa en productos concretos
    después.
    """

    id_linea = models.AutoField(primary_key=True)
    id_pedido = models.ForeignKey(
        ModeloPedido,
        on_delete=models.CASCADE,
        db_column="pedido_id",
        related_name="lineas",
    )
    producto = models.ForeignKey(
        ModeloProducto,
        on_delete=models.PROTECT,
        db_column="producto_id",
        related_name="lineas_abastecimiento",
        null=True,
        blank=True,
    )
    descripcion_nueva = models.TextField(null=True, blank=True)
    # No se exige proveedor ni para preparar el pedido ni para pasar a gestión.
    id_proveedor = models.ForeignKey(
        ModeloProveedor,
        on_delete=models.SET_NULL,
        db_column="proveedor_id",
        related_name="lineas",
        null=True,
        blank=True,
    )
    # Referencia del proveedor cuando no hay vinculación inequívoca. Guarda texto
    # y NO crea el proveedor: las altas son manuales.
    proveedor_texto = models.CharField(max_length=200, null=True, blank=True)
    indicaciones_compra = models.TextField(null=True, blank=True)
    foto_planificacion = models.ImageField(
        upload_to="supply/lineas/", null=True, blank=True
    )

    # Cantidad vigente. Durante la gestión incorpora los aumentos aprobados.
    cantidad = models.DecimalField(max_digits=14, decimal_places=3, default=0)
    # Valor histórico anterior al Excel, YA con los aumentos aprobados aplicados.
    #
    # No es un duplicado de `cantidad` que se pueda recalcular: es el snapshot de lo
    # que se pidió antes de que el Excel ajustara los números. Por eso la sección 6
    # del spec prohíbe recalcularlo desde las cantidades resultantes.
    cantidad_pedida = models.DecimalField(
        max_digits=14, decimal_places=3, null=True, blank=True
    )

    # Precio real acordado, tomado de la ronda aprobada más reciente que establece
    # o reconfirma el precio. Sin conversión de moneda (sección 3).
    precio_unitario_rmb = models.DecimalField(
        max_digits=14, decimal_places=4, null=True, blank=True
    )

    # Los siguientes cuatro campos los llena el proceso de Importación de Excel. Se
    # crean acá porque son columnas de esta tabla, pero solo se escriben al
    # confirmar la importación (sección 4.6).
    precio_fob_usd = models.DecimalField(
        max_digits=14, decimal_places=4, null=True, blank=True
    )
    codigo_item_excel = models.CharField(max_length=100, null=True, blank=True)
    # Ver la nota del encabezado: IntegerField hasta que exista el módulo que
    # define `grupo_carton`.
    id_grupo_carton = models.ForeignKey(
        "ModeloGrupoCarton", on_delete=models.SET_NULL, db_column="grupo_carton_id",
        related_name="lineas", null=True, blank=True,
    )
    cartones = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    # Nulo cuando el dato pertenece al grupo compartido. Un nulo NO es un cero.
    cbm_total = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)

    # Estado de la MERCADERÍA de la línea. No es el estado del pedido: un pedido
    # confirmado puede tener líneas embarcadas, en bodega y no entregadas a la vez.
    estado_cumplimiento = models.CharField(
        max_length=20,
        choices=_opciones(EstadoCumplimiento),
        null=True,
        blank=True,
    )

    # `anulada` NUNCA se borra. Si se eliminara el registro no habría forma de saber
    # qué se pidió, qué se anuló y por qué.
    estado_linea = models.CharField(
        max_length=10,
        choices=_opciones(EstadoLinea),
        default=EstadoLinea.ACTIVA.value,
    )
    estado_planificacion = models.CharField(
        max_length=15,
        choices=_opciones(EstadoPlanificacionLinea),
        default=EstadoPlanificacionLinea.POR_REVISAR.value,
    )
    # `true` si la línea se creó después del paso a gestión con el agente. Es lo que
    # permite mostrar el armado original aparte de lo agregado después.
    agregada_post_gestion = models.BooleanField(default=False)
    estado_incorporacion = models.CharField(
        max_length=12,
        choices=_opciones(EstadoIncorporacionLinea),
        default=EstadoIncorporacionLinea.APROBADA.value,
    )
    requiere_revision = models.BooleanField(default=False)
    # Obligatorio cuando requiere_revision es `true`; la validación vive en el
    # dominio porque el NOT NULL condicional no existe en SQL.
    motivo_revision = models.TextField(null=True, blank=True)

    es_detalle_excel = models.BooleanField(default=False)
    # Resultado de la comparacion manual contra la lista formal impresa. No crea
    # una relacion entre la linea planificada y la importada.
    estado_conciliacion = models.CharField(
        max_length=20,
        choices=_opciones(DecisionConciliacion),
        null=True,
        blank=True,
    )
    unidad_texto = models.CharField(max_length=50, null=True, blank=True)

    fecha_creacion = models.DateField(auto_now_add=True)

    class Meta:
        db_table = "linea_pedido"
        verbose_name = "Línea de pedido"
        verbose_name_plural = "Líneas de pedido"
        ordering = ["fecha_creacion", "id_linea"]
        indexes = [
            models.Index(
                fields=["id_pedido", "estado_linea", "es_detalle_excel", "estado_cumplimiento"],
                name="idx_linea_reporte",
            )
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(cantidad__gte=0),
                name="ck_linea_cantidad_no_negativa",
            ),
            models.CheckConstraint(
                condition=models.Q(cantidad_pedida__isnull=True)
                | models.Q(cantidad_pedida__gte=0),
                name="ck_linea_cantidad_pedida_no_neg",
            ),
            models.CheckConstraint(
                condition=models.Q(precio_unitario_rmb__isnull=True)
                | models.Q(precio_unitario_rmb__gte=0),
                name="ck_linea_precio_rmb_no_neg",
            ),
            models.CheckConstraint(
                condition=models.Q(precio_fob_usd__isnull=True)
                | models.Q(precio_fob_usd__gte=0),
                name="ck_linea_precio_fob_no_neg",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(es_detalle_excel=False, estado_conciliacion__isnull=True)
                    | models.Q(
                        es_detalle_excel=True,
                        estado_conciliacion__in=[
                            DecisionConciliacion.CONCILIADA.value,
                            DecisionConciliacion.NO_CONCILIADA.value,
                        ],
                    )
                ),
                name="ck_linea_estado_conciliacion",
            ),
        ]

    def __str__(self):
        if self.producto_id:
            return "Producto %s" % self.producto_id
        return (self.descripcion_nueva or "Línea sin descripción")[:60]


# ─── Consulta informal de precio ──────────────────────────────────────────────

class ModeloConsultaPrecioReferencia(models.Model):
    """
    Tabla: consulta_precio_referencia — Precio orientativo pedido al agente.

    Separate del ciclo formal a propósito: no genera rondas, no espera aprobación y
    no compromete nada. Si fuera parte del ciclo formal, cada consulta por WeChat
    obligaría a montar un formulario PDF.
    """

    id_consulta = models.AutoField(primary_key=True)
    id_linea = models.ForeignKey(
        ModeloLineaPedido,
        on_delete=models.CASCADE,
        db_column="linea_pedido_id",
        related_name="consultas_referencia",
    )
    id_agente = models.ForeignKey(
        ModeloAgenteCompra,
        on_delete=models.PROTECT,
        db_column="agente_compra_id",
        related_name="consultas_referencia",
    )
    precio_referencia_rmb = models.DecimalField(max_digits=14, decimal_places=4)
    # `false` cuando el agente no tiene el producto. Es información accionable: le
    # dice a la dueña que tiene que buscar otra tienda.
    disponible = models.BooleanField(default=True)
    nota = models.TextField(null=True, blank=True)
    fecha_consulta = models.DateField(null=True, blank=True)

    class Meta:
        db_table = "consulta_precio_referencia"
        verbose_name = "Consulta de precio de referencia"
        verbose_name_plural = "Consultas de precio de referencia"
        ordering = ["-fecha_consulta"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(precio_referencia_rmb__gte=0),
                name="ck_consulta_precio_no_negativo",
            ),
        ]

    def __str__(self):
        return "Referencia de línea %s" % self.id_linea_id


# ─── Ciclo formal de cotización ───────────────────────────────────────────────

class ModeloSolicitudCotizacion(models.Model):
    """
    Tabla: solicitud_cotizacion — Agrupación de ítems enviados al agente.

    Nace siempre desde un pedido: no existe cotización huérfana, porque lo que se
    cotiza es una línea de un pedido y sin esa referencia no se sabe a qué aplicar
    la respuesta.
    """

    id_solicitud = models.AutoField(primary_key=True)
    id_pedido = models.ForeignKey(
        ModeloPedido,
        on_delete=models.CASCADE,
        db_column="pedido_id",
        related_name="solicitudes_cotizacion",
    )
    id_agente = models.ForeignKey(
        ModeloAgenteCompra,
        on_delete=models.PROTECT,
        db_column="agente_compra_id",
        related_name="solicitudes_cotizacion",
    )
    estado = models.CharField(
        max_length=10,
        choices=_opciones(EstadoSolicitud),
        default=EstadoSolicitud.BORRADOR.value,
    )
    fecha_creacion = models.DateField(auto_now_add=True)

    class Meta:
        db_table = "solicitud_cotizacion"
        verbose_name = "Solicitud de cotización"
        verbose_name_plural = "Solicitudes de cotización"
        ordering = ["-fecha_creacion"]

    def __str__(self):
        return "Solicitud %s (%s)" % (self.id_solicitud, self.estado)


class ModeloItemCotizacion(models.Model):
    """
    Tabla: item_cotizacion — Un ítem a cotizar dentro de una solicitud.

    `solicitud_id` es nulable a propósito: el paso a gestión con el agente genera
    ítems `registro_directo` sin solicitud, porque el precio ya se cerró en persona
    y no hay nada que enviar. Obligar a crear una solicitud para registrar un hecho
    ya consumado sería burocracia, no trazabilidad.
    """

    id_item = models.AutoField(primary_key=True)
    id_solicitud = models.ForeignKey(
        ModeloSolicitudCotizacion,
        on_delete=models.CASCADE,
        db_column="solicitud_cotizacion_id",
        related_name="items",
        null=True,
        blank=True,
    )
    # Siempre obligatorio, incluso para producto nuevo o descripción provisional: la
    # línea ya existe desde antes de cotizar.
    id_linea = models.ForeignKey(
        ModeloLineaPedido,
        on_delete=models.CASCADE,
        db_column="linea_pedido_id",
        related_name="items_cotizacion",
    )
    tipo = models.CharField(max_length=25, choices=_opciones(TipoItemCotizacion))
    # Incremento, NO el total. El agente necesita saber cuánto más producir; si se
    # le mandara el total, ordenaría producción de más.
    cantidad_adicional = models.DecimalField(
        max_digits=14, decimal_places=3, null=True, blank=True
    )
    # La decisión es por ítem y nunca en bloque: el agente suele responder bien a
    # ocho ítems y mal a dos.
    estado_item = models.CharField(
        max_length=10,
        choices=_opciones(EstadoItemCotizacion),
        default=EstadoItemCotizacion.PENDIENTE.value,
    )
    cantidad_antes_aprobacion = models.DecimalField(
        max_digits=14, decimal_places=3, null=True, blank=True
    )
    cantidad_despues_aprobacion = models.DecimalField(
        max_digits=14, decimal_places=3, null=True, blank=True
    )
    precio_antes_aprobacion = models.DecimalField(
        max_digits=14, decimal_places=4, null=True, blank=True
    )
    precio_despues_aprobacion = models.DecimalField(
        max_digits=14, decimal_places=4, null=True, blank=True
    )
    motivo_rechazo = models.TextField(null=True, blank=True)
    unidad_aprobada = models.CharField(max_length=50, null=True, blank=True)
    proveedor_aprobado_texto = models.CharField(max_length=200, null=True, blank=True)
    observacion_aprobacion = models.TextField(null=True, blank=True)
    fecha_decision = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "item_cotizacion"
        verbose_name = "Ítem de cotización"
        verbose_name_plural = "Ítems de cotización"
        ordering = ["id_item"]

    def __str__(self):
        return "%s de línea %s" % (self.tipo, self.id_linea_id)


class ModeloRondaCotizacion(models.Model):
    """
    Tabla: ronda_cotizacion — Respuesta del agente sobre un ítem, con su fecha.

    Nunca se sobrescribe una ronda anterior. Si el precio se recotiza y cambia, lo
    que hay que saber después es cuánto valía antes y cuándo se supo: ese es el
    historial de precios en el tiempo, y se pierde con un UPDATE.
    """

    id_ronda = models.AutoField(primary_key=True)
    id_item = models.ForeignKey(
        ModeloItemCotizacion,
        on_delete=models.CASCADE,
        db_column="item_cotizacion_id",
        related_name="rondas",
    )
    numero_ronda = models.PositiveIntegerField(default=1)
    # Solo si el proveedor está identificado y registrado manualmente.
    id_proveedor = models.ForeignKey(
        ModeloProveedor,
        on_delete=models.SET_NULL,
        db_column="proveedor_id",
        related_name="rondas_cotizacion",
        null=True,
        blank=True,
    )
    # Conserva la referencia informada si no hay proveedor vinculado. Al aprobarse
    # la ronda, se refleja en `linea_pedido.proveedor_texto`.
    proveedor_texto = models.CharField(max_length=200, null=True, blank=True)
    precio_unitario_rmb = models.DecimalField(
        max_digits=14, decimal_places=4, null=True, blank=True
    )
    disponibilidad = models.CharField(max_length=20, default="disponible")
    comentario_agente = models.TextField(null=True, blank=True)
    foto_producto = models.CharField(max_length=500, null=True, blank=True)
    foto_producto_archivo = models.ImageField(
        upload_to="supply/cotizaciones/", null=True, blank=True
    )
    via_respuesta = models.CharField(
        max_length=20,
        choices=_opciones(ViaRespuestaCotizacion),
        default=ViaRespuestaCotizacion.FORMULARIO.value,
    )
    fecha_respuesta = models.DateField(null=True, blank=True)
    decision = models.CharField(
        max_length=10,
        choices=_opciones(DecisionRonda),
        default=DecisionRonda.PENDIENTE.value,
    )

    class Meta:
        db_table = "ronda_cotizacion"
        verbose_name = "Ronda de cotización"
        verbose_name_plural = "Rondas de cotización"
        ordering = ["id_item", "numero_ronda"]
        constraints = [
            models.UniqueConstraint(
                fields=["id_item", "numero_ronda"],
                name="uq_ronda_item_numero",
            ),
            models.CheckConstraint(
                condition=models.Q(precio_unitario_rmb__isnull=True)
                | models.Q(precio_unitario_rmb__gte=0),
                name="ck_ronda_precio_no_negativo",
            ),
        ]

    def __str__(self):
        return "Ronda %s del ítem %s" % (self.numero_ronda, self.id_item_id)


class ModeloEnvioSolicitudCotizacion(models.Model):
    """
    Tabla: envio_solicitud_cotizacion — Registro de un envío, con su token.

    El token vive en la tabla y no se calcula al vuelo porque hay que registrar
    CUÁNDO se generó y desde cuándo corre la expiración: sin ese par de fechas no se
    puede saber si un enlace que falla venció o nunca existió.
    """

    id_envio = models.AutoField(primary_key=True)
    id_solicitud = models.ForeignKey(
        ModeloSolicitudCotizacion,
        on_delete=models.CASCADE,
        db_column="solicitud_cotizacion_id",
        related_name="envios",
    )
    metodo = models.CharField(
        max_length=15,
        choices=_opciones(MetodoEnvio),
        default=MetodoEnvio.LINK_MANUAL.value,
    )
    fecha_envio = models.DateTimeField(auto_now_add=True)
    pdf_url = models.CharField(max_length=500, null=True, blank=True)
    # Huella SHA-256 única del token de un solo uso. El valor original solo se
    # entrega al generarlo y nunca se persiste en texto claro.
    token_formulario = models.CharField(max_length=64, unique=True)
    estado_token = models.CharField(
        max_length=10,
        choices=_opciones(EstadoTokenFormulario),
        default=EstadoTokenFormulario.ACTIVO.value,
    )
    # fecha_envio + 72 horas por defecto.
    fecha_expiracion = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "envio_solicitud_cotizacion"
        verbose_name = "Envío de solicitud de cotización"
        verbose_name_plural = "Envíos de solicitudes de cotización"
        ordering = ["-fecha_envio"]

    def __str__(self):
        return "Envío %s (%s)" % (self.id_envio, self.metodo)


# ─── Documentos e historial ───────────────────────────────────────────────────

class ModeloConfirmacionCotizacion(models.Model):
    """Snapshot inalterable de los ítems aprobados de una solicitud."""

    id_confirmacion = models.AutoField(primary_key=True)
    id_pedido = models.ForeignKey(
        ModeloPedido, on_delete=models.CASCADE, db_column="pedido_id",
        related_name="confirmaciones_cotizacion",
    )
    id_solicitud = models.ForeignKey(
        ModeloSolicitudCotizacion, on_delete=models.PROTECT,
        db_column="solicitud_cotizacion_id", related_name="confirmaciones",
    )
    numero = models.PositiveIntegerField()
    version = models.PositiveIntegerField(default=1)
    estado = models.CharField(
        max_length=10,
        choices=_opciones(EstadoConfirmacionCotizacion),
        default=EstadoConfirmacionCotizacion.GENERADA.value,
    )
    token_publico = models.CharField(max_length=64, unique=True)
    fecha_expiracion = models.DateTimeField()
    archivo_url = models.CharField(max_length=500)
    contenido_snapshot = models.JSONField(default=dict)
    reemplaza = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="versiones_reemplazo",
    )
    nota_version = models.TextField(null=True, blank=True)
    id_usuario = models.ForeignKey(
        ModeloUsuario, on_delete=models.PROTECT, db_column="usuario_id",
        related_name="confirmaciones_cotizacion_generadas",
    )
    fecha_generacion = models.DateTimeField(auto_now_add=True)
    fecha_envio = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "confirmacion_cotizacion"
        ordering = ["-fecha_generacion"]
        constraints = [
            models.UniqueConstraint(
                fields=["id_solicitud", "version"],
                name="uq_confirmacion_solicitud_version",
            ),
            models.UniqueConstraint(
                fields=["id_pedido", "numero", "version"],
                name="uq_confirmacion_pedido_numero_version",
            ),
        ]


class ModeloDocumentoPdfPedido(models.Model):
    """
    Tabla: documento_pdf_pedido — PDF formal del pedido.

    Se conserva cada versión aunque el archivo sea el mismo. El PDF es lo que se
    lleva a las gestiones posteriores y el agente puede haber reaccionado a una
    versión anterior: sin el historial no se puede probar qué se le mostró.
    """

    id_documento = models.AutoField(primary_key=True)
    id_pedido = models.ForeignKey(
        ModeloPedido,
        on_delete=models.CASCADE,
        db_column="pedido_id",
        related_name="documentos_pdf",
    )
    archivo_url = models.CharField(max_length=500)
    fecha_generacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "documento_pdf_pedido"
        verbose_name = "Documento PDF del pedido"
        verbose_name_plural = "Documentos PDF del pedido"
        ordering = ["-fecha_generacion"]

    def __str__(self):
        return "PDF del pedido %s" % self.id_pedido_id


class ModeloHistorialCambioPedido(models.Model):
    """
    Tabla: historial_cambio_pedido — Rastro de un cambio con impacto en el pedido.

    `origen_cambio` responde la primera pregunta que hace cualquiera que revise el
    pedido más tarde: ¿esto cambió por la ventana de 48 horas o por una cotización
    posterior?
    """

    id_cambio = models.AutoField(primary_key=True)
    id_pedido = models.ForeignKey(
        ModeloPedido,
        on_delete=models.CASCADE,
        db_column="pedido_id",
        related_name="historial_cambios",
    )
    descripcion_cambio = models.TextField()
    origen_cambio = models.CharField(max_length=25, choices=_opciones(OrigenCambio))
    # PROTECT: el rastro tiene que seguir apuntando a un usuario real. Si se borrara
    # el usuario, el cambio quedaría sin autor y el historial no serviría para nada.
    id_usuario = models.ForeignKey(
        ModeloUsuario,
        on_delete=models.PROTECT,
        db_column="usuario_id",
        related_name="cambios_pedido",
    )
    fecha_cambio = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "historial_cambio_pedido"
        verbose_name = "Cambio del pedido"
        verbose_name_plural = "Cambios del pedido"
        ordering = ["-fecha_cambio"]

    def __str__(self):
        return self.descripcion_cambio[:60]


# ─── Importación de Excel ───────────────────────────────────────────────────

class ModeloGrupoCarton(models.Model):
    id_grupo = models.AutoField(primary_key=True)
    id_pedido = models.ForeignKey(ModeloPedido, on_delete=models.CASCADE, db_column="pedido_id", related_name="grupos_carton")
    cartones = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    cbm_total = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    pestana_origen = models.CharField(max_length=200)

    class Meta:
        db_table = "grupo_carton"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(cartones__isnull=True) | models.Q(cartones__gte=0),
                name="ck_grupo_cartones_no_neg",
            ),
            models.CheckConstraint(
                condition=models.Q(cbm_total__isnull=True) | models.Q(cbm_total__gte=0),
                name="ck_grupo_cbm_no_neg",
            ),
        ]


class ModeloContenedor(models.Model):
    id_contenedor = models.AutoField(primary_key=True)
    id_pedido = models.OneToOneField(ModeloPedido, on_delete=models.PROTECT, db_column="pedido_id", related_name="contenedor")
    codigo_contenedor = models.CharField(max_length=100)
    numero_sello = models.CharField(max_length=100)
    tipo_contenedor = models.CharField(max_length=50, null=True, blank=True)
    buque = models.CharField(max_length=200)
    puerto_origen = models.CharField(max_length=200)
    puerto_destino = models.CharField(max_length=200)
    numero_invoice = models.CharField(max_length=100, null=True, blank=True)
    fecha_partida = models.DateField(null=True, blank=True)
    fecha_estimada_llegada = models.DateField(null=True, blank=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "contenedor"
        indexes = [models.Index(fields=["fecha_estimada_llegada"], name="idx_contenedor_llegada")]


class ModeloRecepcionContenedor(models.Model):
    id_recepcion = models.AutoField(primary_key=True)
    id_contenedor = models.OneToOneField(ModeloContenedor, on_delete=models.PROTECT, db_column="contenedor_id", related_name="recepcion")
    estado = models.CharField(max_length=20, choices=_opciones(EstadoRecepcion), default=EstadoRecepcion.PENDIENTE.value)
    cajas_contadas = models.PositiveIntegerField(null=True, blank=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_finalizacion = models.DateTimeField(null=True, blank=True)
    usuario_finalizacion = models.ForeignKey(ModeloUsuario, on_delete=models.PROTECT, db_column="usuario_finalizacion_id", related_name="recepciones_finalizadas", null=True, blank=True)

    class Meta:
        db_table = "recepcion_contenedor"


class ModeloIncidenciaRecepcion(models.Model):
    id_incidencia = models.AutoField(primary_key=True)
    id_recepcion = models.ForeignKey(ModeloRecepcionContenedor, on_delete=models.CASCADE, db_column="recepcion_contenedor_id", related_name="incidencias")
    id_linea = models.ForeignKey(ModeloLineaPedido, on_delete=models.PROTECT, db_column="linea_pedido_id", related_name="incidencias_recepcion", null=True, blank=True)
    tipo = models.CharField(max_length=10, choices=_opciones(TipoIncidencia))
    cajas_afectadas = models.PositiveIntegerField(null=True, blank=True)
    piezas_afectadas = models.DecimalField(max_digits=14, decimal_places=3, null=True, blank=True)
    piezas_recuperadas = models.DecimalField(max_digits=14, decimal_places=3, null=True, blank=True)
    foto_evidencia = models.FileField(upload_to="recepciones/incidencias/", null=True, blank=True)
    nota = models.TextField(null=True, blank=True)
    estado_resolucion = models.CharField(max_length=20, choices=_opciones(EstadoResolucionIncidencia), default=EstadoResolucionIncidencia.PENDIENTE.value)
    estado_registro = models.CharField(max_length=10, choices=_opciones(EstadoRegistroIncidencia), default=EstadoRegistroIncidencia.VIGENTE.value)
    motivo_anulacion = models.TextField(null=True, blank=True)
    usuario_anulacion = models.ForeignKey(ModeloUsuario, on_delete=models.PROTECT, db_column="usuario_anulacion_id", related_name="incidencias_anuladas", null=True, blank=True)
    fecha_anulacion = models.DateTimeField(null=True, blank=True)
    usuario = models.ForeignKey(ModeloUsuario, on_delete=models.PROTECT, db_column="usuario_id", related_name="incidencias_recepcion_registradas")
    fecha_registro = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "incidencia_recepcion"
        ordering = ["-fecha_registro"]
        indexes = [
            models.Index(
                fields=["id_recepcion", "estado_registro", "estado_resolucion"],
                name="idx_incidencia_estado",
            )
        ]


class ModeloHistorialRecepcion(models.Model):
    id_historial = models.AutoField(primary_key=True)
    id_recepcion = models.ForeignKey(ModeloRecepcionContenedor, on_delete=models.CASCADE, db_column="recepcion_contenedor_id", related_name="historial")
    id_incidencia = models.ForeignKey(ModeloIncidenciaRecepcion, on_delete=models.PROTECT, db_column="incidencia_recepcion_id", related_name="historial", null=True, blank=True)
    accion = models.CharField(max_length=35, choices=_opciones(AccionHistorialRecepcion))
    valores_anteriores = models.JSONField(null=True, blank=True)
    valores_nuevos = models.JSONField(null=True, blank=True)
    motivo = models.TextField(null=True, blank=True)
    usuario = models.ForeignKey(ModeloUsuario, on_delete=models.PROTECT, db_column="usuario_id", related_name="historial_recepciones")
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "historial_recepcion"
        ordering = ["-fecha"]


class ModeloSesionImportacionExcel(models.Model):
    sesion_importacion_id = models.UUIDField(primary_key=True, editable=False)
    id_pedido = models.ForeignKey(ModeloPedido, on_delete=models.CASCADE, db_column="pedido_id", related_name="sesiones_excel")
    encabezado = models.JSONField(default=dict)
    mapeo_pestanas = models.JSONField(default=dict)
    huella_pedido = models.CharField(max_length=64)
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_confirmacion = models.DateTimeField(null=True, blank=True)
    resultado_confirmacion = models.JSONField(null=True, blank=True)

    class Meta:
        db_table = "sesion_importacion_excel"
        indexes = [
            models.Index(
                fields=["id_pedido", "fecha_creacion"],
                name="idx_excel_pedido_fecha",
            ),
        ]


class ModeloImportacionExcelStaging(models.Model):
    id_staging = models.AutoField(primary_key=True)
    sesion = models.ForeignKey(ModeloSesionImportacionExcel, on_delete=models.CASCADE, db_column="sesion_importacion_id", related_name="filas")
    id_pedido = models.ForeignKey(ModeloPedido, on_delete=models.CASCADE, db_column="pedido_id", related_name="staging_excel")
    pestana_origen = models.CharField(max_length=200)
    numero_fila_origen = models.PositiveIntegerField()
    tipo_fuente = models.CharField(max_length=25, choices=_opciones(TipoFuenteExcel))
    detalle_conciliado_id_temporal = models.CharField(max_length=64, null=True, blank=True)
    codigo_item_excel = models.CharField(max_length=100)
    descripcion = models.TextField(null=True, blank=True)
    estado_cumplimiento_detectado = models.CharField(max_length=20, choices=_opciones(EstadoCumplimiento), null=True, blank=True)
    cantidad = models.DecimalField(max_digits=14, decimal_places=3, null=True, blank=True)
    unidad_texto = models.CharField(max_length=50, null=True, blank=True)
    cartones = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    cbm_total = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    grupo_carton_id_temporal = models.CharField(max_length=64, null=True, blank=True)
    precio_fob_usd = models.DecimalField(max_digits=14, decimal_places=4, null=True, blank=True)
    precio_unitario_rmb = models.DecimalField(max_digits=14, decimal_places=4, null=True, blank=True)
    proveedor_texto = models.CharField(max_length=200, null=True, blank=True)
    decision_conciliacion = models.CharField(max_length=25, choices=_opciones(DecisionConciliacion), default=DecisionConciliacion.PENDIENTE.value)
    motivo_revision = models.TextField(null=True, blank=True)
    incluir_en_importacion = models.BooleanField(default=True)

    class Meta:
        db_table = "importacion_excel_staging"
        constraints = [models.UniqueConstraint(fields=["sesion", "pestana_origen", "numero_fila_origen"], name="uq_staging_fila_fuente")]


class ModeloOrigenLineaExcel(models.Model):
    id_origen = models.AutoField(primary_key=True)
    id_linea = models.ForeignKey(ModeloLineaPedido, on_delete=models.CASCADE, db_column="linea_pedido_id", related_name="origenes_excel")
    sesion_importacion_id = models.UUIDField()
    pestana_origen = models.CharField(max_length=200)
    numero_fila_origen = models.PositiveIntegerField()
    tipo_fuente = models.CharField(max_length=25, choices=_opciones(TipoFuenteExcel))
    codigo_item_excel = models.CharField(max_length=100)

    class Meta:
        db_table = "origen_linea_excel"
        constraints = [models.UniqueConstraint(fields=["sesion_importacion_id", "pestana_origen", "numero_fila_origen"], name="uq_origen_fila_fuente")]
