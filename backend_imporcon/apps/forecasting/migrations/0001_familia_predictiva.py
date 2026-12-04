from django.db import migrations, models
import django.db.models.functions.text


FAMILIAS = (
    ("GLOBOS_LATEX", "Globos de latex", "Globos de latex de uso general."),
    ("GLOBOS_METALIZADOS", "Globos metalizados", "Figuras, numeros, letras y corazones."),
    ("BANDERINES_DECORACION", "Banderines y decoracion", "Banderines, guirnaldas, letreros y cortinas."),
    ("MESA_DESECHABLE", "Mesa desechable", "Vasos, platos, servilletas y manteles."),
    ("VELAS_Y_TORTAS", "Velas y tortas", "Velas, toppers y accesorios para torta."),
    ("EMPAQUE_REGALO", "Empaque y regalo", "Bolsas, cajas, papel, cintas y lazos."),
    ("FLORES_Y_ARREGLOS", "Flores y arreglos", "Flores artificiales, ramos y accesorios para arreglos."),
    ("COTILLON_ACCESORIOS", "Cotillon y accesorios", "Vinchas, coronas, antifaces, pitos y accesorios."),
    ("DISFRACES_CARACTERIZACION", "Disfraces y caracterizacion", "Mascaras, pelucas, sombreros y maquillaje."),
    ("JUEGOS_AGUA", "Juegos de agua", "Chisquetes, pistolas y globos de agua."),
    ("ILUMINACION_EFECTOS", "Iluminacion y efectos", "Luces LED, bengalas y accesorios luminosos."),
    ("HALLOWEEN_EXCLUSIVO", "Halloween exclusivo", "Productos que solo se comercializan para Halloween."),
    ("NAVIDAD_ANIO_NUEVO", "Navidad y Ano Nuevo", "Productos exclusivos de Navidad y Ano Nuevo."),
)


def cargar_familias(apps, schema_editor):
    Familia = apps.get_model("forecasting", "ModeloFamiliaPredictiva")
    Familia.objects.bulk_create(
        [Familia(codigo=codigo, nombre=nombre, descripcion=descripcion) for codigo, nombre, descripcion in FAMILIAS],
        ignore_conflicts=True,
    )


class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [
        migrations.CreateModel(
            name="ModeloFamiliaPredictiva",
            fields=[
                ("id_familia_predictiva", models.AutoField(primary_key=True, serialize=False)),
                ("codigo", models.CharField(max_length=80, unique=True)),
                ("nombre", models.CharField(max_length=120)),
                ("descripcion", models.CharField(blank=True, default="", max_length=300)),
                ("activa", models.BooleanField(default=True)),
                ("creada_en", models.DateTimeField(auto_now_add=True)),
                ("actualizada_en", models.DateTimeField(auto_now=True)),
            ],
            options={"db_table": "familia_predictiva", "ordering": ["nombre"]},
        ),
        migrations.AddConstraint(
            model_name="modelofamiliapredictiva",
            constraint=models.UniqueConstraint(
                django.db.models.functions.text.Lower("nombre"),
                name="uq_familia_predictiva_nombre_ci",
            ),
        ),
        migrations.AddConstraint(
            model_name="modelofamiliapredictiva",
            constraint=models.CheckConstraint(condition=~models.Q(codigo=""), name="ck_familia_predictiva_codigo_no_vacio"),
        ),
        migrations.AddConstraint(
            model_name="modelofamiliapredictiva",
            constraint=models.CheckConstraint(condition=~models.Q(nombre=""), name="ck_familia_predictiva_nombre_no_vacio"),
        ),
        migrations.RunPython(cargar_familias, migrations.RunPython.noop),
    ]
