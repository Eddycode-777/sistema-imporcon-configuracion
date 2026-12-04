import django.db.models.deletion
from django.db import migrations, models


def validar_presentaciones(apps, schema_editor):
    DetalleVenta = apps.get_model("sales", "ModeloDetalleVenta")
    for detalle in DetalleVenta.objects.select_related("presentacion").iterator():
        if detalle.producto_id != detalle.presentacion.producto_id:
            raise RuntimeError(
                f"El detalle de venta #{detalle.pk} referencia un producto distinto "
                "al producto de su presentacion."
            )


def restaurar_producto(apps, schema_editor):
    DetalleVenta = apps.get_model("sales", "ModeloDetalleVenta")
    for detalle in DetalleVenta.objects.select_related("presentacion").iterator():
        detalle.producto_id = detalle.presentacion.producto_id
        detalle.save(update_fields=["producto"])


class Migration(migrations.Migration):
    dependencies = [
        ("sales", "0012_normalizar_producto_pedido_preparacion"),
    ]

    operations = [
        migrations.RunPython(validar_presentaciones, migrations.RunPython.noop),
        migrations.RemoveConstraint(
            model_name="modelodetalleventa",
            name="uq_detalle_venta_producto_presentacion",
        ),
        migrations.AlterField(
            model_name="modelodetalleventa",
            name="producto",
            field=models.ForeignKey(
                blank=True, null=True, db_column="producto_id",
                on_delete=django.db.models.deletion.PROTECT,
                related_name="detalles_venta", to="catalog.modeloproducto",
            ),
        ),
        migrations.RunPython(migrations.RunPython.noop, restaurar_producto),
        migrations.RemoveField(
            model_name="modelodetalleventa",
            name="producto",
        ),
        migrations.AddConstraint(
            model_name="modelodetalleventa",
            constraint=models.UniqueConstraint(
                fields=("venta", "presentacion"),
                name="uq_detalle_venta_presentacion",
            ),
        ),
    ]
