from django.db import migrations


def renombrar_codigos_de_empaque(apps, schema_editor):
    Codigo = apps.get_model("catalog", "ModeloCodigoPresentacion")
    codigos = Codigo.objects.filter(
        simbologia="code128",
        origen="interno_generado",
        valor__startswith="IMP-C",
    ).order_by("pk")
    for codigo in codigos.iterator():
        codigo.valor = f"IMP-E{codigo.pk:06d}"
        codigo.save(update_fields=["valor"])


def restaurar_prefijo_anterior(apps, schema_editor):
    Codigo = apps.get_model("catalog", "ModeloCodigoPresentacion")
    codigos = Codigo.objects.filter(
        simbologia="code128",
        origen="interno_generado",
        valor__startswith="IMP-E",
    ).order_by("pk")
    for codigo in codigos.iterator():
        codigo.valor = f"IMP-C{codigo.pk:06d}"
        codigo.save(update_fields=["valor"])


class Migration(migrations.Migration):
    dependencies = [("catalog", "0011_codigo_interno_producto")]

    operations = [
        migrations.RunPython(renombrar_codigos_de_empaque, restaurar_prefijo_anterior),
    ]
