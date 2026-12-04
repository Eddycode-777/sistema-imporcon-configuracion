import django.db.models.deletion
from django.db import migrations, models


def vincular_aplicaciones_venta(apps, schema_editor):
    AplicacionCuota = apps.get_model("sales", "ModeloAplicacionCuota")
    PagoAplicacion = apps.get_model("sales", "ModeloPagoAplicacion")

    for aplicacion_cuota in AplicacionCuota.objects.select_related("cuota__plan").iterator():
        aplicacion_venta = PagoAplicacion.objects.filter(
            pago_id=aplicacion_cuota.pago_id,
            venta_id=aplicacion_cuota.cuota.plan.venta_id,
        ).first()
        if aplicacion_venta is None:
            raise RuntimeError(
                "No se puede migrar la aplicacion de cuota "
                f"{aplicacion_cuota.pk}: el pago no esta aplicado a la venta del plan."
            )
        aplicacion_cuota.aplicacion_id = aplicacion_venta.pk
        aplicacion_cuota.save(update_fields=["aplicacion"])


def restaurar_pago_directo(apps, schema_editor):
    AplicacionCuota = apps.get_model("sales", "ModeloAplicacionCuota")
    for aplicacion_cuota in AplicacionCuota.objects.select_related("aplicacion").iterator():
        aplicacion_cuota.pago_id = aplicacion_cuota.aplicacion.pago_id
        aplicacion_cuota.save(update_fields=["pago"])


class Migration(migrations.Migration):
    dependencies = [
        ("sales", "0010_completar_idempotencia_pedidos"),
    ]

    operations = [
        migrations.AddField(
            model_name="modeloaplicacioncuota",
            name="aplicacion",
            field=models.ForeignKey(
                blank=True,
                db_column="aplicacion_id",
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="aplicaciones_cuotas",
                to="sales.modelopagoaplicacion",
            ),
        ),
        migrations.RunPython(vincular_aplicaciones_venta, migrations.RunPython.noop),
        migrations.RemoveConstraint(
            model_name="modeloaplicacioncuota",
            name="uq_pago_aplicacion_cuota",
        ),
        migrations.AlterField(
            model_name="modeloaplicacioncuota",
            name="pago",
            field=models.ForeignKey(
                blank=True,
                db_column="pago_id",
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="aplicaciones_cuotas",
                to="sales.modelopago",
            ),
        ),
        # Al revertir, se ejecuta despues de recrear pago_id y antes de hacerlo
        # obligatorio nuevamente.
        migrations.RunPython(migrations.RunPython.noop, restaurar_pago_directo),
        migrations.RemoveField(
            model_name="modeloaplicacioncuota",
            name="pago",
        ),
        migrations.AlterField(
            model_name="modeloaplicacioncuota",
            name="aplicacion",
            field=models.ForeignKey(
                db_column="aplicacion_id",
                on_delete=django.db.models.deletion.PROTECT,
                related_name="aplicaciones_cuotas",
                to="sales.modelopagoaplicacion",
            ),
        ),
        migrations.AddConstraint(
            model_name="modeloaplicacioncuota",
            constraint=models.UniqueConstraint(
                fields=("aplicacion", "cuota"),
                name="uq_aplicacion_venta_cuota",
            ),
        ),
    ]
