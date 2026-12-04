import django.db.models.deletion
from django.db import migrations, models
from django.db.models import F, Q


def completar_fechas_estado(apps, schema_editor):
    Notificacion = apps.get_model("notifications", "ModeloNotificacion")
    Notificacion.objects.filter(leida=True, fecha_leida__isnull=True).update(
        fecha_leida=F("fecha_actualizacion")
    )
    Notificacion.objects.filter(leida=False).exclude(fecha_leida__isnull=True).update(
        fecha_leida=None
    )
    Notificacion.objects.filter(vigente=False, fecha_resolucion__isnull=True).update(
        fecha_resolucion=F("fecha_actualizacion")
    )
    Notificacion.objects.filter(vigente=True).exclude(
        fecha_resolucion__isnull=True
    ).update(fecha_resolucion=None)


class Migration(migrations.Migration):
    dependencies = [
        ("notifications", "0002_modelonotificacion_idx_notif_usuario_tipo"),
    ]

    operations = [
        migrations.RunPython(completar_fechas_estado, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="modelonotificacion",
            name="destinatario",
            field=models.ForeignKey(
                db_column="destinatario_id",
                on_delete=django.db.models.deletion.PROTECT,
                related_name="notificaciones",
                to="security.modelousuario",
            ),
        ),
        migrations.AddConstraint(
            model_name="modelonotificacion",
            constraint=models.CheckConstraint(
                condition=(
                    Q(leida=False, fecha_leida__isnull=True)
                    | Q(leida=True, fecha_leida__isnull=False)
                ),
                name="ck_notif_lectura_fecha",
            ),
        ),
        migrations.AddConstraint(
            model_name="modelonotificacion",
            constraint=models.CheckConstraint(
                condition=(
                    Q(vigente=True, fecha_resolucion__isnull=True)
                    | Q(vigente=False, fecha_resolucion__isnull=False)
                ),
                name="ck_notif_vigencia_fecha",
            ),
        ),
        migrations.AddConstraint(
            model_name="modelonotificacion",
            constraint=models.CheckConstraint(
                condition=Q(
                    tipo__in=[
                        "stock_bajo",
                        "producto_agotado",
                        "pedido_preparado",
                        "cuota_vencida",
                        "llegada_proxima",
                    ]
                ),
                name="ck_notif_tipo_valido",
            ),
        ),
        migrations.AddConstraint(
            model_name="modelonotificacion",
            constraint=models.CheckConstraint(
                condition=Q(nivel__in=["info", "advertencia", "critica"]),
                name="ck_notif_nivel_valido",
            ),
        ),
        migrations.AddConstraint(
            model_name="modelonotificacion",
            constraint=models.CheckConstraint(
                condition=~Q(clave_evento="") & ~Q(titulo="") & ~Q(mensaje=""),
                name="ck_notif_textos_requeridos",
            ),
        ),
    ]
