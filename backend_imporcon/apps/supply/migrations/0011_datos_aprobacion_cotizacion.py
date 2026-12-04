from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("supply", "0010_modelorondacotizacion_comentario_agente_and_more")]

    operations = [
        migrations.AddField(
            model_name="modeloitemcotizacion",
            name="unidad_aprobada",
            field=models.CharField(blank=True, max_length=50, null=True),
        ),
        migrations.AddField(
            model_name="modeloitemcotizacion",
            name="proveedor_aprobado_texto",
            field=models.CharField(blank=True, max_length=200, null=True),
        ),
        migrations.AddField(
            model_name="modeloitemcotizacion",
            name="observacion_aprobacion",
            field=models.TextField(blank=True, null=True),
        ),
    ]
