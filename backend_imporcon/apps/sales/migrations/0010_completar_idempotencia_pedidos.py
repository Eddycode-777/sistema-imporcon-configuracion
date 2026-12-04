import hashlib

from django.db import migrations, models


def completar_idempotencia(apps, schema_editor):
    Pedido = apps.get_model("sales", "ModeloPedidoVenta")
    for pedido in Pedido.objects.filter(clave_idempotencia__isnull=True).iterator():
        legado = f"pedido-legado-{pedido.pk}"
        pedido.clave_idempotencia = legado
        pedido.huella_solicitud = hashlib.sha256(legado.encode("utf-8")).hexdigest()
        pedido.save(update_fields=["clave_idempotencia", "huella_solicitud"])


class Migration(migrations.Migration):
    dependencies = [
        ("sales", "0009_integridad_ventas_idempotencia_pedidos"),
    ]

    operations = [
        migrations.RunPython(completar_idempotencia, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="modelopedidoventa",
            name="clave_idempotencia",
            field=models.CharField(max_length=100, unique=True),
        ),
        migrations.AlterField(
            model_name="modelopedidoventa",
            name="huella_solicitud",
            field=models.CharField(max_length=64),
        ),
    ]
