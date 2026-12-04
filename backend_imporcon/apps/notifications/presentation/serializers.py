from rest_framework import serializers


class ListadoNotificacionesSerializer(serializers.Serializer):
    pagina = serializers.IntegerField(required=False, default=1, min_value=1)
    tamano = serializers.IntegerField(required=False, default=15, min_value=1, max_value=50)
    solo_no_leidas = serializers.BooleanField(required=False, default=False)
    estado = serializers.ChoiceField(choices=["todos", "no_leidas", "leidas"], required=False, default="todos")
    tipo = serializers.ChoiceField(
        choices=["stock_bajo", "producto_agotado", "pedido_preparado", "cuota_vencida", "llegada_proxima"],
        required=False, allow_blank=True, default="",
    )
    nivel = serializers.ChoiceField(
        choices=["info", "advertencia", "critica"], required=False, allow_blank=True, default=""
    )
    vigencia = serializers.ChoiceField(choices=["todas", "vigentes", "resueltas"], required=False, default="todas")
    q = serializers.CharField(required=False, allow_blank=True, default="", max_length=120)
