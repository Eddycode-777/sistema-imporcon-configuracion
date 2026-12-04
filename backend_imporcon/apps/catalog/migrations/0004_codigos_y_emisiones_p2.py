import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0003_categoria_principal_unica"),
        ("security", "0002_modelousuario_avatar_modelousuario_usa_2fa"),
    ]

    operations = [
        migrations.CreateModel(
            name="ModeloCodigoPresentacion",
            fields=[
                ("id_codigo", models.AutoField(primary_key=True, serialize=False)),
                ("valor", models.CharField(max_length=64, unique=True)),
                ("simbologia", models.CharField(choices=[("ean13", "ean13"), ("code128", "code128")], max_length=12)),
                ("origen", models.CharField(choices=[("gtin_autorizado", "gtin_autorizado"), ("interno_generado", "interno_generado")], max_length=24)),
                ("estado", models.CharField(choices=[("vigente", "vigente"), ("retirado", "retirado")], default="vigente", max_length=10)),
                ("fecha_creacion", models.DateTimeField(auto_now_add=True)),
                ("fecha_primera_emision", models.DateTimeField(blank=True, null=True)),
                ("fecha_retiro", models.DateTimeField(blank=True, null=True)),
                ("motivo_retiro", models.TextField(blank=True, default="")),
                ("presentacion", models.ForeignKey(db_column="presentacion_id", on_delete=django.db.models.deletion.PROTECT, related_name="codigos_presentacion", to="catalog.modelopresentacion")),
                ("usuario", models.ForeignKey(db_column="usuario_id", on_delete=django.db.models.deletion.PROTECT, related_name="codigos_catalogo_asignados", to="security.modelousuario")),
                ("usuario_retiro", models.ForeignKey(blank=True, db_column="usuario_retiro_id", null=True, on_delete=django.db.models.deletion.PROTECT, related_name="codigos_catalogo_retirados", to="security.modelousuario")),
            ],
            options={"db_table": "codigo_presentacion", "ordering": ["-fecha_creacion"]},
        ),
        migrations.CreateModel(
            name="ModeloEmisionEtiqueta",
            fields=[
                ("id_emision", models.AutoField(primary_key=True, serialize=False)),
                ("accion", models.CharField(choices=[("impresion", "impresion"), ("descarga", "descarga")], max_length=12)),
                ("formato", models.CharField(choices=[("pdf", "pdf"), ("svg", "svg")], max_length=8)),
                ("copias", models.PositiveIntegerField(default=1)),
                ("fecha", models.DateTimeField(auto_now_add=True)),
                ("codigo", models.ForeignKey(db_column="codigo_id", on_delete=django.db.models.deletion.PROTECT, related_name="emisiones", to="catalog.modelocodigopresentacion")),
                ("usuario", models.ForeignKey(db_column="usuario_id", on_delete=django.db.models.deletion.PROTECT, related_name="emisiones_etiqueta_catalogo", to="security.modelousuario")),
            ],
            options={"db_table": "emision_etiqueta", "ordering": ["-fecha"]},
        ),
        migrations.AddConstraint(
            model_name="modelocodigopresentacion",
            constraint=models.UniqueConstraint(condition=models.Q(estado="vigente"), fields=("presentacion",), name="uq_codigo_vigente_presentacion"),
        ),
        migrations.AddConstraint(
            model_name="modelocodigopresentacion",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(estado="vigente", fecha_retiro__isnull=True, usuario_retiro__isnull=True, motivo_retiro="")
                    | models.Q(estado="retirado", fecha_retiro__isnull=False, usuario_retiro__isnull=False) & ~models.Q(motivo_retiro="")
                ),
                name="ck_codigo_retiro_consistente",
            ),
        ),
        migrations.AddConstraint(
            model_name="modeloemisionetiqueta",
            constraint=models.CheckConstraint(condition=models.Q(copias__gt=0), name="ck_emision_copias_positivas"),
        ),
    ]
