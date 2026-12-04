from django.db import migrations, models


CLIENTES_DEMOSTRATIVOS = {
    "Distribuidora El Oriente": "Luis Mendoza",
    "Comercial San Martín": "Carlos Salvatierra",
    "Eventos Primavera": "Paola Rojas",
    "Importadora La Feria": "Mario Fernández",
    "Cotillón Santa Cruz": "Carmen Suárez",
    "Novedades Central": "Jorge Vargas",
    "Decoraciones Andrea": "Andrea Flores",
    "Comercializadora Norte": "Natalia Rojas",
    "Eventos La Estrella": "Lucía Gutiérrez",
    "Distribuciones Cordillera": "Daniela Chávez",
}


def separar_clientes_demostrativos(apps, schema_editor):
    Cliente = apps.get_model("clients", "ModeloCliente")
    for negocio, responsable in CLIENTES_DEMOSTRATIVOS.items():
        Cliente.objects.filter(
            nombre_completo=negocio,
            nombre_negocio="",
        ).update(
            nombre_completo=responsable,
            nombre_negocio=negocio,
        )


def restaurar_clientes_demostrativos(apps, schema_editor):
    Cliente = apps.get_model("clients", "ModeloCliente")
    for negocio, responsable in CLIENTES_DEMOSTRATIVOS.items():
        Cliente.objects.filter(
            nombre_completo=responsable,
            nombre_negocio=negocio,
        ).update(nombre_completo=negocio, nombre_negocio="")


class Migration(migrations.Migration):
    dependencies = [
        ("clients", "0006_normalizar_clasificacion_cliente"),
    ]

    operations = [
        migrations.AddField(
            model_name="modelocliente",
            name="nombre_negocio",
            field=models.CharField(blank=True, default="", max_length=180),
        ),
        migrations.RunPython(
            separar_clientes_demostrativos,
            restaurar_clientes_demostrativos,
        ),
    ]
