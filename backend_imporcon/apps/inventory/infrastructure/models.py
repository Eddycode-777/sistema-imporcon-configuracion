from django.db import models
from django.db.models import Q


class ModeloOperacionInventario(models.Model):
    id_operacion = models.AutoField(primary_key=True)
    tipo = models.CharField(max_length=30, choices=[
        ("apertura", "apertura"), ("ingreso_recepcion", "ingreso_recepcion"),
        ("salida_venta", "salida_venta"), ("perdida", "perdida"),
        ("recuperacion", "recuperacion"), ("correccion", "correccion"),
        ("anulacion", "anulacion"),
        ("conciliacion_recepcion", "conciliacion_recepcion"),
        ("ajuste_entrada", "ajuste_entrada"),
    ])
    origen = models.CharField(max_length=40)
    referencia_origen = models.CharField(max_length=160)
    clave_idempotencia = models.CharField(max_length=100, unique=True)
    huella_solicitud = models.CharField(max_length=64)
    responsable = models.ForeignKey("security.ModeloUsuario", on_delete=models.PROTECT, db_column="responsable_id", related_name="operaciones_inventario")
    fecha_confirmacion = models.DateTimeField(auto_now_add=True)
    motivo = models.TextField(blank=True, default="")
    class Meta:
        db_table = "operacion_inventario"
        indexes = [models.Index(fields=["tipo", "fecha_confirmacion"], name="idx_op_inv_tipo_fecha")]
        constraints = [models.UniqueConstraint(fields=["origen", "referencia_origen"], name="uq_operacion_origen_referencia")]


class ModeloConfiguracionInventario(models.Model):
    producto = models.OneToOneField("catalog.ModeloProducto", primary_key=True, on_delete=models.PROTECT, db_column="producto_id", related_name="configuracion_inventario")
    stock_minimo_base = models.PositiveBigIntegerField(null=True, blank=True)
    operacion_apertura = models.OneToOneField(ModeloOperacionInventario, null=True, blank=True, on_delete=models.PROTECT, db_column="operacion_apertura_id", related_name="configuracion_abierta")
    class Meta: db_table = "configuracion_inventario"


class ModeloMovimientoInventario(models.Model):
    id_movimiento = models.AutoField(primary_key=True)
    operacion = models.ForeignKey(ModeloOperacionInventario, on_delete=models.PROTECT, db_column="operacion_id", related_name="movimientos")
    producto = models.ForeignKey("catalog.ModeloProducto", on_delete=models.PROTECT, db_column="producto_id", related_name="movimientos_inventario")
    presentacion = models.ForeignKey("catalog.ModeloPresentacion", on_delete=models.PROTECT, db_column="presentacion_id", related_name="movimientos_inventario")
    direccion = models.CharField(max_length=8, choices=[("entrada", "entrada"), ("salida", "salida")])
    cantidad_presentacion = models.PositiveBigIntegerField()
    factor_base_aplicado = models.PositiveBigIntegerField()
    cantidad_base = models.PositiveBigIntegerField()
    referencia_detalle_origen = models.CharField(max_length=180)
    class Meta:
        db_table = "movimiento_inventario"
        indexes = [models.Index(fields=["producto", "operacion"], name="idx_mov_inv_prod_op")]
        constraints = [
            models.CheckConstraint(condition=Q(cantidad_presentacion__gt=0, factor_base_aplicado__gt=0, cantidad_base__gt=0), name="ck_movimiento_cantidades_positivas"),
            models.CheckConstraint(condition=Q(direccion__in=["entrada", "salida"]), name="ck_movimiento_direccion"),
        ]


class ModeloUbicacion(models.Model):
    id_ubicacion = models.AutoField(primary_key=True)
    tipo = models.CharField(max_length=12, choices=[("zona", "zona"), ("estructura", "estructura"), ("posicion", "posicion")])
    padre = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="hijas", db_column="padre_id")
    codigo = models.CharField(max_length=20)
    nombre = models.CharField(max_length=120)
    descripcion = models.TextField(blank=True, default="")
    activa = models.BooleanField(default=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "ubicacion_inventario"
        ordering = ["tipo", "codigo"]
        constraints = [
            models.UniqueConstraint(fields=["codigo"], condition=Q(padre__isnull=True), name="uq_ubicacion_zona_codigo"),
            models.UniqueConstraint(fields=["padre", "codigo"], condition=Q(padre__isnull=False), name="uq_ubicacion_hija_codigo"),
        ]


class ModeloProductoUbicacion(models.Model):
    id_producto_ubicacion = models.AutoField(primary_key=True)
    producto = models.ForeignKey("catalog.ModeloProducto", on_delete=models.PROTECT, related_name="ubicaciones_inventario", db_column="producto_id")
    ubicacion = models.ForeignKey(ModeloUbicacion, on_delete=models.PROTECT, related_name="productos_asignados", db_column="ubicacion_id")
    fecha_asignacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "producto_ubicacion"
        constraints = [models.UniqueConstraint(fields=["producto", "ubicacion"], name="uq_producto_ubicacion")]


class ModeloCasoInventario(models.Model):
    id_caso = models.AutoField(primary_key=True)
    producto = models.ForeignKey("catalog.ModeloProducto", on_delete=models.PROTECT, related_name="casos_inventario", db_column="producto_id")
    motivo = models.CharField(max_length=12, choices=[("faltante", "faltante"), ("dano", "dano")])
    estado = models.CharField(max_length=24, choices=[("pendiente", "pendiente"), ("confirmado", "confirmado"), ("cerrado_sin_perdida", "cerrado_sin_perdida"), ("anulado", "anulado")], default="pendiente")
    presentacion = models.ForeignKey("catalog.ModeloPresentacion", null=True, blank=True, on_delete=models.PROTECT, related_name="casos_inventario", db_column="presentacion_id")
    cantidad_reportada = models.PositiveBigIntegerField(null=True, blank=True)
    explicacion = models.TextField()
    fotografia = models.ImageField(upload_to="inventario/casos/", null=True, blank=True)
    clave_idempotencia = models.CharField(max_length=100, unique=True)
    huella_solicitud = models.CharField(max_length=64, blank=True, default="")
    creado_por = models.ForeignKey("security.ModeloUsuario", on_delete=models.PROTECT, related_name="casos_inventario_creados", db_column="creado_por_id")
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "caso_inventario"
        ordering = ["-fecha_creacion"]
        indexes = [
            models.Index(fields=["estado", "fecha_creacion"], name="idx_caso_inv_estado_fecha"),
            models.Index(fields=["producto", "fecha_creacion"], name="idx_caso_inv_prod_fecha"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(cantidad_reportada__isnull=True) | Q(cantidad_reportada__gt=0), name="ck_caso_cantidad_positiva"),
            models.CheckConstraint(condition=Q(motivo__in=["faltante", "dano"]), name="ck_caso_inv_motivo"),
            models.CheckConstraint(condition=Q(estado__in=["pendiente", "confirmado", "cerrado_sin_perdida", "anulado"]), name="ck_caso_inv_estado"),
        ]


class ModeloAccionAjusteInventario(models.Model):
    id_accion = models.AutoField(primary_key=True)
    tipo = models.CharField(max_length=28, choices=[("perdida", "perdida"), ("recuperacion", "recuperacion"), ("correccion", "correccion"), ("anulacion", "anulacion"), ("conciliacion_recepcion", "conciliacion_recepcion"), ("ajuste_entrada", "ajuste_entrada")])
    caso = models.ForeignKey(ModeloCasoInventario, null=True, blank=True, on_delete=models.PROTECT, related_name="acciones", db_column="caso_inventario_id")
    operacion_origen = models.ForeignKey(ModeloOperacionInventario, null=True, blank=True, on_delete=models.PROTECT, related_name="acciones_correctivas", db_column="operacion_origen_id")
    accion_corregida = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="rectificaciones", db_column="accion_corregida_id")
    ingreso_catalogo = models.ForeignKey("catalog.ModeloIngresoCatalogo", null=True, blank=True, on_delete=models.PROTECT, related_name="conciliaciones_inventario", db_column="ingreso_catalogo_id")
    motivo = models.CharField(max_length=40)
    explicacion = models.TextField()
    fotografia = models.ImageField(upload_to="inventario/ajustes/", null=True, blank=True)
    estado = models.CharField(max_length=10, choices=[("borrador", "borrador"), ("confirmada", "confirmada")], default="confirmada")
    revision_origen = models.CharField(max_length=120, blank=True, default="")
    resumen_aplicado = models.JSONField(default=dict)
    operacion_inventario = models.OneToOneField(ModeloOperacionInventario, null=True, blank=True, on_delete=models.PROTECT, related_name="accion_ajuste", db_column="operacion_inventario_id")
    clave_idempotencia = models.CharField(max_length=100, unique=True)
    creado_por = models.ForeignKey("security.ModeloUsuario", on_delete=models.PROTECT, related_name="ajustes_inventario_creados", db_column="creado_por_id")
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    confirmado_por = models.ForeignKey("security.ModeloUsuario", null=True, blank=True, on_delete=models.PROTECT, related_name="ajustes_inventario_confirmados", db_column="confirmado_por_id")
    fecha_confirmacion = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "accion_ajuste_inventario"
        ordering = ["-fecha_creacion"]
        indexes = [models.Index(fields=["caso", "fecha_creacion"], name="idx_acc_inv_caso_fecha")]
        constraints = [models.CheckConstraint(condition=Q(estado__in=["borrador", "confirmada"]), name="ck_accion_inv_estado")]


class ModeloHistorialCasoInventario(models.Model):
    id_historial = models.AutoField(primary_key=True)
    caso = models.ForeignKey(ModeloCasoInventario, on_delete=models.PROTECT, related_name="historial", db_column="caso_inventario_id")
    accion = models.CharField(max_length=30)
    explicacion = models.TextField()
    usuario = models.ForeignKey("security.ModeloUsuario", on_delete=models.PROTECT, related_name="historial_casos_inventario", db_column="usuario_id")
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "historial_caso_inventario"
        ordering = ["-fecha"]
        indexes = [models.Index(fields=["caso", "fecha"], name="idx_hist_inv_caso_fecha")]
