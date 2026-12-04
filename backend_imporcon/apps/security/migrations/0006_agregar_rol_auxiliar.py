from django.db import migrations, models


def crear_rol_auxiliar(apps, schema_editor):
    ModeloRol = apps.get_model("security", "ModeloRol")
    ModeloRol.objects.get_or_create(
        nombre_rol="AUXILIAR",
        defaults={
            "descripcion": "Apoyo en pedidos, inventario y tareas operativas.",
        },
    )


def eliminar_rol_auxiliar(apps, schema_editor):
    ModeloRol = apps.get_model("security", "ModeloRol")
    ModeloRol.objects.filter(nombre_rol="AUXILIAR", usuarios__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("security", "0005_vincular_otp_cambio_email"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="modelorol",
            name="ck_rol_nombre_valido",
        ),
        migrations.AlterField(
            model_name="modelorol",
            name="nombre_rol",
            field=models.CharField(
                choices=[
                    ("ADMINISTRADOR", "ADMINISTRADOR"),
                    ("ENCARGADO", "ENCARGADO"),
                    ("AUXILIAR", "AUXILIAR"),
                ],
                max_length=20,
                unique=True,
            ),
        ),
        migrations.AddConstraint(
            model_name="modelorol",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    nombre_rol__in=["ADMINISTRADOR", "ENCARGADO", "AUXILIAR"]
                ),
                name="ck_rol_nombre_valido",
            ),
        ),
        migrations.RunPython(crear_rol_auxiliar, eliminar_rol_auxiliar),
    ]
