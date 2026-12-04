from django.contrib import admin

from apps.catalog.infrastructure.models import (
    ModeloCategoria,
    ModeloCodigoPresentacion,
    ModeloEmisionEtiqueta,
    ModeloGtinAutorizado,
    ModeloEtiqueta,
    ModeloPresentacion,
    ModeloProducto,
    ModeloProductoEtiqueta,
    ModeloProductoFoto,
)


@admin.register(ModeloCategoria)
class CategoriaAdmin(admin.ModelAdmin):
    list_display = ("nombre", "categoria_padre", "activa")
    list_filter = ("activa",)
    search_fields = ("nombre",)


class PresentacionInline(admin.TabularInline):
    model = ModeloPresentacion
    extra = 0


class FotoInline(admin.TabularInline):
    model = ModeloProductoFoto
    extra = 0


@admin.register(ModeloProducto)
class ProductoAdmin(admin.ModelAdmin):
    list_display = ("nombre", "categoria", "activo", "actualizado_en")
    list_filter = ("activo", "categoria")
    search_fields = ("nombre", "descripcion")
    inlines = (PresentacionInline, FotoInline)


admin.site.register(ModeloEtiqueta)
admin.site.register(ModeloProductoEtiqueta)


@admin.register(ModeloGtinAutorizado)
class GtinAutorizadoAdmin(admin.ModelAdmin):
    list_display = ("valor", "estado", "procedencia", "referencia", "fecha_registro")
    list_filter = ("estado", "procedencia")
    search_fields = ("valor", "referencia")
    readonly_fields = ("fecha_registro", "fecha_asignacion")


@admin.register(ModeloCodigoPresentacion)
class CodigoPresentacionAdmin(admin.ModelAdmin):
    list_display = ("valor", "simbologia", "presentacion", "estado", "fecha_primera_emision")
    list_filter = ("simbologia", "estado")
    search_fields = ("valor", "presentacion__nombre", "presentacion__producto__nombre")
    readonly_fields = ("fecha_creacion", "fecha_primera_emision", "fecha_retiro")


@admin.register(ModeloEmisionEtiqueta)
class EmisionEtiquetaAdmin(admin.ModelAdmin):
    list_display = ("codigo", "accion", "formato", "copias", "usuario", "fecha")
    list_filter = ("accion", "formato")
    readonly_fields = ("fecha",)
