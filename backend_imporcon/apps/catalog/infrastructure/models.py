from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Lower

from apps.catalog.domain.constants import (
    AccionEmision,
    EstadoCodigo,
    FormatoEmision,
    OrigenCodigo,
    SimbologiaCodigo,
    EstadoGtin,
)


class ModeloCategoria(models.Model):
    id_categoria = models.AutoField(primary_key=True)
    nombre = models.CharField(max_length=120)
    categoria_padre = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="subcategorias",
        db_column="categoria_padre_id",
    )
    activa = models.BooleanField(default=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "categoria"
        ordering = ["categoria_padre_id", "nombre"]
        constraints = [
            models.UniqueConstraint(
                Lower("nombre"),
                "categoria_padre",
                condition=Q(categoria_padre__isnull=False),
                name="uq_categoria_nombre_padre_ci",
            ),
            models.UniqueConstraint(
                Lower("nombre"),
                condition=Q(categoria_padre__isnull=True),
                name="uq_categoria_principal_nombre_ci",
            ),
            models.CheckConstraint(condition=~Q(nombre=""), name="ck_categoria_nombre_no_vacio"),
        ]

    def __str__(self):
        return self.nombre


class ModeloProducto(models.Model):
    id_producto = models.AutoField(primary_key=True)
    codigo_interno = models.CharField(max_length=20, unique=True, editable=False)
    nombre = models.CharField(max_length=200)
    categoria = models.ForeignKey(ModeloCategoria, on_delete=models.PROTECT, related_name="productos", db_column="categoria_id")
    familia_predictiva = models.ForeignKey(
        "forecasting.ModeloFamiliaPredictiva",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="productos",
        db_column="familia_predictiva_id",
    )
    descripcion = models.TextField(blank=True, default="")
    activo = models.BooleanField(default=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "producto"
        ordering = ["nombre"]
        constraints = [
            models.UniqueConstraint(
                Lower("nombre"),
                "categoria",
                name="uq_producto_nombre_categoria_ci",
            ),
            models.CheckConstraint(condition=~Q(nombre=""), name="ck_producto_nombre_no_vacio"),
        ]
        indexes = [
            models.Index(fields=["familia_predictiva", "activo"], name="idx_producto_familia_activo"),
        ]

    def __str__(self):
        return self.nombre


class ModeloPresentacion(models.Model):
    id_presentacion = models.AutoField(primary_key=True)
    producto = models.ForeignKey(ModeloProducto, on_delete=models.PROTECT, related_name="presentaciones", db_column="producto_id")
    nombre = models.CharField(max_length=120)
    presentacion_contenida = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="presentaciones_superiores", db_column="presentacion_contenida_id")
    cantidad_contenida = models.PositiveIntegerField(default=1)
    precio_lista_bs = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    activa = models.BooleanField(default=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "presentacion_producto"
        ordering = ["producto_id", "id_presentacion"]
        constraints = [
            models.UniqueConstraint(
                Lower("nombre"),
                "producto",
                name="uq_presentacion_producto_nombre_ci",
            ),
            models.UniqueConstraint(
                fields=["producto"],
                condition=Q(presentacion_contenida__isnull=True),
                name="uq_presentacion_base_producto",
            ),
            models.CheckConstraint(
                condition=models.Q(cantidad_contenida__gt=0),
                name="ck_presentacion_cantidad_positiva",
            ),
            models.CheckConstraint(
                condition=Q(precio_lista_bs__isnull=True) | Q(precio_lista_bs__gte=0),
                name="ck_presentacion_precio_no_negativo",
            ),
            models.CheckConstraint(
                condition=~Q(id_presentacion=F("presentacion_contenida_id")),
                name="ck_presentacion_no_autocontenida",
            ),
            models.CheckConstraint(condition=~Q(nombre=""), name="ck_presentacion_nombre_no_vacio"),
        ]

    def __str__(self):
        return f"{self.producto.nombre} - {self.nombre}"


class ModeloEtiqueta(models.Model):
    id_etiqueta = models.AutoField(primary_key=True)
    nombre = models.CharField(max_length=80)
    activa = models.BooleanField(default=True)

    class Meta:
        db_table = "etiqueta"
        ordering = ["nombre"]
        constraints = [
            models.UniqueConstraint(Lower("nombre"), name="uq_etiqueta_nombre_ci"),
            models.CheckConstraint(condition=~Q(nombre=""), name="ck_etiqueta_nombre_no_vacio"),
        ]

    def __str__(self):
        return self.nombre


class ModeloProductoEtiqueta(models.Model):
    id_producto_etiqueta = models.AutoField(primary_key=True)
    producto = models.ForeignKey(ModeloProducto, on_delete=models.CASCADE, related_name="etiquetas_producto", db_column="producto_id")
    etiqueta = models.ForeignKey(ModeloEtiqueta, on_delete=models.PROTECT, related_name="productos_etiquetados", db_column="etiqueta_id")

    class Meta:
        db_table = "producto_etiqueta"
        constraints = [models.UniqueConstraint(fields=["producto", "etiqueta"], name="uq_producto_etiqueta")]


class ModeloProductoFoto(models.Model):
    id_foto = models.AutoField(primary_key=True)
    producto = models.ForeignKey(ModeloProducto, on_delete=models.CASCADE, related_name="fotos", db_column="producto_id")
    archivo_url = models.CharField(max_length=500)
    es_principal = models.BooleanField(default=False)
    orden = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "producto_foto"
        ordering = ["orden", "id_foto"]
        constraints = [
            models.UniqueConstraint(
                fields=["producto"],
                condition=Q(es_principal=True),
                name="uq_foto_principal_producto",
            )
        ]


class ModeloCodigoPresentacion(models.Model):
    id_codigo = models.AutoField(primary_key=True)
    presentacion = models.ForeignKey(
        ModeloPresentacion,
        on_delete=models.PROTECT,
        related_name="codigos_presentacion",
        db_column="presentacion_id",
    )
    valor = models.CharField(max_length=64, unique=True)
    simbologia = models.CharField(
        max_length=12,
        choices=[(item.value, item.value) for item in SimbologiaCodigo],
    )
    origen = models.CharField(
        max_length=24,
        choices=[(item.value, item.value) for item in OrigenCodigo],
    )
    estado = models.CharField(
        max_length=10,
        choices=[(item.value, item.value) for item in EstadoCodigo],
        default=EstadoCodigo.VIGENTE.value,
    )
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    usuario = models.ForeignKey(
        "security.ModeloUsuario",
        on_delete=models.PROTECT,
        related_name="codigos_catalogo_asignados",
        db_column="usuario_id",
    )
    fecha_primera_emision = models.DateTimeField(null=True, blank=True)
    fecha_retiro = models.DateTimeField(null=True, blank=True)
    usuario_retiro = models.ForeignKey(
        "security.ModeloUsuario",
        on_delete=models.PROTECT,
        related_name="codigos_catalogo_retirados",
        db_column="usuario_retiro_id",
        null=True,
        blank=True,
    )
    motivo_retiro = models.TextField(blank=True, default="")

    class Meta:
        db_table = "codigo_presentacion"
        ordering = ["-fecha_creacion"]
        constraints = [
            models.UniqueConstraint(
                fields=["presentacion"],
                condition=Q(estado=EstadoCodigo.VIGENTE.value),
                name="uq_codigo_vigente_presentacion",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        estado=EstadoCodigo.VIGENTE.value,
                        fecha_retiro__isnull=True,
                        usuario_retiro__isnull=True,
                        motivo_retiro="",
                    )
                    | Q(
                        estado=EstadoCodigo.RETIRADO.value,
                        fecha_retiro__isnull=False,
                        usuario_retiro__isnull=False,
                    ) & ~Q(motivo_retiro="")
                ),
                name="ck_codigo_retiro_consistente",
            ),
        ]


class ModeloGtinAutorizado(models.Model):
    id_gtin = models.AutoField(primary_key=True)
    valor = models.CharField(max_length=13, unique=True)
    estado = models.CharField(
        max_length=12,
        choices=[(item.value, item.value) for item in EstadoGtin],
        default=EstadoGtin.DISPONIBLE.value,
    )
    procedencia = models.CharField(max_length=40, default="GS1")
    referencia = models.CharField(max_length=200, blank=True, default="")
    usuario = models.ForeignKey(
        "security.ModeloUsuario",
        on_delete=models.PROTECT,
        related_name="gtins_catalogo_registrados",
        db_column="usuario_id",
    )
    codigo_asignado = models.OneToOneField(
        ModeloCodigoPresentacion,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="gtin_autorizado",
        db_column="codigo_asignado_id",
    )
    fecha_registro = models.DateTimeField(auto_now_add=True)
    fecha_asignacion = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "gtin_autorizado"
        ordering = ["estado", "valor"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(estado=EstadoGtin.DISPONIBLE.value, codigo_asignado__isnull=True)
                    | Q(
                        estado__in=[
                            EstadoGtin.ASIGNADO.value,
                            EstadoGtin.RETIRADO.value,
                        ],
                        codigo_asignado__isnull=False,
                    )
                ),
                name="ck_gtin_estado_asignacion",
            )
        ]


class ModeloEmisionEtiqueta(models.Model):
    id_emision = models.AutoField(primary_key=True)
    codigo = models.ForeignKey(
        ModeloCodigoPresentacion,
        on_delete=models.PROTECT,
        related_name="emisiones",
        db_column="codigo_id",
    )
    accion = models.CharField(
        max_length=12,
        choices=[(item.value, item.value) for item in AccionEmision],
    )
    formato = models.CharField(
        max_length=8,
        choices=[(item.value, item.value) for item in FormatoEmision],
    )
    copias = models.PositiveIntegerField(default=1)
    usuario = models.ForeignKey(
        "security.ModeloUsuario",
        on_delete=models.PROTECT,
        related_name="emisiones_etiqueta_catalogo",
        db_column="usuario_id",
    )
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "emision_etiqueta"
        ordering = ["-fecha"]
        constraints = [
            models.CheckConstraint(
                condition=Q(copias__gt=0),
                name="ck_emision_copias_positivas",
            )
        ]


class ModeloCatalogacionLinea(models.Model):
    id_catalogacion = models.AutoField(primary_key=True)
    linea_pedido = models.OneToOneField("supply.ModeloLineaPedido", on_delete=models.PROTECT, db_column="linea_pedido_id", related_name="catalogacion_producto")
    estado = models.CharField(max_length=15, choices=[("en_revision", "en_revision"), ("confirmada", "confirmada")], default="en_revision")
    requiere_desglose = models.BooleanField(default=False)
    desglose_completo = models.BooleanField(default=False)
    responsable_confirmacion = models.ForeignKey("security.ModeloUsuario", null=True, blank=True, on_delete=models.PROTECT, db_column="responsable_confirmacion_id", related_name="catalogaciones_confirmadas")
    fecha_confirmacion = models.DateTimeField(null=True, blank=True)
    observacion = models.TextField(blank=True, default="")
    class Meta:
        db_table = "catalogacion_linea"
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(
                        estado="confirmada",
                        responsable_confirmacion__isnull=False,
                        fecha_confirmacion__isnull=False,
                    )
                    | Q(
                        estado="en_revision",
                        responsable_confirmacion__isnull=True,
                        fecha_confirmacion__isnull=True,
                    )
                ),
                name="ck_catalogacion_confirmacion_consistente",
            )
        ]


class ModeloVinculoCatalogoDetalle(models.Model):
    id_vinculo = models.AutoField(primary_key=True)
    catalogacion = models.ForeignKey(ModeloCatalogacionLinea, on_delete=models.PROTECT, db_column="catalogacion_linea_id", related_name="vinculos")
    presentacion = models.ForeignKey(ModeloPresentacion, on_delete=models.PROTECT, db_column="presentacion_id", related_name="vinculos_abastecimiento")
    cantidad_referencia_base = models.DecimalField(max_digits=18, decimal_places=3, null=True, blank=True)
    contexto_conversion = models.JSONField(default=dict)
    estado = models.CharField(max_length=10, choices=[("vigente", "vigente"), ("retirado", "retirado")], default="vigente")
    creado_por = models.ForeignKey("security.ModeloUsuario", on_delete=models.PROTECT, db_column="creado_por_id", related_name="vinculos_catalogo_creados")
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    class Meta:
        db_table = "vinculo_catalogo_detalle"
        constraints = [
            models.UniqueConstraint(
                fields=["catalogacion", "presentacion"],
                condition=Q(estado="vigente"),
                name="uq_vinculo_presentacion_vigente",
            ),
            models.CheckConstraint(
                condition=Q(cantidad_referencia_base__isnull=True)
                | Q(cantidad_referencia_base__gte=0),
                name="ck_vinculo_cantidad_no_negativa",
            ),
        ]


class ModeloDistribucionIncidenciaCatalogo(models.Model):
    id_distribucion = models.AutoField(primary_key=True)
    incidencia = models.ForeignKey("supply.ModeloIncidenciaRecepcion", on_delete=models.PROTECT, db_column="incidencia_recepcion_id", related_name="distribuciones_catalogo")
    vinculo = models.ForeignKey(ModeloVinculoCatalogoDetalle, on_delete=models.PROTECT, db_column="vinculo_catalogo_detalle_id", related_name="distribuciones_incidencia")
    presentacion_interpretada = models.ForeignKey(ModeloPresentacion, on_delete=models.PROTECT, db_column="presentacion_interpretada_id", related_name="interpretaciones_incidencia")
    cantidad_afectada_original = models.DecimalField(max_digits=18, decimal_places=3)
    cantidad_recuperada_original = models.DecimalField(max_digits=18, decimal_places=3)
    factor_aplicado = models.PositiveBigIntegerField()
    afectadas_base = models.DecimalField(max_digits=18, decimal_places=3)
    recuperadas_base = models.DecimalField(max_digits=18, decimal_places=3)
    responsable = models.ForeignKey("security.ModeloUsuario", on_delete=models.PROTECT, db_column="responsable_id", related_name="distribuciones_incidencia_catalogo")
    fecha = models.DateTimeField(auto_now_add=True)
    class Meta:
        db_table = "distribucion_incidencia_catalogo"
        constraints = [
            models.UniqueConstraint(fields=["incidencia", "vinculo"], name="uq_distribucion_incidencia_vinculo"),
            models.CheckConstraint(
                condition=Q(cantidad_afectada_original__gte=0),
                name="ck_distribucion_afectada_no_negativa",
            ),
            models.CheckConstraint(
                condition=Q(cantidad_recuperada_original__gte=0)
                & Q(cantidad_recuperada_original__lte=F("cantidad_afectada_original")),
                name="ck_distribucion_recuperada_valida",
            ),
            models.CheckConstraint(
                condition=Q(afectadas_base__gte=0),
                name="ck_distribucion_afectada_base_no_neg",
            ),
            models.CheckConstraint(
                condition=Q(recuperadas_base__gte=0)
                & Q(recuperadas_base__lte=F("afectadas_base")),
                name="ck_distribucion_recuperada_base_valida",
            ),
        ]


class ModeloIngresoCatalogo(models.Model):
    id_ingreso = models.AutoField(primary_key=True)
    vinculo = models.ForeignKey(ModeloVinculoCatalogoDetalle, on_delete=models.PROTECT, db_column="vinculo_catalogo_detalle_id", related_name="ingresos")
    recepcion = models.ForeignKey("supply.ModeloRecepcionContenedor", on_delete=models.PROTECT, db_column="recepcion_id", related_name="ingresos_catalogo")
    cantidad_utilizable_base = models.DecimalField(max_digits=18, decimal_places=3)
    revision_aplicada = models.JSONField(default=dict)
    huella_revision = models.CharField(max_length=64)
    clave_idempotencia = models.CharField(max_length=100, null=True, blank=True, unique=True)
    huella_solicitud = models.CharField(max_length=64, null=True, blank=True)
    operacion_inventario = models.OneToOneField("inventory.ModeloOperacionInventario", null=True, blank=True, on_delete=models.PROTECT, db_column="operacion_inventario_id", related_name="ingreso_catalogo")
    responsable = models.ForeignKey("security.ModeloUsuario", on_delete=models.PROTECT, db_column="responsable_id", related_name="ingresos_catalogo")
    fecha_confirmacion = models.DateTimeField(auto_now_add=True)
    class Meta:
        db_table = "ingreso_catalogo"
        constraints = [models.UniqueConstraint(fields=["vinculo", "recepcion"], name="uq_ingreso_vinculo_recepcion"), models.CheckConstraint(condition=Q(cantidad_utilizable_base__gte=0), name="ck_ingreso_utilizable_no_negativo")]


class ModeloHistorialCatalogacion(models.Model):
    id_historial = models.AutoField(primary_key=True)
    catalogacion = models.ForeignKey(ModeloCatalogacionLinea, on_delete=models.PROTECT, db_column="catalogacion_linea_id", related_name="historial")
    vinculo = models.ForeignKey(ModeloVinculoCatalogoDetalle, null=True, blank=True, on_delete=models.PROTECT, db_column="vinculo_id", related_name="historial")
    accion = models.CharField(max_length=30)
    valores_anteriores = models.JSONField(null=True, blank=True)
    valores_nuevos = models.JSONField(null=True, blank=True)
    motivo = models.TextField(blank=True, default="")
    usuario = models.ForeignKey("security.ModeloUsuario", on_delete=models.PROTECT, db_column="usuario_id", related_name="historial_catalogacion")
    fecha = models.DateTimeField(auto_now_add=True)
    class Meta: db_table = "historial_catalogacion"
