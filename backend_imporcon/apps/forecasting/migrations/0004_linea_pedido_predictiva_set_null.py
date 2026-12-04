import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("forecasting", "0003_modeloplanificacionfamilia_limite_inferior_cobertura_and_more"),
        ("supply", "0016_modelopedido_origen"),
    ]

    operations = [
        migrations.AlterField(
            model_name="modeloplanificacionproducto",
            name="linea_pedido",
            field=models.OneToOneField(
                blank=True,
                null=True,
                db_column="linea_pedido_id",
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="origen_planificacion_predictiva",
                to="supply.modelolineapedido",
            ),
        ),
    ]
