from django.db import migrations, models


def completar_codigos_internos(apps, schema_editor):
    Producto = apps.get_model("catalog", "ModeloProducto")
    for producto in Producto.objects.order_by("pk").iterator():
        producto.codigo_interno = f"IMP-P{producto.pk:06d}"
        producto.save(update_fields=["codigo_interno"])


class Migration(migrations.Migration):
    dependencies = [("catalog", "0010_remove_modelocategoria_uq_categoria_nombre_padre_and_more")]

    operations = [
        migrations.AddField(
            model_name="modeloproducto",
            name="codigo_interno",
            field=models.CharField(blank=True, max_length=20, null=True),
        ),
        migrations.RunPython(completar_codigos_internos, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="modeloproducto",
            name="codigo_interno",
            field=models.CharField(editable=False, max_length=20, unique=True),
        ),
    ]
