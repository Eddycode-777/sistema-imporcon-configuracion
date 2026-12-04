import django.db.models.deletion
from django.db import migrations, models


def completar_nombres(apps, schema_editor):
    Clasificacion = apps.get_model("clients", "ModeloClasificacionCliente")
    nombres = {"nuevo": "Cliente nuevo", "fijo": "Cliente fijo"}
    for codigo, nombre in nombres.items():
        Clasificacion.objects.filter(pk=codigo).update(nombre=nombre, activo=True)


class Migration(migrations.Migration):
    dependencies = [
        ("clients", "0005_integridad_busqueda_clientes"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="modelocliente", name="ck_cliente_clasificacion",
        ),
        migrations.RemoveConstraint(
            model_name="modelodescuentoclasificacion", name="ck_descuento_cliente_rango",
        ),
        migrations.RemoveConstraint(
            model_name="modelodescuentoclasificacion", name="ck_descuento_cliente_clasificacion",
        ),
        migrations.RenameModel(
            old_name="ModeloDescuentoClasificacion",
            new_name="ModeloClasificacionCliente",
        ),
        migrations.AlterModelTable(
            name="modeloclasificacioncliente", table="clasificacion_cliente",
        ),
        migrations.RenameField(
            model_name="modeloclasificacioncliente",
            old_name="clasificacion", new_name="codigo",
        ),
        migrations.RenameField(
            model_name="modeloclasificacioncliente",
            old_name="porcentaje", new_name="porcentaje_descuento",
        ),
        migrations.AddField(
            model_name="modeloclasificacioncliente", name="nombre",
            field=models.CharField(default="", max_length=60),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="modeloclasificacioncliente", name="activo",
            field=models.BooleanField(default=True),
        ),
        migrations.RunPython(completar_nombres, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="modeloclasificacioncliente", name="actualizado_por",
            field=models.ForeignKey(
                blank=True, db_column="actualizado_por_id", null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="clasificaciones_clientes_actualizadas",
                to="security.modelousuario",
            ),
        ),
        migrations.AlterField(
            model_name="modelocliente", name="clasificacion",
            field=models.ForeignKey(
                db_column="clasificacion", default="nuevo",
                on_delete=django.db.models.deletion.PROTECT,
                related_name="clientes", to="clients.modeloclasificacioncliente",
            ),
        ),
        migrations.AddConstraint(
            model_name="modeloclasificacioncliente",
            constraint=models.CheckConstraint(
                condition=models.Q(("porcentaje_descuento__gte", 0), ("porcentaje_descuento__lte", 50)),
                name="ck_clasificacion_cliente_descuento",
            ),
        ),
        migrations.AddConstraint(
            model_name="modeloclasificacioncliente",
            constraint=models.CheckConstraint(
                condition=models.Q(("codigo__in", ["nuevo", "fijo"])),
                name="ck_clasificacion_cliente_codigo",
            ),
        ),
        migrations.AddConstraint(
            model_name="modeloclasificacioncliente",
            constraint=models.CheckConstraint(
                condition=~models.Q(("nombre", "")),
                name="ck_clasificacion_cliente_nombre",
            ),
        ),
    ]
