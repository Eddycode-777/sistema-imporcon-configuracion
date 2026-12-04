import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("forecasting", "0005_modeloejecucionpredictiva_and_more"),
    ]

    operations = [
        migrations.AlterField(
            model_name="modeloplanificacioncompra",
            name="ejecucion_predictiva",
            field=models.ForeignKey(
                db_column="ejecucion_predictiva_id",
                on_delete=django.db.models.deletion.PROTECT,
                related_name="planificaciones",
                to="forecasting.modeloejecucionpredictiva",
            ),
        ),
    ]
