from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0007_tipos_presentacion_y_banco_gtin"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="modelopresentacion",
            name="ck_presentacion_tipo_contenido",
        ),
        migrations.RemoveField(
            model_name="modelopresentacion",
            name="tipo",
        ),
    ]
