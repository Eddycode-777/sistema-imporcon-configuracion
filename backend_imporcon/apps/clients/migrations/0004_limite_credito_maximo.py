from decimal import Decimal

from django.db import migrations, models
from django.db.models import Q


def ajustar_limites_existentes(apps, schema_editor):
    Cliente = apps.get_model("clients", "ModeloCliente")
    Cliente.objects.filter(limite_credito_bs__gt=Decimal("10000.00")).update(
        limite_credito_bs=Decimal("10000.00")
    )


class Migration(migrations.Migration):
    dependencies = [("clients", "0003_limites_credito_cliente")]

    operations = [
        migrations.RunPython(ajustar_limites_existentes, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="modelocliente",
            constraint=models.CheckConstraint(
                condition=Q(limite_credito_bs__lte=Decimal("10000.00")),
                name="ck_cliente_limite_monto_maximo",
            ),
        ),
    ]
