from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("supply", "0005_linea_indicaciones_compra")]

    operations = [
        migrations.AddField(
            model_name="modelolineapedido",
            name="foto_planificacion",
            field=models.ImageField(
                blank=True, null=True, upload_to="supply/lineas/"
            ),
        ),
    ]
