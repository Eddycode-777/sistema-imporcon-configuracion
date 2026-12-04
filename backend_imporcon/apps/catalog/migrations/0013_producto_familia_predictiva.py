from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("forecasting", "0001_familia_predictiva"),
        ("catalog", "0012_renombrar_code128_empaque"),
    ]

    operations = [
        migrations.AddField(
            model_name="modeloproducto",
            name="familia_predictiva",
            field=models.ForeignKey(
                blank=True,
                null=True,
                db_column="familia_predictiva_id",
                on_delete=django.db.models.deletion.PROTECT,
                related_name="productos",
                to="forecasting.modelofamiliapredictiva",
            ),
        ),
        migrations.AddIndex(
            model_name="modeloproducto",
            index=models.Index(fields=["familia_predictiva", "activo"], name="idx_producto_familia_activo"),
        ),
    ]
