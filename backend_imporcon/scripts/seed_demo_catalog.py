"""Carga productos de demostración idempotentes para revisar las tarjetas de Catálogo."""

import os
import sys
from pathlib import Path

import django

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
django.setup()

from django.db import transaction  # noqa: E402

from apps.catalog.infrastructure.models import (  # noqa: E402
    ModeloCategoria,
    ModeloEtiqueta,
    ModeloPresentacion,
    ModeloProducto,
    ModeloProductoEtiqueta,
    ModeloProductoFoto,
)
PRODUCTOS = [
    ("Globos metalizados #12 surtidos", "Globos", "Globos de látex metalizado en colores surtidos, ideales para arcos y decoraciones.", True, "/assets/demo-products/globos.svg", [("Pieza", 1, "2.50"), ("Bolsa de 50", 50, "95.00"), ("Caja de 20 bolsas", 20, "1750.00")], "IMP-GLO-001"),
    ("Vasos celestes 9 oz", "Desechables", "Vasos resistentes para mesas dulces, cumpleaños y eventos infantiles.", True, "/assets/demo-products/vasos.svg", [("Unidad", 1, "0.45"), ("Paquete de 50", 50, "18.00"), ("Caja de 20 paquetes", 20, "330.00")], "IMP-VAS-002"),
    ("Platos dorados 23 cm", "Desechables", "Plato redondo con acabado dorado para celebraciones elegantes.", True, "/assets/demo-products/platos.svg", [("Pieza", 1, "1.20"), ("Paquete de 10", 10, "10.00"), ("Caja de 24 paquetes", 24, "220.00")], "IMP-PLA-003"),
    ("Servilletas lilas premium", "Desechables", "Servilletas de dos capas en tono lila para combinar con distintas temáticas.", True, "/assets/demo-products/servilletas.svg", [("Unidad", 1, None), ("Paquete de 20", 20, "14.00")], None),
    ("Guirnalda Feliz Cumpleaños", "Decoración", "Banderines multicolor reutilizables con letras de acabado brillante.", True, "/assets/demo-products/guirnalda.svg", [("Unidad", 1, "28.00"), ("Caja de 12", 12, "300.00")], "IMP-GUI-005"),
    ("Velas espiral multicolor", "Repostería", "Set de velas espirales para tortas, presentado en colores variados.", True, "/assets/demo-products/velas.svg", [("Pieza", 1, "1.00"), ("Blíster de 12", 12, "10.00")], "IMP-VEL-006"),
    ("Mantel plástico azul 1.37 × 2.74 m", "Decoración", "Mantel impermeable y desechable para mesas rectangulares.", True, "/assets/demo-products/mantel.svg", [("Unidad", 1, "16.00"), ("Paquete de 6", 6, "84.00")], "IMP-MAN-007"),
    ("Kit cotillón neón premium", "Cotillón", "Kit demostrativo con accesorios neón para fiestas y celebraciones nocturnas.", True, "/assets/demo-products/cotillon.svg", [("Set", 1, "45.00"), ("Caja de 10", 10, "410.00")], None),
]


def ejecutar():
    with transaction.atomic():
        principal, _ = ModeloCategoria.objects.get_or_create(nombre="Fiesta y celebraciones", categoria_padre=None, defaults={"activa": True})
        categorias = {
            nombre: ModeloCategoria.objects.get_or_create(nombre=nombre, categoria_padre=principal, defaults={"activa": True})[0]
            for nombre in ["Globos", "Desechables", "Decoración", "Repostería", "Cotillón"]
        }
        etiquetas = {
            nombre: ModeloEtiqueta.objects.get_or_create(nombre=nombre, defaults={"activa": True})[0]
            for nombre in ["Demo", "Más vendido", "Nuevo"]
        }
        nuevos = 0
        for indice, (nombre, categoria, descripcion, activo, foto, presentaciones, _codigo) in enumerate(PRODUCTOS):
            producto = ModeloProducto.objects.filter(nombre=nombre).first()
            creado = producto is None
            if creado:
                producto = ModeloProducto.objects.create(
                    codigo_interno=f"TMPDEMO{indice + 1:06d}",
                    nombre=nombre,
                    categoria=categorias[categoria],
                    descripcion=descripcion,
                    activo=activo,
                )
                producto.codigo_interno = f"IMP-P{producto.pk:06d}"
                producto.save(update_fields=["codigo_interno"])
            else:
                producto.categoria = categorias[categoria]
                producto.descripcion = descripcion
                producto.activo = activo
                producto.save(update_fields=["categoria", "descripcion", "activo"])
            nuevos += int(creado)
            base_nombre, _, base_precio = presentaciones[0]
            base = producto.presentaciones.filter(presentacion_contenida__isnull=True).first()
            if base:
                base.nombre=base_nombre;base.cantidad_contenida=1;base.precio_lista_bs=base_precio;base.activa=True;base.save()
            else:
                base = ModeloPresentacion.objects.create(producto=producto, nombre=base_nombre, presentacion_contenida=None, cantidad_contenida=1, precio_lista_bs=base_precio, activa=True)
            contenida = base
            for presentacion_nombre, cantidad, precio in presentaciones[1:]:
                contenida, _ = ModeloPresentacion.objects.update_or_create(producto=producto, nombre=presentacion_nombre, defaults={"presentacion_contenida": contenida, "cantidad_contenida": cantidad, "precio_lista_bs": precio, "activa": True})
            ModeloProductoFoto.objects.update_or_create(producto=producto, es_principal=True, defaults={"archivo_url": foto, "orden": 0})
            ModeloProductoEtiqueta.objects.get_or_create(producto=producto, etiqueta=etiquetas["Demo"])
            if indice in (0, 1, 2):
                ModeloProductoEtiqueta.objects.get_or_create(producto=producto, etiqueta=etiquetas["Más vendido"])
            if indice in (4, 5):
                ModeloProductoEtiqueta.objects.get_or_create(producto=producto, etiqueta=etiquetas["Nuevo"])
        print({"productos_demo": len(PRODUCTOS), "productos_nuevos": nuevos, "categorias": ModeloCategoria.objects.count(), "fotos": ModeloProductoFoto.objects.count()})


if __name__ == "__main__":
    ejecutar()
