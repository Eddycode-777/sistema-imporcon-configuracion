import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0009_modeloingresocatalogo_idempotencia"),
        ("security", "0005_vincular_otp_cambio_email"),
        ("sales", "0006_modeloaplicacioncuota_modelocuotaplanpago_and_more"),
    ]

    operations = [
        migrations.CreateModel(
            name="ModeloAsignacionProductoPreparacion",
            fields=[
                ("id_asignacion_producto", models.AutoField(primary_key=True, serialize=False)),
                ("fecha_asignacion", models.DateTimeField()),
                ("activo", models.BooleanField(default=True)),
                ("fecha_liberacion", models.DateTimeField(blank=True, null=True)),
                ("motivo_liberacion", models.CharField(blank=True, default="", max_length=20)),
                ("liberado_por", models.ForeignKey(blank=True, db_column="liberado_por_id", null=True, on_delete=django.db.models.deletion.PROTECT, related_name="productos_preparacion_liberados", to="security.modelousuario")),
                ("pedido", models.ForeignKey(db_column="pedido_id", on_delete=django.db.models.deletion.PROTECT, related_name="asignaciones_producto", to="sales.modelopedidoventa")),
                ("producto", models.ForeignKey(db_column="producto_id", on_delete=django.db.models.deletion.PROTECT, related_name="asignaciones_preparacion", to="catalog.modeloproducto")),
                ("usuario", models.ForeignKey(db_column="usuario_id", on_delete=django.db.models.deletion.PROTECT, related_name="productos_preparacion_asignados", to="security.modelousuario")),
            ],
            options={
                "db_table": "asignacion_producto_preparacion",
                "constraints": [
                    models.UniqueConstraint(condition=models.Q(("activo", True)), fields=("pedido", "producto"), name="uq_producto_preparacion_activo"),
                ],
            },
        ),
    ]
