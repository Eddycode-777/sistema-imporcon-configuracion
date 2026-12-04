from decimal import Decimal

from rest_framework import serializers


class ClienteSerializer(serializers.Serializer):
    nombre_completo = serializers.CharField(max_length=180, trim_whitespace=True)
    nombre_negocio = serializers.CharField(max_length=180, required=False, allow_blank=True, default="")
    ci = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")
    telefono = serializers.CharField(max_length=40, required=False, allow_blank=True, default="")
    correo = serializers.EmailField(required=False, allow_blank=True, default="")
    referencia_nombre = serializers.CharField(max_length=180, required=False, allow_blank=True, default="")
    referencia_telefono = serializers.CharField(max_length=40, required=False, allow_blank=True, default="")
    referencia_relacion = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")
    clasificacion = serializers.ChoiceField(choices=["nuevo", "fijo"], required=False, default="nuevo")
    observaciones = serializers.CharField(required=False, allow_blank=True, default="")


class ActualizarClienteSerializer(serializers.Serializer):
    nombre_completo = serializers.CharField(max_length=180, required=False, trim_whitespace=True)
    nombre_negocio = serializers.CharField(max_length=180, required=False, allow_blank=True)
    ci = serializers.CharField(max_length=80, required=False, allow_blank=True)
    telefono = serializers.CharField(max_length=40, required=False, allow_blank=True)
    correo = serializers.EmailField(required=False, allow_blank=True)
    referencia_nombre = serializers.CharField(max_length=180, required=False, allow_blank=True)
    referencia_telefono = serializers.CharField(max_length=40, required=False, allow_blank=True)
    referencia_relacion = serializers.CharField(max_length=80, required=False, allow_blank=True)
    clasificacion = serializers.ChoiceField(choices=["nuevo", "fijo"], required=False)
    observaciones = serializers.CharField(required=False, allow_blank=True)


class FiltroClientesSerializer(serializers.Serializer):
    q = serializers.CharField(required=False, allow_blank=True, default="")
    clasificacion = serializers.ChoiceField(choices=["nuevo", "fijo"], required=False, allow_blank=True, default="")
    estado_credito = serializers.ChoiceField(choices=["habilitado", "suspendido"], required=False, allow_blank=True, default="")
    estado = serializers.ChoiceField(choices=["activos", "inactivos", "todos"], required=False, default="activos")
    pagina = serializers.IntegerField(min_value=1, required=False, default=1)
    tamano = serializers.IntegerField(min_value=1, max_value=100, required=False, default=12)


class CambioCreditoSerializer(serializers.Serializer):
    estado_credito = serializers.ChoiceField(choices=["habilitado", "suspendido"])
    motivo = serializers.CharField(min_length=3, max_length=500, trim_whitespace=True)


class LimitesCreditoSerializer(serializers.Serializer):
    limite_creditos_activos = serializers.IntegerField(min_value=1, max_value=100)
    limite_credito_bs = serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=Decimal("0.01"), max_value=Decimal("10000.00")
    )
    motivo = serializers.CharField(min_length=3, max_length=500, trim_whitespace=True)


class CambioEstadoSerializer(serializers.Serializer):
    activo = serializers.BooleanField()
    motivo = serializers.CharField(min_length=3, max_length=500, trim_whitespace=True)


class DescuentosSerializer(serializers.Serializer):
    nuevo = serializers.DecimalField(max_digits=5, decimal_places=2, min_value=0, max_value=50)
    fijo = serializers.DecimalField(max_digits=5, decimal_places=2, min_value=0, max_value=50)
    version = serializers.CharField(max_length=80)


class CoincidenciasSerializer(serializers.Serializer):
    q = serializers.CharField(min_length=2, max_length=180, trim_whitespace=True)
