from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):
    dependencies = [("catalog", "0002_p1_catalogo_completo")]

    operations = [
        migrations.AddConstraint(
            model_name="modelocategoria",
            constraint=models.UniqueConstraint(
                fields=("nombre",),
                condition=Q(categoria_padre__isnull=True),
                name="uq_categoria_principal_nombre",
            ),
        ),
    ]
