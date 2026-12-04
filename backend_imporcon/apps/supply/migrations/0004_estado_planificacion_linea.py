from django.db import migrations, models


def migrar_revisiones_existentes(apps, schema_editor):
    LineaPedido = apps.get_model("supply", "ModeloLineaPedido")
    LineaPedido.objects.filter(requiere_revision=True).update(
        estado_planificacion="por_revisar"
    )


class Migration(migrations.Migration):
    dependencies = [("supply", "0003_recepcion_incidencias")]

    operations = [
        migrations.AddField(
            model_name="modelolineapedido",
            name="estado_planificacion",
            field=models.CharField(
                choices=[
                    ("pendiente", "pendiente"),
                    ("por_revisar", "por_revisar"),
                    ("listo", "listo"),
                ],
                default="pendiente",
                max_length=15,
            ),
        ),
        migrations.RunPython(
            migrar_revisiones_existentes, migrations.RunPython.noop
        ),
    ]
