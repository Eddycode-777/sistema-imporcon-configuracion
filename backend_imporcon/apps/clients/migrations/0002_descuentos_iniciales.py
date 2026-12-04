from decimal import Decimal

from django.db import migrations


def crear_descuentos(apps, schema_editor):
    Descuento = apps.get_model("clients", "ModeloDescuentoClasificacion")
    Descuento.objects.get_or_create(
        clasificacion="nuevo", defaults={"porcentaje": Decimal("10.00")}
    )
    Descuento.objects.get_or_create(
        clasificacion="fijo", defaults={"porcentaje": Decimal("20.00")}
    )


def eliminar_descuentos(apps, schema_editor):
    Descuento = apps.get_model("clients", "ModeloDescuentoClasificacion")
    Descuento.objects.filter(clasificacion__in=["nuevo", "fijo"]).delete()


class Migration(migrations.Migration):
    dependencies = [("clients", "0001_initial")]
    operations = [migrations.RunPython(crear_descuentos, eliminar_descuentos)]
