from rest_framework import serializers
from apps.catalog.domain.constants import TIPOS_EMPAQUE_PERMITIDOS, UNIDADES_BASE_PERMITIDAS


class CategoriaSerializer(serializers.Serializer):
    nombre = serializers.CharField(max_length=120, trim_whitespace=True)
    categoria_padre_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    activa = serializers.BooleanField(required=False, default=True)


class ActualizarCategoriaSerializer(serializers.Serializer):
    nombre = serializers.CharField(max_length=120, required=False, trim_whitespace=True)
    categoria_padre_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    activa = serializers.BooleanField(required=False)


class ProductoSerializer(serializers.Serializer):
    nombre = serializers.CharField(max_length=200, trim_whitespace=True)
    categoria_id = serializers.IntegerField(min_value=1)
    familia_predictiva_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    presentacion_base = serializers.ChoiceField(choices=UNIDADES_BASE_PERMITIDAS, required=False, default="Pieza")
    descripcion = serializers.CharField(required=False, allow_blank=True, default="")
    foto_principal_url = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    foto_principal_archivo = serializers.ImageField(required=False, allow_null=True, write_only=True)
    fotos_galeria = serializers.ListField(child=serializers.CharField(max_length=500, allow_blank=False), required=False, default=list, max_length=8)
    fotos_galeria_archivos = serializers.ListField(child=serializers.ImageField(), required=False, default=list, max_length=8, write_only=True)
    etiquetas = serializers.ListField(
        child=serializers.CharField(max_length=80), required=False, default=list
    )
    activo = serializers.BooleanField(required=False, default=True)

    def validate(self, attrs):
        archivos = ([attrs.get("foto_principal_archivo")] if attrs.get("foto_principal_archivo") else []) + attrs.get("fotos_galeria_archivos", [])
        for archivo in archivos:
            if archivo.content_type not in {"image/jpeg", "image/png", "image/webp"}:
                raise serializers.ValidationError({"imagenes": "Solo se permiten imágenes JPG, PNG o WebP."})
            if archivo.size > 5 * 1024 * 1024:
                raise serializers.ValidationError({"imagenes": "Cada imagen debe pesar como máximo 5 MB."})
        return attrs


class ActualizarProductoSerializer(serializers.Serializer):
    nombre = serializers.CharField(max_length=200, required=False, trim_whitespace=True)
    categoria_id = serializers.IntegerField(required=False, min_value=1)
    familia_predictiva_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    descripcion = serializers.CharField(required=False, allow_blank=True)
    etiquetas = serializers.ListField(
        child=serializers.CharField(max_length=80, allow_blank=True), required=False
    )
    activo = serializers.BooleanField(required=False)
    foto_principal_archivo = serializers.ImageField(required=False, allow_null=True, write_only=True)

    def validate_foto_principal_archivo(self, archivo):
        if archivo is None:
            return archivo
        if archivo.content_type not in {"image/jpeg", "image/png", "image/webp"}:
            raise serializers.ValidationError("Solo se permiten imágenes JPG, PNG o WebP.")
        if archivo.size > 5 * 1024 * 1024:
            raise serializers.ValidationError("La imagen debe pesar como máximo 5 MB.")
        return archivo


class PresentacionSerializer(serializers.Serializer):
    nombre = serializers.ChoiceField(choices=TIPOS_EMPAQUE_PERMITIDOS)
    presentacion_contenida_id = serializers.IntegerField(min_value=1)
    cantidad_contenida = serializers.IntegerField(min_value=2)
    precio_lista_bs = serializers.DecimalField(
        max_digits=12, decimal_places=2, required=False, allow_null=True, min_value=0
    )
    activa = serializers.BooleanField(required=False, default=True)


class ActualizarPresentacionSerializer(serializers.Serializer):
    nombre = serializers.CharField(max_length=120, required=False, trim_whitespace=True)
    presentacion_contenida_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    cantidad_contenida = serializers.IntegerField(required=False, min_value=1)
    precio_lista_bs = serializers.DecimalField(
        max_digits=12, decimal_places=2, required=False, allow_null=True, min_value=0
    )
    activa = serializers.BooleanField(required=False)


class FotoProductoSerializer(serializers.Serializer):
    archivo_url = serializers.CharField(max_length=500)
    es_principal = serializers.BooleanField(required=False, default=False)
    orden = serializers.IntegerField(required=False, default=0, min_value=0)


class AsignarEAN13Serializer(serializers.Serializer):
    gtin_id = serializers.IntegerField(min_value=1)


class RegistrarGtinsSerializer(serializers.Serializer):
    valores = serializers.ListField(
        child=serializers.RegexField(r"^\d{13}$"), min_length=1, max_length=500
    )
    referencia = serializers.CharField(
        max_length=200, required=False, allow_blank=True, default=""
    )


class CorregirCodigoSerializer(serializers.Serializer):
    motivo = serializers.CharField(max_length=500, trim_whitespace=True)
    gtin_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)


class ItemEmisionSerializer(serializers.Serializer):
    codigo_id = serializers.IntegerField(min_value=1)
    copias = serializers.IntegerField(min_value=1, default=1)


class EmitirEtiquetasSerializer(serializers.Serializer):
    items = ItemEmisionSerializer(many=True, allow_empty=False)
    accion = serializers.ChoiceField(choices=["impresion", "descarga"])
    formato = serializers.ChoiceField(choices=["pdf", "svg"])


class IniciarCatalogacionSerializer(serializers.Serializer):
    requiere_desglose=serializers.BooleanField(default=False)
class VinculoP3Serializer(serializers.Serializer):
    producto_id=serializers.IntegerField(min_value=1)
    observacion=serializers.CharField(required=False,allow_blank=True,default="",max_length=1000)
class ConfirmarCatalogacionSerializer(serializers.Serializer):
    desglose_completo=serializers.BooleanField(default=False);observacion=serializers.CharField(required=False,allow_blank=True,default="")
class DistribucionP3Serializer(serializers.Serializer):
    incidencia_id=serializers.IntegerField(min_value=1);presentacion_id=serializers.IntegerField(min_value=1)
    afectadas=serializers.DecimalField(max_digits=18,decimal_places=3,min_value=0);recuperadas=serializers.DecimalField(max_digits=18,decimal_places=3,min_value=0)
class ActualizarVinculoP3Serializer(serializers.Serializer):
    producto_id=serializers.IntegerField(min_value=1)
    observacion=serializers.CharField(required=False,allow_blank=True,default="",max_length=1000)
    motivo=serializers.CharField(min_length=3,max_length=500)
class RetirarVinculoP3Serializer(serializers.Serializer):
    motivo=serializers.CharField(min_length=3,max_length=500)
class FilaIngresoP3Serializer(serializers.Serializer):
    presentacion_id=serializers.IntegerField(min_value=1)
    cantidad=serializers.IntegerField(min_value=1)
class ConfirmarIngresoP3Serializer(serializers.Serializer):
    filas=FilaIngresoP3Serializer(many=True,allow_empty=True)
    justificacion_incidencias=serializers.CharField(required=False,allow_blank=True,default="")
    clave_idempotencia=serializers.CharField(max_length=100)
