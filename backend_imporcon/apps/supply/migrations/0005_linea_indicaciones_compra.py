from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("supply", "0004_estado_planificacion_linea")]

    operations = [
        migrations.AddField(
            model_name="modelolineapedido",
            name="indicaciones_compra",
            field=models.TextField(blank=True, null=True),
        ),
    ]
