# Generated manually for the Catalog P1 baseline.

from django.db import migrations, models
import django.db.models.deletion
from django.db.models import Q


class Migration(migrations.Migration):
    initial = True
    dependencies = []

    operations = [
        migrations.CreateModel(
            name="ModeloCategoria",
            fields=[
                ("id_categoria", models.AutoField(primary_key=True, serialize=False)),
                ("nombre", models.CharField(max_length=120)),
                ("activa", models.BooleanField(default=True)),
                (
                    "categoria_padre",
                    models.ForeignKey(blank=True, db_column="categoria_padre_id", null=True, on_delete=django.db.models.deletion.PROTECT, related_name="subcategorias", to="catalog.modelocategoria"),
                ),
            ],
            options={"db_table": "categoria", "ordering": ["categoria_padre_id", "nombre"]},
        ),
        migrations.CreateModel(
            name="ModeloEtiqueta",
            fields=[
                ("id_etiqueta", models.AutoField(primary_key=True, serialize=False)),
                ("nombre", models.CharField(max_length=80, unique=True)),
                ("activa", models.BooleanField(default=True)),
            ],
            options={"db_table": "etiqueta", "ordering": ["nombre"]},
        ),
        migrations.CreateModel(
            name="ModeloProducto",
            fields=[
                ("id_producto", models.AutoField(primary_key=True, serialize=False)),
                ("nombre", models.CharField(max_length=200)),
                ("descripcion", models.TextField(blank=True, default="")),
                ("foto_principal_url", models.CharField(blank=True, default="", max_length=500)),
                ("activo", models.BooleanField(default=True)),
                ("creado_en", models.DateTimeField(auto_now_add=True)),
                ("actualizado_en", models.DateTimeField(auto_now=True)),
                ("categoria", models.ForeignKey(db_column="categoria_id", on_delete=django.db.models.deletion.PROTECT, related_name="productos", to="catalog.modelocategoria")),
            ],
            options={"db_table": "producto", "ordering": ["nombre"]},
        ),
        migrations.CreateModel(
            name="ModeloPresentacion",
            fields=[
                ("id_presentacion", models.AutoField(primary_key=True, serialize=False)),
                ("nombre", models.CharField(max_length=120)),
                ("cantidad_contenida", models.PositiveIntegerField(blank=True, null=True)),
                ("precio_lista_bs", models.DecimalField(blank=True, decimal_places=2, max_digits=12, null=True)),
                ("activa", models.BooleanField(default=True)),
                ("presentacion_contenida", models.ForeignKey(blank=True, db_column="presentacion_contenida_id", null=True, on_delete=django.db.models.deletion.PROTECT, related_name="presentaciones_superiores", to="catalog.modelopresentacion")),
                ("producto", models.ForeignKey(db_column="producto_id", on_delete=django.db.models.deletion.PROTECT, related_name="presentaciones", to="catalog.modeloproducto")),
            ],
            options={"db_table": "presentacion_producto", "ordering": ["producto_id", "id_presentacion"]},
        ),
        migrations.CreateModel(
            name="ModeloProductoEtiqueta",
            fields=[
                ("id_producto_etiqueta", models.AutoField(primary_key=True, serialize=False)),
                ("etiqueta", models.ForeignKey(db_column="etiqueta_id", on_delete=django.db.models.deletion.PROTECT, related_name="productos_etiquetados", to="catalog.modeloetiqueta")),
                ("producto", models.ForeignKey(db_column="producto_id", on_delete=django.db.models.deletion.CASCADE, related_name="etiquetas_producto", to="catalog.modeloproducto")),
            ],
            options={"db_table": "producto_etiqueta"},
        ),
        migrations.CreateModel(
            name="ModeloProductoFoto",
            fields=[
                ("id_foto", models.AutoField(primary_key=True, serialize=False)),
                ("archivo_url", models.CharField(max_length=500)),
                ("es_principal", models.BooleanField(default=False)),
                ("orden", models.PositiveIntegerField(default=0)),
                ("producto", models.ForeignKey(db_column="producto_id", on_delete=django.db.models.deletion.CASCADE, related_name="fotos", to="catalog.modeloproducto")),
            ],
            options={"db_table": "producto_foto", "ordering": ["orden", "id_foto"]},
        ),
        migrations.AddConstraint(model_name="modelocategoria", constraint=models.UniqueConstraint(fields=("nombre", "categoria_padre"), name="uq_categoria_nombre_padre")),
        migrations.AddConstraint(model_name="modelopresentacion", constraint=models.UniqueConstraint(fields=("producto", "nombre"), name="uq_presentacion_producto_nombre")),
        migrations.AddConstraint(model_name="modelopresentacion", constraint=models.UniqueConstraint(condition=Q(("presentacion_contenida__isnull", True)), fields=("producto",), name="uq_presentacion_base_producto")),
        migrations.AddConstraint(model_name="modeloproductoetiqueta", constraint=models.UniqueConstraint(fields=("producto", "etiqueta"), name="uq_producto_etiqueta")),
    ]
