from django.db import models
from django.db.models import Q

from apps.sales.domain.constants import (
    CondicionPago,
    EstadoIncidencia,
    EstadoPago,
    EstadoPedido,
    EstadoVenta,
    MedioPago,
    TipoEventoPreparacion,
    TipoPago,
)


class ModeloPedidoVenta(models.Model):
    id_pedido = models.AutoField(primary_key=True)
    codigo = models.CharField(max_length=24, unique=True)
    cliente = models.ForeignKey("clients.ModeloCliente", null=True, blank=True, on_delete=models.PROTECT, db_column="cliente_id", related_name="pedidos_venta")
    estado = models.CharField(max_length=24, choices=[(e.value, e.value) for e in EstadoPedido], default=EstadoPedido.BORRADOR.value)
    fecha_hora_entrega = models.DateTimeField(null=True, blank=True)
    observaciones = models.TextField(blank=True, default="")
    creado_por = models.ForeignKey("security.ModeloUsuario", on_delete=models.PROTECT, db_column="creado_por_id", related_name="pedidos_venta_creados")
    actualizado_por = models.ForeignKey("security.ModeloUsuario", on_delete=models.PROTECT, db_column="actualizado_por_id", related_name="pedidos_venta_actualizados")
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)
    fecha_confirmacion = models.DateTimeField(null=True, blank=True)
    fecha_preparado = models.DateTimeField(null=True, blank=True)
    cancelado_por = models.ForeignKey("security.ModeloUsuario", null=True, blank=True, on_delete=models.PROTECT, db_column="cancelado_por_id", related_name="pedidos_venta_cancelados")
    fecha_cancelacion = models.DateTimeField(null=True, blank=True)
    motivo_cancelacion = models.TextField(blank=True, default="")
    clave_idempotencia = models.CharField(max_length=100, unique=True)
    huella_solicitud = models.CharField(max_length=64)

    class Meta:
        db_table = "pedido_venta"
        ordering = ["fecha_hora_entrega", "id_pedido"]
        indexes = [
            models.Index(fields=["estado", "fecha_hora_entrega"], name="idx_pedido_estado_entrega"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(estado__in=["borrador", "pendiente_preparacion", "en_preparacion", "preparado", "cancelado", "convertido_venta"]),
                name="ck_pedido_estado_valido",
            ),
            models.CheckConstraint(
                condition=(
                    Q(estado="cancelado", cancelado_por__isnull=False, fecha_cancelacion__isnull=False)
                    | (~Q(estado="cancelado") & Q(cancelado_por__isnull=True, fecha_cancelacion__isnull=True))
                ),
                name="ck_pedido_cancelacion_coherente",
            ),
        ]


class ModeloProductoPedidoVenta(models.Model):
    id_producto_pedido = models.AutoField(primary_key=True)
    pedido = models.ForeignKey(
        ModeloPedidoVenta, on_delete=models.PROTECT, db_column="pedido_id",
        related_name="productos_pedido",
    )
    producto = models.ForeignKey(
        "catalog.ModeloProducto", on_delete=models.PROTECT, db_column="producto_id",
        related_name="productos_pedido_venta",
    )

    class Meta:
        db_table = "producto_pedido_venta"
        constraints = [
            models.UniqueConstraint(
                fields=["pedido", "producto"], name="uq_producto_por_pedido_venta",
            ),
        ]


class ModeloDetallePedidoVenta(models.Model):
    id_detalle = models.AutoField(primary_key=True)
    producto_pedido = models.ForeignKey(
        ModeloProductoPedidoVenta, on_delete=models.PROTECT,
        db_column="producto_pedido_id", related_name="detalles",
    )
    presentacion_solicitada = models.ForeignKey("catalog.ModeloPresentacion", on_delete=models.PROTECT, db_column="presentacion_solicitada_id", related_name="detalles_pedido_venta")
    cantidad_solicitada_original = models.PositiveBigIntegerField()
    cantidad_vigente = models.PositiveBigIntegerField()
    factor_base_snapshot = models.PositiveBigIntegerField(null=True, blank=True)
    cantidad_base_reservada = models.PositiveBigIntegerField(null=True, blank=True)
    precio_unitario_base_snapshot = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)

    class Meta:
        db_table = "detalle_pedido_venta"
        constraints = [
            models.UniqueConstraint(fields=["producto_pedido", "presentacion_solicitada"], name="uq_producto_pedido_presentacion"),
            models.CheckConstraint(condition=Q(cantidad_solicitada_original__gt=0, cantidad_vigente__gte=0), name="ck_detalle_pedido_venta_cantidades"),
        ]


class ModeloPedidoPreparador(models.Model):
    id_pedido_preparador = models.AutoField(primary_key=True)
    pedido = models.ForeignKey(ModeloPedidoVenta, on_delete=models.PROTECT, db_column="pedido_id", related_name="asignaciones")
    usuario = models.ForeignKey("security.ModeloUsuario", on_delete=models.PROTECT, db_column="usuario_id", related_name="pedidos_venta_asignados")
    asignado_por = models.ForeignKey("security.ModeloUsuario", on_delete=models.PROTECT, db_column="asignado_por_id", related_name="asignaciones_pedido_realizadas")
    fecha_asignacion = models.DateTimeField()
    activo = models.BooleanField(default=True)
    fecha_retiro = models.DateTimeField(null=True, blank=True)
    retirado_por = models.ForeignKey("security.ModeloUsuario", null=True, blank=True, on_delete=models.PROTECT, db_column="retirado_por_id", related_name="asignaciones_pedido_retiradas")

    class Meta:
        db_table = "pedido_preparador"
        constraints = [models.UniqueConstraint(fields=["pedido", "usuario"], condition=Q(activo=True), name="uq_preparador_activo_pedido_usuario")]


class ModeloAsignacionProductoPreparacion(models.Model):
    id_asignacion_producto = models.AutoField(primary_key=True)
    producto_pedido = models.ForeignKey(
        ModeloProductoPedidoVenta, on_delete=models.PROTECT,
        db_column="producto_pedido_id", related_name="asignaciones_preparacion",
    )
    usuario = models.ForeignKey("security.ModeloUsuario", on_delete=models.PROTECT, db_column="usuario_id", related_name="productos_preparacion_asignados")
    fecha_asignacion = models.DateTimeField()
    activo = models.BooleanField(default=True)
    fecha_liberacion = models.DateTimeField(null=True, blank=True)
    liberado_por = models.ForeignKey("security.ModeloUsuario", null=True, blank=True, on_delete=models.PROTECT, db_column="liberado_por_id", related_name="productos_preparacion_liberados")
    motivo_liberacion = models.CharField(max_length=20, blank=True, default="")

    class Meta:
        db_table = "asignacion_producto_preparacion"
        constraints = [
            models.UniqueConstraint(
                fields=["producto_pedido"], condition=Q(activo=True),
                name="uq_producto_preparacion_activo",
            ),
        ]


class ModeloEventoPreparacion(models.Model):
    id_evento = models.AutoField(primary_key=True)
    producto_pedido = models.ForeignKey(
        ModeloProductoPedidoVenta, on_delete=models.PROTECT,
        db_column="producto_pedido_id", related_name="eventos_preparacion",
    )
    presentacion_escaneada = models.ForeignKey("catalog.ModeloPresentacion", on_delete=models.PROTECT, db_column="presentacion_escaneada_id", related_name="eventos_preparacion")
    tipo = models.CharField(max_length=12, choices=[(e.value, e.value) for e in TipoEventoPreparacion])
    codigo_leido = models.CharField(max_length=64, blank=True, default="")
    cantidad_presentacion = models.PositiveBigIntegerField()
    factor_base_snapshot = models.PositiveBigIntegerField()
    delta_cantidad_base = models.BigIntegerField()
    evento_revertido = models.OneToOneField("self", null=True, blank=True, on_delete=models.PROTECT, db_column="evento_revertido_id", related_name="reversion")
    usuario = models.ForeignKey("security.ModeloUsuario", on_delete=models.PROTECT, db_column="usuario_id", related_name="eventos_preparacion")
    fecha_hora = models.DateTimeField()
    observacion = models.TextField(blank=True, default="")
    clave_idempotencia = models.CharField(max_length=100, unique=True)
    huella_solicitud = models.CharField(max_length=64)

    class Meta:
        db_table = "evento_preparacion"
        ordering = ["-fecha_hora", "-id_evento"]
        constraints = [
            models.CheckConstraint(condition=~Q(delta_cantidad_base=0), name="ck_evento_preparacion_delta_no_cero"),
            models.CheckConstraint(condition=Q(cantidad_presentacion__gt=0, factor_base_snapshot__gt=0), name="ck_evento_preparacion_cantidades"),
            models.CheckConstraint(
                condition=(
                    Q(tipo="reversion", delta_cantidad_base__lt=0, evento_revertido__isnull=False)
                    | (Q(tipo__in=["escaneo", "conteo"], delta_cantidad_base__gt=0, evento_revertido__isnull=True))
                ),
                name="ck_evento_preparacion_tipo_delta",
            ),
        ]


class ModeloIncidenciaPreparacion(models.Model):
    id_incidencia = models.AutoField(primary_key=True)
    producto_pedido = models.ForeignKey(
        ModeloProductoPedidoVenta, on_delete=models.PROTECT,
        db_column="producto_pedido_id", related_name="incidencias_preparacion",
    )
    tipo = models.CharField(max_length=12, choices=[("faltante", "faltante")], default="faltante")
    cantidad_base_faltante = models.PositiveBigIntegerField()
    descripcion = models.TextField()
    reportado_por = models.ForeignKey("security.ModeloUsuario", on_delete=models.PROTECT, db_column="reportado_por_id", related_name="incidencias_preparacion_reportadas")
    fecha_reporte = models.DateTimeField()
    estado = models.CharField(max_length=10, choices=[(e.value, e.value) for e in EstadoIncidencia], default=EstadoIncidencia.ABIERTA.value)
    resuelta_por = models.ForeignKey("security.ModeloUsuario", null=True, blank=True, on_delete=models.PROTECT, db_column="resuelta_por_id", related_name="incidencias_preparacion_resueltas")
    fecha_resolucion = models.DateTimeField(null=True, blank=True)
    resolucion = models.TextField(blank=True, default="")

    class Meta:
        db_table = "incidencia_preparacion"
        constraints = [
            models.UniqueConstraint(fields=["producto_pedido"], condition=Q(estado=EstadoIncidencia.ABIERTA.value), name="uq_incidencia_abierta_producto_pedido"),
            models.CheckConstraint(condition=Q(cantidad_base_faltante__gt=0), name="ck_incidencia_faltante_positivo"),
            models.CheckConstraint(
                condition=(
                    Q(estado="abierta", resuelta_por__isnull=True, fecha_resolucion__isnull=True)
                    | Q(estado="resuelta", resuelta_por__isnull=False, fecha_resolucion__isnull=False)
                ),
                name="ck_incidencia_resolucion_coherente",
            ),
        ]


class ModeloHistorialPedidoVenta(models.Model):
    id_historial = models.AutoField(primary_key=True)
    pedido = models.ForeignKey(ModeloPedidoVenta, on_delete=models.PROTECT, db_column="pedido_id", related_name="historial")
    evento = models.CharField(max_length=40)
    estado_anterior = models.CharField(max_length=24, blank=True, default="")
    estado_nuevo = models.CharField(max_length=24, blank=True, default="")
    detalle = models.TextField(blank=True, default="")
    usuario = models.ForeignKey("security.ModeloUsuario", on_delete=models.PROTECT, db_column="usuario_id", related_name="historial_pedidos_venta")
    fecha_hora = models.DateTimeField()

    class Meta:
        db_table = "historial_pedido_venta"
        ordering = ["-fecha_hora", "-id_historial"]


class ModeloVenta(models.Model):
    id_venta = models.AutoField(primary_key=True)
    codigo = models.CharField(max_length=24, unique=True)
    pedido = models.OneToOneField(
        ModeloPedidoVenta, null=True, blank=True, on_delete=models.PROTECT,
        db_column="pedido_id", related_name="venta",
    )
    cliente = models.ForeignKey(
        "clients.ModeloCliente", on_delete=models.PROTECT, db_column="cliente_id",
        related_name="ventas",
    )
    estado = models.CharField(
        max_length=12, choices=[(e.value, e.value) for e in EstadoVenta],
        default=EstadoVenta.CONFIRMADA.value,
    )
    condicion_pago = models.CharField(
        max_length=10, choices=[(e.value, e.value) for e in CondicionPago],
    )
    descuento_habitual_snapshot = models.DecimalField(max_digits=5, decimal_places=2)
    descuento_aplicado = models.DecimalField(max_digits=5, decimal_places=2)
    motivo_descuento = models.TextField(blank=True, default="")
    subtotal_bruto = models.DecimalField(max_digits=14, decimal_places=2)
    monto_descuento = models.DecimalField(max_digits=14, decimal_places=2)
    total_neto = models.DecimalField(max_digits=14, decimal_places=2)
    identidad_verificada = models.BooleanField(default=False)
    verificada_por = models.ForeignKey(
        "security.ModeloUsuario", on_delete=models.PROTECT,
        db_column="verificada_por_id", related_name="identidades_venta_verificadas",
    )
    fecha_verificacion = models.DateTimeField()
    numero_nota_fisica = models.CharField(max_length=40, null=True, blank=True, unique=True)
    confirmada_por = models.ForeignKey(
        "security.ModeloUsuario", on_delete=models.PROTECT,
        db_column="confirmada_por_id", related_name="ventas_confirmadas",
    )
    fecha_confirmacion = models.DateTimeField()
    operacion_inventario = models.OneToOneField(
        "inventory.ModeloOperacionInventario", null=True, blank=True,
        on_delete=models.PROTECT, db_column="operacion_inventario_id",
        related_name="venta_confirmada",
    )
    clave_idempotencia = models.CharField(max_length=100, unique=True)
    huella_solicitud = models.CharField(max_length=64)
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "venta"
        ordering = ["-fecha_confirmacion", "-id_venta"]
        indexes = [
            models.Index(fields=["estado", "fecha_confirmacion"], name="idx_venta_estado_fecha"),
            models.Index(fields=["condicion_pago", "fecha_confirmacion"], name="idx_venta_cond_fecha"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(descuento_habitual_snapshot__gte=0, descuento_habitual_snapshot__lte=50), name="ck_venta_descuento_habitual"),
            models.CheckConstraint(condition=Q(descuento_aplicado__gte=0, descuento_aplicado__lte=50), name="ck_venta_descuento_aplicado"),
            models.CheckConstraint(condition=Q(subtotal_bruto__gte=0, monto_descuento__gte=0, total_neto__gte=0), name="ck_venta_totales_no_negativos"),
            models.CheckConstraint(condition=Q(monto_descuento__lte=models.F("subtotal_bruto")), name="ck_venta_descuento_no_supera_subtotal"),
            models.CheckConstraint(condition=Q(total_neto=models.F("subtotal_bruto") - models.F("monto_descuento")), name="ck_venta_total_coherente"),
        ]


class ModeloDetalleVenta(models.Model):
    id_detalle = models.AutoField(primary_key=True)
    venta = models.ForeignKey(ModeloVenta, on_delete=models.PROTECT, db_column="venta_id", related_name="detalles")
    presentacion = models.ForeignKey("catalog.ModeloPresentacion", on_delete=models.PROTECT, db_column="presentacion_id", related_name="detalles_venta")
    codigo_snapshot = models.CharField(max_length=64, blank=True, default="")
    descripcion_snapshot = models.CharField(max_length=200)
    presentacion_snapshot = models.CharField(max_length=120)
    factor_snapshot = models.PositiveBigIntegerField()
    precio_base_snapshot = models.DecimalField(max_digits=12, decimal_places=2)
    cantidad_presentacion = models.PositiveBigIntegerField()
    cantidad_base = models.PositiveBigIntegerField()
    precio_presentacion = models.DecimalField(max_digits=14, decimal_places=2)
    subtotal_bruto = models.DecimalField(max_digits=14, decimal_places=2)
    monto_descuento = models.DecimalField(max_digits=14, decimal_places=2)
    subtotal_neto = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        db_table = "detalle_venta"
        constraints = [
            models.UniqueConstraint(fields=["venta", "presentacion"], name="uq_detalle_venta_presentacion"),
            models.CheckConstraint(condition=Q(cantidad_presentacion__gt=0, cantidad_base__gt=0, factor_snapshot__gt=0), name="ck_detalle_venta_cantidades"),
            models.CheckConstraint(condition=Q(precio_base_snapshot__gte=0, precio_presentacion__gte=0, subtotal_bruto__gte=0, monto_descuento__gte=0, subtotal_neto__gte=0), name="ck_detalle_venta_montos_no_negativos"),
            models.CheckConstraint(condition=Q(monto_descuento__lte=models.F("subtotal_bruto")), name="ck_detalle_venta_descuento_valido"),
            models.CheckConstraint(condition=Q(subtotal_neto=models.F("subtotal_bruto") - models.F("monto_descuento")), name="ck_detalle_venta_total_coherente"),
        ]


class ModeloPago(models.Model):
    id_pago = models.AutoField(primary_key=True)
    codigo = models.CharField(max_length=24, unique=True)
    cliente = models.ForeignKey("clients.ModeloCliente", on_delete=models.PROTECT, db_column="cliente_id", related_name="pagos_ventas")
    tipo = models.CharField(max_length=12, choices=[(e.value, e.value) for e in TipoPago])
    estado = models.CharField(max_length=12, choices=[(e.value, e.value) for e in EstadoPago], default=EstadoPago.CONFIRMADO.value)
    monto_total_aplicado = models.DecimalField(max_digits=14, decimal_places=2)
    deuda_anterior = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    deuda_nueva = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    fecha_pago = models.DateTimeField()
    fecha_registro = models.DateTimeField(auto_now_add=True)
    registrado_por = models.ForeignKey("security.ModeloUsuario", on_delete=models.PROTECT, db_column="registrado_por_id", related_name="pagos_venta_registrados")
    observacion = models.TextField(blank=True, default="")
    anulado_por = models.ForeignKey("security.ModeloUsuario", null=True, blank=True, on_delete=models.PROTECT, db_column="anulado_por_id", related_name="pagos_venta_anulados")
    fecha_anulacion = models.DateTimeField(null=True, blank=True)
    motivo_anulacion = models.TextField(blank=True, default="")
    clave_idempotencia = models.CharField(max_length=100, unique=True)
    huella_solicitud = models.CharField(max_length=64)

    class Meta:
        db_table = "pago_venta"
        ordering = ["-fecha_pago", "-id_pago"]
        indexes = [
            models.Index(fields=["cliente", "fecha_pago"], name="idx_pago_cliente_fecha"),
            models.Index(fields=["estado", "fecha_pago"], name="idx_pago_estado_fecha"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(monto_total_aplicado__gt=0), name="ck_pago_monto_positivo"),
            models.CheckConstraint(condition=Q(deuda_anterior__gte=0, deuda_nueva__gte=0), name="ck_pago_deudas_no_negativas"),
            models.CheckConstraint(
                condition=(
                    Q(estado="confirmado", anulado_por__isnull=True, fecha_anulacion__isnull=True)
                    | Q(estado="anulado", anulado_por__isnull=False, fecha_anulacion__isnull=False)
                ),
                name="ck_pago_anulacion_coherente",
            ),
        ]


class ModeloPagoMedio(models.Model):
    id_pago_medio = models.AutoField(primary_key=True)
    pago = models.ForeignKey(ModeloPago, on_delete=models.PROTECT, db_column="pago_id", related_name="medios")
    medio = models.CharField(max_length=14, choices=[(e.value, e.value) for e in MedioPago])
    monto_aplicado = models.DecimalField(max_digits=14, decimal_places=2)
    monto_recibido = models.DecimalField(max_digits=14, decimal_places=2)
    cambio = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    referencia = models.CharField(max_length=160, blank=True, default="")

    class Meta:
        db_table = "pago_medio"
        constraints = [
            models.CheckConstraint(condition=Q(monto_aplicado__gt=0, monto_recibido__gt=0, cambio__gte=0), name="ck_pago_medio_montos"),
            models.CheckConstraint(condition=Q(monto_recibido__gte=models.F("monto_aplicado")), name="ck_pago_medio_recibido_suficiente"),
            models.CheckConstraint(condition=Q(cambio=models.F("monto_recibido") - models.F("monto_aplicado")), name="ck_pago_medio_cambio_coherente"),
        ]


class ModeloPagoAplicacion(models.Model):
    id_aplicacion = models.AutoField(primary_key=True)
    pago = models.ForeignKey(ModeloPago, on_delete=models.PROTECT, db_column="pago_id", related_name="aplicaciones")
    venta = models.ForeignKey(ModeloVenta, on_delete=models.PROTECT, db_column="venta_id", related_name="aplicaciones_pago")
    monto_aplicado = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        db_table = "pago_aplicacion"
        constraints = [
            models.UniqueConstraint(fields=["pago", "venta"], name="uq_pago_aplicacion_venta"),
            models.CheckConstraint(condition=Q(monto_aplicado__gt=0), name="ck_pago_aplicacion_positivo"),
        ]


class ModeloEnvioDocumento(models.Model):
    id_envio = models.AutoField(primary_key=True)
    tipo_documento = models.CharField(max_length=26, choices=[
        ("ticket_venta", "ticket_venta"), ("recibo_pago", "recibo_pago"),
    ])
    venta = models.ForeignKey(ModeloVenta, null=True, blank=True, on_delete=models.PROTECT, db_column="venta_id", related_name="envios_documento")
    pago = models.ForeignKey(ModeloPago, null=True, blank=True, on_delete=models.PROTECT, db_column="pago_id", related_name="envios_documento")
    destinatario = models.EmailField()
    canal = models.CharField(max_length=10, default="email")
    estado = models.CharField(max_length=10, choices=[("pendiente", "pendiente"), ("enviado", "enviado"), ("fallido", "fallido")], default="pendiente")
    proveedor = models.CharField(max_length=40, default="Brevo")
    referencia = models.CharField(max_length=160, blank=True, default="")
    error_resumido = models.CharField(max_length=300, blank=True, default="")
    solicitado_por = models.ForeignKey("security.ModeloUsuario", on_delete=models.PROTECT, db_column="solicitado_por_id", related_name="envios_documentos_venta")
    fecha_solicitud = models.DateTimeField()
    fecha_resultado = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "envio_documento_venta"
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(venta__isnull=False, pago__isnull=True)
                    | Q(venta__isnull=True, pago__isnull=False)
                ),
                name="ck_envio_documento_un_origen",
            )
        ]


class ModeloHistorialVenta(models.Model):
    id_historial = models.AutoField(primary_key=True)
    venta = models.ForeignKey(ModeloVenta, null=True, blank=True, on_delete=models.PROTECT, db_column="venta_id", related_name="historial")
    pago = models.ForeignKey(ModeloPago, null=True, blank=True, on_delete=models.PROTECT, db_column="pago_id", related_name="historial")
    evento = models.CharField(max_length=40)
    detalle = models.TextField(blank=True, default="")
    usuario = models.ForeignKey("security.ModeloUsuario", on_delete=models.PROTECT, db_column="usuario_id", related_name="historial_ventas")
    fecha_hora = models.DateTimeField()

    class Meta:
        db_table = "historial_venta"
        ordering = ["-fecha_hora", "-id_historial"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(venta__isnull=False, pago__isnull=True)
                    | Q(venta__isnull=True, pago__isnull=False)
                ),
                name="ck_historial_venta_un_origen",
            ),
        ]


class ModeloPlanPago(models.Model):
    id_plan = models.AutoField(primary_key=True)
    venta = models.OneToOneField(ModeloVenta, on_delete=models.PROTECT, db_column="venta_id", related_name="plan_pago")
    frecuencia = models.CharField(max_length=10, choices=[("semanal", "semanal"), ("quincenal", "quincenal"), ("mensual", "mensual")])
    numero_cuotas = models.PositiveSmallIntegerField()
    fecha_primera_cuota = models.DateField()
    tasa_interes_mensual = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    capital_financiado = models.DecimalField(max_digits=14, decimal_places=2)
    pagado_previo = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    interes_total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total_plan = models.DecimalField(max_digits=14, decimal_places=2)
    creado_por = models.ForeignKey("security.ModeloUsuario", on_delete=models.PROTECT, db_column="creado_por_id", related_name="planes_pago_creados")
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "plan_pago"
        constraints = [
            models.CheckConstraint(condition=Q(numero_cuotas__gt=0), name="ck_plan_numero_cuotas_positivo"),
            models.CheckConstraint(condition=Q(numero_cuotas__lte=120), name="ck_plan_numero_cuotas_maximo"),
            models.CheckConstraint(condition=Q(tasa_interes_mensual__gte=0, tasa_interes_mensual__lte=100), name="ck_plan_interes_rango"),
            models.CheckConstraint(condition=Q(capital_financiado__gt=0, pagado_previo__gte=0, interes_total__gte=0, total_plan__gt=0), name="ck_plan_importes_validos"),
            models.CheckConstraint(condition=Q(total_plan=models.F("capital_financiado") + models.F("interes_total")), name="ck_plan_total_coherente"),
        ]


class ModeloCuotaPlanPago(models.Model):
    id_cuota = models.AutoField(primary_key=True)
    plan = models.ForeignKey(ModeloPlanPago, on_delete=models.PROTECT, db_column="plan_id", related_name="cuotas")
    numero = models.PositiveSmallIntegerField()
    fecha_vencimiento = models.DateField()
    monto_capital = models.DecimalField(max_digits=14, decimal_places=2)
    monto_interes = models.DecimalField(max_digits=14, decimal_places=2)
    monto_total = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        db_table = "cuota_plan_pago"
        ordering = ["numero"]
        indexes = [
            models.Index(fields=["fecha_vencimiento"], name="idx_cuota_vencimiento"),
        ]
        constraints = [
            models.UniqueConstraint(fields=["plan", "numero"], name="uq_plan_numero_cuota"),
            models.CheckConstraint(condition=Q(numero__gt=0, monto_capital__gte=0, monto_interes__gte=0, monto_total__gt=0), name="ck_cuota_importes_validos"),
        ]


class ModeloAplicacionCuota(models.Model):
    id_aplicacion_cuota = models.AutoField(primary_key=True)
    aplicacion = models.ForeignKey(
        ModeloPagoAplicacion,
        on_delete=models.PROTECT,
        db_column="aplicacion_id",
        related_name="aplicaciones_cuotas",
    )
    cuota = models.ForeignKey(ModeloCuotaPlanPago, on_delete=models.PROTECT, db_column="cuota_id", related_name="aplicaciones_pago")
    monto_aplicado = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        db_table = "aplicacion_cuota_plan_pago"
        constraints = [
            models.UniqueConstraint(fields=["aplicacion", "cuota"], name="uq_aplicacion_venta_cuota"),
            models.CheckConstraint(condition=Q(monto_aplicado__gt=0), name="ck_aplicacion_cuota_positiva"),
        ]
