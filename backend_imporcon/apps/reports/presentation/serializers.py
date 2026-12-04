from rest_framework import serializers


class BaseReporteSerializer(serializers.Serializer):
    fecha_desde = serializers.DateField(required=False, allow_null=True)
    fecha_hasta = serializers.DateField(required=False, allow_null=True)
    q = serializers.CharField(required=False, allow_blank=True, default="", max_length=120)
    pagina = serializers.IntegerField(required=False, default=1, min_value=1)
    tamano = serializers.IntegerField(required=False, default=20, min_value=1, max_value=100)


class ReporteVentasSerializer(BaseReporteSerializer):
    condicion_pago = serializers.ChoiceField(choices=["contado", "credito"], required=False, allow_blank=True, default="")
    cliente_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    categoria_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)


class ReporteInventarioSerializer(BaseReporteSerializer):
    vista = serializers.ChoiceField(choices=["existencias", "movimientos"], required=False, default="existencias")
    categoria_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    estado_stock = serializers.ChoiceField(
        choices=["todos", "normal", "bajo_minimo", "agotado", "sin_apertura"], required=False, default="todos"
    )
    tipo_movimiento = serializers.ChoiceField(
        choices=["apertura", "ingreso_recepcion", "salida_venta", "perdida", "recuperacion", "correccion", "anulacion", "conciliacion_recepcion", "ajuste_entrada"],
        required=False, allow_blank=True, default="",
    )
    direccion = serializers.ChoiceField(choices=["entrada", "salida"], required=False, allow_blank=True, default="")


class ReporteCobranzaSerializer(serializers.Serializer):
    q = serializers.CharField(required=False, allow_blank=True, default="", max_length=120)
    estado = serializers.ChoiceField(choices=["todos", "vigente", "vencida"], required=False, default="todos")
    pagina = serializers.IntegerField(required=False, default=1, min_value=1)
    tamano = serializers.IntegerField(required=False, default=20, min_value=1, max_value=100)


class ReporteAbastecimientoSerializer(BaseReporteSerializer):
    estado = serializers.ChoiceField(
        choices=["en_preparacion", "en_gestion_con_agente", "confirmado", "cancelado"],
        required=False, allow_blank=True, default="",
    )


class FormatoExportacionSerializer(serializers.Serializer):
    formato = serializers.ChoiceField(choices=["pdf", "excel"])
