from rest_framework import serializers

MAXIMO_FOTOGRAFIA_BYTES = 5 * 1024 * 1024


def validar_tamano_fotografia(archivo):
    if archivo and archivo.size > MAXIMO_FOTOGRAFIA_BYTES:
        raise serializers.ValidationError("La fotografía no puede superar 5 MB.")
    return archivo


class FilaSerializer(serializers.Serializer):
    presentacion_id=serializers.IntegerField(min_value=1)
    cantidad=serializers.IntegerField(min_value=1)


class AperturaSerializer(serializers.Serializer):
    filas=FilaSerializer(many=True,required=False,default=list)
    confirma_cero=serializers.BooleanField(required=False,default=False)
    clave_idempotencia=serializers.CharField(max_length=100)


class FiltroExistenciasSerializer(serializers.Serializer):
    q=serializers.CharField(required=False,allow_blank=True,default="")
    ubicacion_id=serializers.IntegerField(required=False,allow_null=True,min_value=1)
    apertura=serializers.ChoiceField(choices=["pendiente","iniciada"],required=False,allow_blank=True,default="")
    bajo_minimo=serializers.BooleanField(required=False,default=False)
    incluir_inactivos=serializers.BooleanField(required=False,default=False)
    con_ingresos_pendientes=serializers.BooleanField(required=False,default=False)
    pagina=serializers.IntegerField(required=False,default=1,min_value=1)
    tamano=serializers.IntegerField(required=False,default=12,min_value=1,max_value=100)


class ConfiguracionProductoSerializer(serializers.Serializer):
    stock_minimo_base=serializers.IntegerField(required=False,allow_null=True,min_value=0)
    ubicacion_ids=serializers.ListField(child=serializers.IntegerField(min_value=1),required=False,default=list)


class UbicacionSerializer(serializers.Serializer):
    tipo=serializers.ChoiceField(choices=["zona","estructura","posicion"])
    numero=serializers.IntegerField(min_value=1,max_value=999)
    referencia=serializers.CharField(required=False,allow_blank=True,default="",max_length=250,trim_whitespace=True)
    padre_id=serializers.IntegerField(required=False,allow_null=True,min_value=1)


class ActualizarUbicacionSerializer(serializers.Serializer):
    referencia=serializers.CharField(required=False,allow_blank=True,default="",max_length=250,trim_whitespace=True)


class FiltroCasosSerializer(serializers.Serializer):
    q=serializers.CharField(required=False,allow_blank=True,default="")
    producto_id=serializers.IntegerField(required=False,allow_null=True,min_value=1)
    motivo=serializers.ChoiceField(choices=["faltante","dano"],required=False,allow_blank=True,default="")
    estado=serializers.ChoiceField(choices=["pendiente","confirmado","cerrado_sin_perdida","anulado"],required=False,allow_blank=True,default="")
    fecha_desde=serializers.DateField(required=False,allow_null=True)
    fecha_hasta=serializers.DateField(required=False,allow_null=True)
    pagina=serializers.IntegerField(required=False,default=1,min_value=1)
    tamano=serializers.IntegerField(required=False,default=12,min_value=1,max_value=100)


class CasoInventarioSerializer(serializers.Serializer):
    producto_id=serializers.IntegerField(min_value=1)
    motivo=serializers.ChoiceField(choices=["faltante","dano"])
    presentacion_id=serializers.IntegerField(required=False,allow_null=True,min_value=1)
    cantidad=serializers.IntegerField(required=False,allow_null=True,min_value=1)
    explicacion=serializers.CharField(trim_whitespace=True)
    fotografia=serializers.ImageField(required=False,allow_null=True,validators=[validar_tamano_fotografia])
    clave_idempotencia=serializers.CharField(max_length=100)


class ActualizarCasoSerializer(serializers.Serializer):
    presentacion_id=serializers.IntegerField(required=False,allow_null=True,min_value=1)
    cantidad=serializers.IntegerField(required=False,allow_null=True,min_value=1)
    explicacion=serializers.CharField(trim_whitespace=True)
    fotografia=serializers.ImageField(required=False,allow_null=True,validators=[validar_tamano_fotografia])


class ExplicacionSerializer(serializers.Serializer):
    explicacion=serializers.CharField(trim_whitespace=True)


class ExplicacionIdempotenteSerializer(ExplicacionSerializer):
    clave_idempotencia=serializers.CharField(max_length=100)


class AccionCasoSerializer(ExplicacionIdempotenteSerializer):
    presentacion_id=serializers.IntegerField(min_value=1)
    cantidad=serializers.IntegerField(min_value=1)
    fotografia=serializers.ImageField(required=False,allow_null=True,validators=[validar_tamano_fotografia])


class CorreccionCasoSerializer(AccionCasoSerializer):
    direccion=serializers.ChoiceField(choices=["entrada","salida"])
    accion_corregida_id=serializers.IntegerField(min_value=1)


class FilaCorreccionSerializer(serializers.Serializer):
    producto_id=serializers.IntegerField(min_value=1)
    presentacion_id=serializers.IntegerField(min_value=1)
    cantidad=serializers.IntegerField(min_value=1)
    direccion=serializers.ChoiceField(choices=["entrada","salida"])


class CorreccionInventarioSerializer(ExplicacionIdempotenteSerializer):
    operacion_origen_id=serializers.IntegerField(min_value=1)
    filas=FilaCorreccionSerializer(many=True,allow_empty=False)
    fotografia=serializers.ImageField(required=False,allow_null=True,validators=[validar_tamano_fotografia])


class AumentoInventarioSerializer(ExplicacionIdempotenteSerializer):
    presentacion_id=serializers.IntegerField(min_value=1)
    cantidad=serializers.IntegerField(min_value=1)


class FiltroConciliacionesSerializer(serializers.Serializer):
    estado=serializers.ChoiceField(choices=["pendiente","conciliada"],required=False,allow_blank=True,default="")


class ConfirmarConciliacionSerializer(ExplicacionIdempotenteSerializer):
    revision_origen=serializers.CharField(max_length=120)
