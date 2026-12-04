from django.db import migrations, models


def completar_claves_anteriores(apps, schema_editor):
    Caso = apps.get_model("inventory", "ModeloCasoInventario")
    for caso in Caso.objects.filter(clave_idempotencia__isnull=True).iterator():
        caso.clave_idempotencia = f"legacy-caso-{caso.pk}"
        caso.huella_solicitud = caso.huella_solicitud or "legacy"
        caso.save(update_fields=["clave_idempotencia", "huella_solicitud"])


class Migration(migrations.Migration):
    dependencies = [("inventory", "0009_modelocasoinventario_clave_idempotencia_and_more")]

    operations = [
        migrations.RunPython(completar_claves_anteriores, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="modelocasoinventario",
            name="clave_idempotencia",
            field=models.CharField(max_length=100, unique=True),
        ),
    ]
