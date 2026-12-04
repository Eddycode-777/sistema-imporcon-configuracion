from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower


class ModeloFamiliaPredictiva(models.Model):
    id_familia_predictiva = models.AutoField(primary_key=True)
    codigo = models.CharField(max_length=80, unique=True)
    nombre = models.CharField(max_length=120)
    descripcion = models.CharField(max_length=300, blank=True, default="")
    activa = models.BooleanField(default=True)
    creada_en = models.DateTimeField(auto_now_add=True)
    actualizada_en = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "familia_predictiva"
        ordering = ["nombre"]
        constraints = [
            models.UniqueConstraint(Lower("nombre"), name="uq_familia_predictiva_nombre_ci"),
            models.CheckConstraint(condition=~Q(codigo=""), name="ck_familia_predictiva_codigo_no_vacio"),
            models.CheckConstraint(condition=~Q(nombre=""), name="ck_familia_predictiva_nombre_no_vacio"),
        ]

    def __str__(self):
        return f"{self.codigo} - {self.nombre}"


class ModeloEjecucionPredictiva(models.Model):
    """Snapshot reproducible del paquete Prophet usado en una planificacion."""

    id_ejecucion = models.BigAutoField(primary_key=True)
    identificador_paquete = models.CharField(max_length=64)
    version_dataset = models.CharField(max_length=80)
    origen_datos = models.CharField(max_length=40)
    fecha_corte = models.DateField()
    fecha_entrenamiento = models.DateTimeField(null=True, blank=True)
    configuracion = models.JSONField(default=dict)
    metricas = models.JSONField(default=dict)
    artefactos = models.JSONField(default=dict)
    parametros_ejecucion = models.JSONField(default=dict)
    ejecutada_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "ejecucion_predictiva"
        ordering = ["-ejecutada_en", "-id_ejecucion"]
        constraints = [
            models.CheckConstraint(
                condition=~Q(identificador_paquete=""),
                name="ck_ejec_pred_paquete_no_vacio",
            ),
            models.CheckConstraint(
                condition=~Q(version_dataset=""),
                name="ck_ejec_pred_version_no_vacia",
            ),
            models.CheckConstraint(
                condition=~Q(origen_datos=""),
                name="ck_ejec_pred_origen_no_vacio",
            ),
        ]
        indexes = [
            models.Index(
                fields=["identificador_paquete", "-ejecutada_en"],
                name="idx_ejec_pred_paquete_fecha",
            )
        ]


class ModeloPlanificacionCompra(models.Model):
    """Cabecera de una recomendación guardada; no representa una compra confirmada."""

    id_planificacion = models.BigAutoField(primary_key=True)
    fecha_estimada_llegada = models.DateField()
    fecha_inicio_pronostico = models.DateField()
    fecha_inicio_cobertura = models.DateField()
    semanas_cobertura = models.PositiveSmallIntegerField()
    escenario = models.CharField(
        max_length=20,
        choices=[
            ("esperado", "esperado"),
            ("optimista", "optimista"),
            ("conservador", "conservador"),
        ],
        default="esperado",
    )
    estado = models.CharField(
        max_length=25,
        choices=[("guardada", "guardada"), ("borrador_creado", "borrador_creado")],
        default="guardada",
    )
    creada_por = models.ForeignKey(
        "security.ModeloUsuario",
        on_delete=models.PROTECT,
        db_column="creada_por_id",
        related_name="planificaciones_predictivas",
    )
    ejecucion_predictiva = models.ForeignKey(
        ModeloEjecucionPredictiva,
        on_delete=models.PROTECT,
        db_column="ejecucion_predictiva_id",
        related_name="planificaciones",
    )
    pedido_borrador = models.OneToOneField(
        "supply.ModeloPedido",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        db_column="pedido_borrador_id",
        related_name="planificacion_predictiva_origen",
    )
    clave_idempotencia_borrador = models.CharField(
        max_length=100, null=True, blank=True, unique=True
    )
    creada_en = models.DateTimeField(auto_now_add=True)
    actualizada_en = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "planificacion_compra_predictiva"
        ordering = ["-creada_en", "-id_planificacion"]
        constraints = [
            models.CheckConstraint(
                condition=Q(semanas_cobertura__gte=1, semanas_cobertura__lte=26),
                name="ck_plan_pred_semanas_1_26",
            ),
            models.CheckConstraint(
                condition=Q(escenario__in=["esperado", "optimista", "conservador"]),
                name="ck_plan_pred_escenario",
            ),
            models.CheckConstraint(
                condition=Q(estado__in=["guardada", "borrador_creado"]),
                name="ck_plan_pred_estado",
            ),
        ]


class ModeloPlanificacionFamilia(models.Model):
    id_planificacion_familia = models.BigAutoField(primary_key=True)
    planificacion = models.ForeignKey(
        ModeloPlanificacionCompra,
        on_delete=models.CASCADE,
        db_column="planificacion_id",
        related_name="familias",
    )
    familia = models.ForeignKey(
        ModeloFamiliaPredictiva,
        on_delete=models.PROTECT,
        db_column="familia_predictiva_id",
        related_name="planificaciones",
    )
    demanda_hasta_llegada = models.PositiveBigIntegerField()
    demanda_cobertura = models.PositiveBigIntegerField()
    limite_inferior_cobertura = models.PositiveBigIntegerField(default=0)
    limite_superior_cobertura = models.PositiveBigIntegerField(default=0)
    stock_fisico = models.BigIntegerField(null=True, blank=True)
    cantidad_reservada = models.PositiveBigIntegerField()
    stock_disponible = models.BigIntegerField(null=True, blank=True)
    stock_minimo = models.PositiveBigIntegerField()
    ingresos_antes_llegada = models.PositiveBigIntegerField()
    ingresos_durante_cobertura = models.PositiveBigIntegerField()
    stock_proyectado_llegada = models.BigIntegerField(null=True, blank=True)
    necesidad_recomendada_base = models.PositiveBigIntegerField(null=True, blank=True)
    estado_modelo = models.CharField(max_length=30)
    estado_calculo = models.CharField(max_length=35)
    origen_distribucion = models.CharField(max_length=30)
    suma_participacion = models.DecimalField(max_digits=7, decimal_places=4)
    advertencias = models.JSONField(default=list)

    class Meta:
        db_table = "planificacion_compra_familia"
        ordering = ["familia__nombre"]
        constraints = [
            models.UniqueConstraint(
                fields=["planificacion", "familia"],
                name="uq_plan_pred_familia",
            )
        ]


class ModeloPlanificacionProducto(models.Model):
    id_planificacion_producto = models.BigAutoField(primary_key=True)
    planificacion_familia = models.ForeignKey(
        ModeloPlanificacionFamilia,
        on_delete=models.CASCADE,
        db_column="planificacion_familia_id",
        related_name="productos",
    )
    producto = models.ForeignKey(
        "catalog.ModeloProducto",
        on_delete=models.PROTECT,
        db_column="producto_id",
        related_name="planificaciones_predictivas",
    )
    presentacion = models.ForeignKey(
        "catalog.ModeloPresentacion",
        on_delete=models.PROTECT,
        db_column="presentacion_id",
        related_name="planificaciones_predictivas",
    )
    ventas_comparables = models.PositiveBigIntegerField()
    producto_nuevo_sin_historial = models.BooleanField(default=False)
    participacion_porcentual = models.DecimalField(
        max_digits=7, decimal_places=4, null=True, blank=True
    )
    cantidad_objetivo_base = models.PositiveBigIntegerField(null=True, blank=True)
    factor_base = models.PositiveBigIntegerField()
    cantidad_presentaciones = models.PositiveBigIntegerField(null=True, blank=True)
    cantidad_compra_base = models.PositiveBigIntegerField(null=True, blank=True)
    excedente_empaque_base = models.PositiveBigIntegerField(null=True, blank=True)
    linea_pedido = models.OneToOneField(
        "supply.ModeloLineaPedido",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        db_column="linea_pedido_id",
        related_name="origen_planificacion_predictiva",
    )

    class Meta:
        db_table = "planificacion_compra_producto"
        ordering = ["producto__nombre"]
        constraints = [
            models.UniqueConstraint(
                fields=["planificacion_familia", "producto"],
                name="uq_plan_pred_producto",
            ),
            models.CheckConstraint(
                condition=Q(factor_base__gte=1),
                name="ck_plan_pred_factor_positivo",
            ),
            models.CheckConstraint(
                condition=(
                    Q(participacion_porcentual__isnull=True)
                    | Q(
                        participacion_porcentual__gte=0,
                        participacion_porcentual__lte=100,
                    )
                ),
                name="ck_plan_pred_participacion",
            ),
        ]
