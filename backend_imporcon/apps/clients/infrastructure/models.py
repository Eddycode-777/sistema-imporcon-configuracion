from decimal import Decimal

from django.db import models
from django.db.models import Q

from apps.clients.domain.constants import ClasificacionCliente, EstadoCredito
from apps.security.infrastructure.models import ModeloUsuario


class ModeloClasificacionCliente(models.Model):
    codigo = models.CharField(
        primary_key=True, max_length=10,
        choices=[(v.value, v.value) for v in ClasificacionCliente],
    )
    nombre = models.CharField(max_length=60)
    porcentaje_descuento = models.DecimalField(max_digits=5, decimal_places=2)
    activo = models.BooleanField(default=True)
    actualizado_por = models.ForeignKey(
        ModeloUsuario, on_delete=models.PROTECT, null=True, blank=True,
        db_column="actualizado_por_id", related_name="clasificaciones_clientes_actualizadas",
    )
    fecha_actualizacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "clasificacion_cliente"
        constraints = [
            models.CheckConstraint(
                condition=Q(porcentaje_descuento__gte=0) & Q(porcentaje_descuento__lte=50),
                name="ck_clasificacion_cliente_descuento",
            ),
            models.CheckConstraint(
                condition=Q(codigo__in=["nuevo", "fijo"]),
                name="ck_clasificacion_cliente_codigo",
            ),
            models.CheckConstraint(
                condition=~Q(nombre=""), name="ck_clasificacion_cliente_nombre",
            ),
        ]


class ModeloCliente(models.Model):
    id_cliente = models.AutoField(primary_key=True)
    nombre_completo = models.CharField(max_length=180)
    nombre_negocio = models.CharField(max_length=180, blank=True, default="")
    ci = models.CharField(max_length=80, blank=True, default="")
    ci_normalizada = models.CharField(max_length=80, null=True, blank=True, unique=True)
    telefono = models.CharField(max_length=40, blank=True, default="")
    correo = models.EmailField(max_length=254, blank=True, default="")
    referencia_nombre = models.CharField(max_length=180, blank=True, default="")
    referencia_telefono = models.CharField(max_length=40, blank=True, default="")
    referencia_relacion = models.CharField(max_length=80, blank=True, default="")
    clasificacion = models.ForeignKey(
        ModeloClasificacionCliente,
        on_delete=models.PROTECT,
        db_column="clasificacion",
        related_name="clientes",
        default=ClasificacionCliente.NUEVO.value,
    )
    estado_credito = models.CharField(
        max_length=12,
        choices=[(v.value, v.value) for v in EstadoCredito],
        default=EstadoCredito.SUSPENDIDO.value,
    )
    limite_creditos_activos = models.PositiveSmallIntegerField(default=2)
    limite_credito_bs = models.DecimalField(
        max_digits=14, decimal_places=2, default=Decimal("5000.00")
    )
    observaciones = models.TextField(blank=True, default="")
    activo = models.BooleanField(default=True)
    creado_por = models.ForeignKey(
        ModeloUsuario, on_delete=models.PROTECT, db_column="creado_por_id",
        related_name="clientes_creados",
    )
    actualizado_por = models.ForeignKey(
        ModeloUsuario, on_delete=models.PROTECT, db_column="actualizado_por_id",
        related_name="clientes_actualizados",
    )
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "cliente"
        ordering = ["nombre_completo", "id_cliente"]
        indexes = [
            models.Index(
                fields=["activo", "nombre_completo"],
                name="idx_cliente_activo_nombre",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=~Q(nombre_completo=""),
                name="ck_cliente_nombre_no_vacio",
            ),
            models.CheckConstraint(
                condition=(
                    Q(ci="", ci_normalizada__isnull=True)
                    | (~Q(ci="") & Q(ci_normalizada__isnull=False))
                ),
                name="ck_cliente_ci_normalizada_coherente",
            ),
            models.CheckConstraint(
                condition=Q(estado_credito__in=["habilitado", "suspendido"]),
                name="ck_cliente_estado_credito",
            ),
            models.CheckConstraint(
                condition=Q(limite_creditos_activos__gte=1),
                name="ck_cliente_limite_creditos_positivo",
            ),
            models.CheckConstraint(
                condition=Q(limite_credito_bs__gt=0),
                name="ck_cliente_limite_monto_positivo",
            ),
            models.CheckConstraint(
                condition=Q(limite_credito_bs__lte=Decimal("10000.00")),
                name="ck_cliente_limite_monto_maximo",
            ),
        ]

    def __str__(self):
        return self.nombre_completo
