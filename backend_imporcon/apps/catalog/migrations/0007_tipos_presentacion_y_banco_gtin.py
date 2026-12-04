import django.db.models.deletion
from django.db import migrations, models
from django.db.models import Q
from django.utils import timezone


def normalizar_catalogo(apps, schema_editor):
    Presentacion = apps.get_model("catalog", "ModeloPresentacion")
    Codigo = apps.get_model("catalog", "ModeloCodigoPresentacion")
    Gtin = apps.get_model("catalog", "ModeloGtinAutorizado")

    for presentacion in Presentacion.objects.all():
        if presentacion.presentacion_contenida_id is None:
            presentacion.tipo = "base_comercial"
        elif Codigo.objects.filter(
            presentacion_id=presentacion.pk,
            simbologia="code128",
            estado="vigente",
        ).exists():
            presentacion.tipo = "caja_interna"
        else:
            presentacion.tipo = "empaque_intermedio"
        presentacion.save(update_fields=["tipo"])

    ahora = timezone.now()
    for codigo in Codigo.objects.select_related("presentacion"):
        es_valido = (
            codigo.presentacion.tipo == "base_comercial" and codigo.simbologia == "ean13"
        ) or (
            codigo.presentacion.tipo == "caja_interna" and codigo.simbologia == "code128"
        )
        if codigo.estado == "vigente" and not es_valido:
            codigo.estado = "retirado"
            codigo.fecha_retiro = ahora
            codigo.usuario_retiro_id = codigo.usuario_id
            codigo.motivo_retiro = "Retirado al aplicar la política real de identificación del catálogo."
            codigo.save(update_fields=[
                "estado", "fecha_retiro", "usuario_retiro", "motivo_retiro"
            ])

        if codigo.simbologia == "ean13":
            Gtin.objects.get_or_create(
                valor=codigo.valor,
                defaults={
                    "estado": "asignado" if codigo.estado == "vigente" else "retirado",
                    "procedencia": "GS1",
                    "referencia": "Migrado desde el catálogo existente",
                    "usuario_id": codigo.usuario_id,
                    "codigo_asignado_id": codigo.pk,
                    "fecha_asignacion": codigo.fecha_creacion,
                },
            )


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0006_modeloingresocatalogo_operacion_inventario_and_more"),
        ("security", "0002_modelousuario_avatar_modelousuario_usa_2fa"),
    ]

    operations = [
        migrations.AddField(
            model_name="modelopresentacion",
            name="tipo",
            field=models.CharField(
                choices=[
                    ("base_comercial", "base_comercial"),
                    ("empaque_intermedio", "empaque_intermedio"),
                    ("caja_interna", "caja_interna"),
                ],
                default="empaque_intermedio",
                max_length=24,
            ),
        ),
        migrations.CreateModel(
            name="ModeloGtinAutorizado",
            fields=[
                ("id_gtin", models.AutoField(primary_key=True, serialize=False)),
                ("valor", models.CharField(max_length=13, unique=True)),
                ("estado", models.CharField(
                    choices=[
                        ("disponible", "disponible"),
                        ("asignado", "asignado"),
                        ("retirado", "retirado"),
                    ],
                    default="disponible",
                    max_length=12,
                )),
                ("procedencia", models.CharField(default="GS1", max_length=40)),
                ("referencia", models.CharField(blank=True, default="", max_length=200)),
                ("fecha_registro", models.DateTimeField(auto_now_add=True)),
                ("fecha_asignacion", models.DateTimeField(blank=True, null=True)),
                ("codigo_asignado", models.OneToOneField(
                    blank=True,
                    db_column="codigo_asignado_id",
                    null=True,
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="gtin_autorizado",
                    to="catalog.modelocodigopresentacion",
                )),
                ("usuario", models.ForeignKey(
                    db_column="usuario_id",
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="gtins_catalogo_registrados",
                    to="security.modelousuario",
                )),
            ],
            options={
                "db_table": "gtin_autorizado",
                "ordering": ["estado", "valor"],
            },
        ),
        migrations.RunPython(normalizar_catalogo, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="modelopresentacion",
            constraint=models.CheckConstraint(
                condition=(
                    Q(tipo="base_comercial", presentacion_contenida__isnull=True)
                    | Q(
                        tipo__in=["empaque_intermedio", "caja_interna"],
                        presentacion_contenida__isnull=False,
                    )
                ),
                name="ck_presentacion_tipo_contenido",
            ),
        ),
        migrations.AddConstraint(
            model_name="modelogtinautorizado",
            constraint=models.CheckConstraint(
                condition=(
                    Q(estado="disponible", codigo_asignado__isnull=True)
                    | Q(
                        estado__in=["asignado", "retirado"],
                        codigo_asignado__isnull=False,
                    )
                ),
                name="ck_gtin_estado_asignacion",
            ),
        ),
    ]
