from decimal import Decimal

from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):
    dependencies = [("clients", "0002_descuentos_iniciales")]

    operations = [
        migrations.AddField(
            model_name="modelocliente",
            name="limite_creditos_activos",
            field=models.PositiveSmallIntegerField(default=2),
        ),
        migrations.AddField(
            model_name="modelocliente",
            name="limite_credito_bs",
            field=models.DecimalField(decimal_places=2, default=Decimal("5000.00"), max_digits=14),
        ),
        migrations.AddConstraint(
            model_name="modelocliente",
            constraint=models.CheckConstraint(
                condition=Q(limite_creditos_activos__gte=1),
                name="ck_cliente_limite_creditos_positivo",
            ),
        ),
        migrations.AddConstraint(
            model_name="modelocliente",
            constraint=models.CheckConstraint(
                condition=Q(limite_credito_bs__gt=0),
                name="ck_cliente_limite_monto_positivo",
            ),
        ),
    ]
