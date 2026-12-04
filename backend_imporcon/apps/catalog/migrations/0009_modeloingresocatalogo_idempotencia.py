from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0008_simplificar_tipo_presentacion"),
    ]

    operations = [
        migrations.AddField(
            model_name="modeloingresocatalogo",
            name="clave_idempotencia",
            field=models.CharField(blank=True, max_length=100, null=True, unique=True),
        ),
        migrations.AddField(
            model_name="modeloingresocatalogo",
            name="huella_solicitud",
            field=models.CharField(blank=True, max_length=64, null=True),
        ),
    ]
