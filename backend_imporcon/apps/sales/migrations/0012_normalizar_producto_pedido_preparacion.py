import django.db.models.deletion
from django.db import migrations, models


def crear_agrupaciones(apps, schema_editor):
    ProductoPedido = apps.get_model("sales", "ModeloProductoPedidoVenta")
    Detalle = apps.get_model("sales", "ModeloDetallePedidoVenta")
    modelos = [
        apps.get_model("sales", "ModeloAsignacionProductoPreparacion"),
        apps.get_model("sales", "ModeloEventoPreparacion"),
        apps.get_model("sales", "ModeloIncidenciaPreparacion"),
    ]

    for detalle in Detalle.objects.iterator():
        agrupacion, _ = ProductoPedido.objects.get_or_create(
            pedido_id=detalle.pedido_id,
            producto_id=detalle.producto_id,
        )
        detalle.producto_pedido_id = agrupacion.pk
        detalle.save(update_fields=["producto_pedido"])

    for Modelo in modelos:
        for registro in Modelo.objects.iterator():
            agrupacion = ProductoPedido.objects.filter(
                pedido_id=registro.pedido_id,
                producto_id=registro.producto_id,
            ).first()
            if agrupacion is None:
                raise RuntimeError(
                    f"{Modelo.__name__} #{registro.pk} no corresponde a un producto del pedido."
                )
            registro.producto_pedido_id = agrupacion.pk
            registro.save(update_fields=["producto_pedido"])


def restaurar_pedido_producto(apps, schema_editor):
    nombres = [
        "ModeloDetallePedidoVenta",
        "ModeloAsignacionProductoPreparacion",
        "ModeloEventoPreparacion",
        "ModeloIncidenciaPreparacion",
    ]
    for nombre in nombres:
        Modelo = apps.get_model("sales", nombre)
        for registro in Modelo.objects.select_related("producto_pedido").iterator():
            registro.pedido_id = registro.producto_pedido.pedido_id
            registro.producto_id = registro.producto_pedido.producto_id
            registro.save(update_fields=["pedido", "producto"])


def fk_nullable(to, column, related_name):
    return models.ForeignKey(
        blank=True, null=True, db_column=column,
        on_delete=django.db.models.deletion.PROTECT,
        related_name=related_name, to=to,
    )


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0012_renombrar_code128_empaque"),
        ("sales", "0011_relacionar_cuota_con_aplicacion_venta"),
    ]

    operations = [
        migrations.CreateModel(
            name="ModeloProductoPedidoVenta",
            fields=[
                ("id_producto_pedido", models.AutoField(primary_key=True, serialize=False)),
                ("pedido", models.ForeignKey(db_column="pedido_id", on_delete=django.db.models.deletion.PROTECT, related_name="productos_pedido", to="sales.modelopedidoventa")),
                ("producto", models.ForeignKey(db_column="producto_id", on_delete=django.db.models.deletion.PROTECT, related_name="productos_pedido_venta", to="catalog.modeloproducto")),
            ],
            options={
                "db_table": "producto_pedido_venta",
                "constraints": [models.UniqueConstraint(fields=("pedido", "producto"), name="uq_producto_por_pedido_venta")],
            },
        ),
        migrations.AddField(
            model_name="modelodetallepedidoventa", name="producto_pedido",
            field=fk_nullable("sales.modeloproductopedidoventa", "producto_pedido_id", "detalles"),
        ),
        migrations.AddField(
            model_name="modeloasignacionproductopreparacion", name="producto_pedido",
            field=fk_nullable("sales.modeloproductopedidoventa", "producto_pedido_id", "asignaciones_preparacion"),
        ),
        migrations.AddField(
            model_name="modeloeventopreparacion", name="producto_pedido",
            field=fk_nullable("sales.modeloproductopedidoventa", "producto_pedido_id", "eventos_preparacion"),
        ),
        migrations.AddField(
            model_name="modeloincidenciapreparacion", name="producto_pedido",
            field=fk_nullable("sales.modeloproductopedidoventa", "producto_pedido_id", "incidencias_preparacion"),
        ),
        migrations.RunPython(crear_agrupaciones, migrations.RunPython.noop),
        migrations.RemoveConstraint(model_name="modelodetallepedidoventa", name="uq_pedido_venta_producto_presentacion"),
        migrations.RemoveConstraint(model_name="modeloasignacionproductopreparacion", name="uq_producto_preparacion_activo"),
        migrations.RemoveConstraint(model_name="modeloincidenciapreparacion", name="uq_incidencia_abierta_pedido_producto"),
        migrations.AlterField(model_name="modelodetallepedidoventa", name="pedido", field=fk_nullable("sales.modelopedidoventa", "pedido_id", "detalles")),
        migrations.AlterField(model_name="modelodetallepedidoventa", name="producto", field=fk_nullable("catalog.modeloproducto", "producto_id", "detalles_pedido_venta")),
        migrations.AlterField(model_name="modeloasignacionproductopreparacion", name="pedido", field=fk_nullable("sales.modelopedidoventa", "pedido_id", "asignaciones_producto")),
        migrations.AlterField(model_name="modeloasignacionproductopreparacion", name="producto", field=fk_nullable("catalog.modeloproducto", "producto_id", "asignaciones_preparacion")),
        migrations.AlterField(model_name="modeloeventopreparacion", name="pedido", field=fk_nullable("sales.modelopedidoventa", "pedido_id", "eventos_preparacion")),
        migrations.AlterField(model_name="modeloeventopreparacion", name="producto", field=fk_nullable("catalog.modeloproducto", "producto_id", "eventos_preparacion")),
        migrations.AlterField(model_name="modeloincidenciapreparacion", name="pedido", field=fk_nullable("sales.modelopedidoventa", "pedido_id", "incidencias_preparacion")),
        migrations.AlterField(model_name="modeloincidenciapreparacion", name="producto", field=fk_nullable("catalog.modeloproducto", "producto_id", "incidencias_preparacion")),
        migrations.RunPython(migrations.RunPython.noop, restaurar_pedido_producto),
        migrations.RemoveField(model_name="modelodetallepedidoventa", name="pedido"),
        migrations.RemoveField(model_name="modelodetallepedidoventa", name="producto"),
        migrations.RemoveField(model_name="modeloasignacionproductopreparacion", name="pedido"),
        migrations.RemoveField(model_name="modeloasignacionproductopreparacion", name="producto"),
        migrations.RemoveField(model_name="modeloeventopreparacion", name="pedido"),
        migrations.RemoveField(model_name="modeloeventopreparacion", name="producto"),
        migrations.RemoveField(model_name="modeloincidenciapreparacion", name="pedido"),
        migrations.RemoveField(model_name="modeloincidenciapreparacion", name="producto"),
        migrations.AlterField(
            model_name="modelodetallepedidoventa", name="producto_pedido",
            field=models.ForeignKey(db_column="producto_pedido_id", on_delete=django.db.models.deletion.PROTECT, related_name="detalles", to="sales.modeloproductopedidoventa"),
        ),
        migrations.AlterField(
            model_name="modeloasignacionproductopreparacion", name="producto_pedido",
            field=models.ForeignKey(db_column="producto_pedido_id", on_delete=django.db.models.deletion.PROTECT, related_name="asignaciones_preparacion", to="sales.modeloproductopedidoventa"),
        ),
        migrations.AlterField(
            model_name="modeloeventopreparacion", name="producto_pedido",
            field=models.ForeignKey(db_column="producto_pedido_id", on_delete=django.db.models.deletion.PROTECT, related_name="eventos_preparacion", to="sales.modeloproductopedidoventa"),
        ),
        migrations.AlterField(
            model_name="modeloincidenciapreparacion", name="producto_pedido",
            field=models.ForeignKey(db_column="producto_pedido_id", on_delete=django.db.models.deletion.PROTECT, related_name="incidencias_preparacion", to="sales.modeloproductopedidoventa"),
        ),
        migrations.AddConstraint(
            model_name="modelodetallepedidoventa",
            constraint=models.UniqueConstraint(fields=("producto_pedido", "presentacion_solicitada"), name="uq_producto_pedido_presentacion"),
        ),
        migrations.AddConstraint(
            model_name="modeloasignacionproductopreparacion",
            constraint=models.UniqueConstraint(condition=models.Q(("activo", True)), fields=("producto_pedido",), name="uq_producto_preparacion_activo"),
        ),
        migrations.AddConstraint(
            model_name="modeloincidenciapreparacion",
            constraint=models.UniqueConstraint(condition=models.Q(("estado", "abierta")), fields=("producto_pedido",), name="uq_incidencia_abierta_producto_pedido"),
        ),
    ]
