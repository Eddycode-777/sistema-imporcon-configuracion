from django.db import migrations, models


def convertir_pendientes(apps, schema_editor):
    LineaPedido = apps.get_model("supply", "ModeloLineaPedido")
    LineaPedido.objects.filter(estado_planificacion="pendiente").update(
        estado_planificacion="por_revisar"
    )


class Migration(migrations.Migration):
    dependencies = [("supply", "0006_linea_foto_planificacion")]

    operations = [
        migrations.RunPython(convertir_pendientes, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="modelolineapedido",
            name="estado_planificacion",
            field=models.CharField(
                choices=[("por_revisar", "por_revisar"), ("listo", "listo")],
                default="por_revisar",
                max_length=15,
            ),
        ),
    ]
