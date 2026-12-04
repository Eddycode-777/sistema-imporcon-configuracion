from django.db import migrations, models


def migrar_estados_hacia_adelante(apps, schema_editor):
    LineaPedido = apps.get_model("supply", "ModeloLineaPedido")
    Staging = apps.get_model("supply", "ModeloImportacionExcelStaging")

    LineaPedido.objects.filter(
        es_detalle_excel=True,
        requiere_revision=False,
    ).update(estado_conciliacion="conciliada")
    LineaPedido.objects.filter(
        es_detalle_excel=True,
        requiere_revision=True,
    ).update(estado_conciliacion="no_conciliada")

    Staging.objects.filter(decision_conciliacion="vinculada").update(
        decision_conciliacion="conciliada"
    )
    Staging.objects.filter(decision_conciliacion="nueva_no_planificada").update(
        decision_conciliacion="no_conciliada"
    )


def migrar_estados_hacia_atras(apps, schema_editor):
    Staging = apps.get_model("supply", "ModeloImportacionExcelStaging")
    Staging.objects.filter(decision_conciliacion="conciliada").update(
        decision_conciliacion="vinculada"
    )
    Staging.objects.filter(decision_conciliacion="no_conciliada").update(
        decision_conciliacion="nueva_no_planificada"
    )


class Migration(migrations.Migration):

    dependencies = [
        ("supply", "0014_alter_modeloproveedor_codigo_tienda_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="modelolineapedido",
            name="estado_conciliacion",
            field=models.CharField(
                blank=True,
                choices=[
                    ("pendiente", "pendiente"),
                    ("conciliada", "conciliada"),
                    ("no_conciliada", "no_conciliada"),
                ],
                max_length=20,
                null=True,
            ),
        ),
        migrations.RunPython(
            migrar_estados_hacia_adelante,
            migrar_estados_hacia_atras,
        ),
        migrations.RemoveField(
            model_name="modelolineapedido",
            name="linea_solicitada",
        ),
        migrations.RemoveField(
            model_name="modelolineapedido",
            name="vinculo_manual",
        ),
        migrations.RemoveField(
            model_name="modeloimportacionexcelstaging",
            name="linea_pedido_match",
        ),
        migrations.RemoveField(
            model_name="modeloimportacionexcelstaging",
            name="linea_pedido_sugerida",
        ),
        migrations.RemoveField(
            model_name="modeloimportacionexcelstaging",
            name="vinculo_manual",
        ),
        migrations.RemoveField(
            model_name="modeloimportacionexcelstaging",
            name="accion_sugerida",
        ),
        migrations.AlterField(
            model_name="modeloimportacionexcelstaging",
            name="decision_conciliacion",
            field=models.CharField(
                choices=[
                    ("pendiente", "pendiente"),
                    ("conciliada", "conciliada"),
                    ("no_conciliada", "no_conciliada"),
                ],
                default="pendiente",
                max_length=25,
            ),
        ),
        migrations.AddConstraint(
            model_name="modelolineapedido",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(
                        es_detalle_excel=False,
                        estado_conciliacion__isnull=True,
                    )
                    | models.Q(
                        es_detalle_excel=True,
                        estado_conciliacion__in=["conciliada", "no_conciliada"],
                    )
                ),
                name="ck_linea_estado_conciliacion",
            ),
        ),
    ]
