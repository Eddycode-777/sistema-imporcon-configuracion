from django.db import migrations, models
from django.db.models import Q
from django.utils import timezone


def preparar_datos_p1(apps, schema_editor):
    Producto = apps.get_model("catalog", "ModeloProducto")
    Presentacion = apps.get_model("catalog", "ModeloPresentacion")
    Foto = apps.get_model("catalog", "ModeloProductoFoto")

    Presentacion.objects.filter(cantidad_contenida__isnull=True).update(
        cantidad_contenida=1
    )
    for producto in Producto.objects.exclude(foto_principal_url=""):
        if not Foto.objects.filter(producto_id=producto.pk).exists():
            Foto.objects.create(
                producto_id=producto.pk,
                archivo_url=producto.foto_principal_url,
                es_principal=True,
                orden=0,
            )


class Migration(migrations.Migration):
    dependencies = [("catalog", "0001_initial")]

    operations = [
        migrations.AddField(
            model_name="modelocategoria",
            name="fecha_creacion",
            field=models.DateTimeField(auto_now_add=True, default=timezone.now),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="modelopresentacion",
            name="fecha_creacion",
            field=models.DateTimeField(auto_now_add=True, default=timezone.now),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="modelopresentacion",
            name="fecha_actualizacion",
            field=models.DateTimeField(auto_now=True, default=timezone.now),
            preserve_default=False,
        ),
        migrations.RunPython(preparar_datos_p1, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="modelopresentacion",
            name="cantidad_contenida",
            field=models.PositiveIntegerField(default=1),
        ),
        migrations.RemoveField(
            model_name="modeloproducto",
            name="foto_principal_url",
        ),
        migrations.AddConstraint(
            model_name="modelopresentacion",
            constraint=models.CheckConstraint(
                condition=Q(cantidad_contenida__gt=0),
                name="ck_presentacion_cantidad_positiva",
            ),
        ),
        migrations.AddConstraint(
            model_name="modeloproductofoto",
            constraint=models.UniqueConstraint(
                fields=("producto",),
                condition=Q(es_principal=True),
                name="uq_foto_principal_producto",
            ),
        ),
    ]
