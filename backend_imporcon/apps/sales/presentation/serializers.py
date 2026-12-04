from decimal import Decimal

from rest_framework import serializers


class LineaPedidoSerializer(serializers.Serializer):
    producto_id = serializers.IntegerField(min_value=1)
    presentacion_id = serializers.IntegerField(min_value=1)
    cantidad = serializers.IntegerField(min_value=1)


class GuardarPedidoSerializer(serializers.Serializer):
    cliente_id = serializers.IntegerField(min_value=1, required=False, allow_null=True, default=None)
    fecha_hora_entrega = serializers.DateTimeField(required=False, allow_null=True, default=None)
    observaciones = serializers.CharField(required=False, allow_blank=True, default="", max_length=1000)
    lineas = LineaPedidoSerializer(many=True, required=False, default=list)
    preparador_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), required=False, default=list)
    clave_idempotencia = serializers.CharField(max_length=100, trim_whitespace=True)


class FiltroPedidosSerializer(serializers.Serializer):
    q = serializers.CharField(required=False, allow_blank=True, default="", max_length=180)
    estado = serializers.ChoiceField(required=False, allow_blank=True, default="", choices=["borrador", "pendiente_preparacion", "en_preparacion", "preparado", "cancelado", "convertido_venta"])
    asignado_a = serializers.IntegerField(required=False, min_value=1, allow_null=True)
    pagina = serializers.IntegerField(required=False, min_value=1, default=1)
    tamano = serializers.IntegerField(required=False, min_value=1, max_value=100, default=12)


class MotivoSerializer(serializers.Serializer):
    motivo = serializers.CharField(min_length=3, max_length=1000, trim_whitespace=True)


class PreparadoresSerializer(serializers.Serializer):
    usuario_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), allow_empty=True)


class EscaneoSerializer(serializers.Serializer):
    codigo = serializers.CharField(max_length=64, trim_whitespace=True)
    clave_idempotencia = serializers.CharField(max_length=100, trim_whitespace=True)


class ConsultaCodigoSerializer(serializers.Serializer):
    codigo = serializers.CharField(max_length=64, trim_whitespace=True)


class ConteoSerializer(serializers.Serializer):
    producto_id = serializers.IntegerField(min_value=1)
    presentacion_id = serializers.IntegerField(min_value=1)
    cantidad = serializers.IntegerField(min_value=1)
    clave_idempotencia = serializers.CharField(max_length=100, trim_whitespace=True)


class ProductoPreparacionSerializer(serializers.Serializer):
    producto_id = serializers.IntegerField(min_value=1)


class ReversionSerializer(serializers.Serializer):
    motivo = serializers.CharField(min_length=3, max_length=1000, trim_whitespace=True)
    clave_idempotencia = serializers.CharField(max_length=100, trim_whitespace=True)


class FaltanteSerializer(serializers.Serializer):
    producto_id = serializers.IntegerField(min_value=1)
    cantidad_base_faltante = serializers.IntegerField(min_value=1)
    descripcion = serializers.CharField(min_length=3, max_length=1000, trim_whitespace=True)


class ResolverFaltanteSerializer(serializers.Serializer):
    detalle_id = serializers.IntegerField(min_value=1, required=False, allow_null=True, default=None)
    nueva_cantidad_vigente = serializers.IntegerField(min_value=0, required=False, allow_null=True, default=None)
    resolucion = serializers.CharField(min_length=3, max_length=1000, trim_whitespace=True)


class LineaVentaSerializer(serializers.Serializer):
    producto_id = serializers.IntegerField(min_value=1)
    presentacion_id = serializers.IntegerField(min_value=1)
    cantidad = serializers.IntegerField(min_value=1)


class MedioPagoSerializer(serializers.Serializer):
    medio = serializers.ChoiceField(choices=["efectivo", "transferencia", "qr", "otro"])
    monto_aplicado = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.01"))
    monto_recibido = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.01"))
    referencia = serializers.CharField(required=False, allow_blank=True, default="", max_length=160)


class AplicacionPagoSerializer(serializers.Serializer):
    venta_id = serializers.IntegerField(min_value=1)
    monto_aplicado = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.01"))
    cuota_id = serializers.IntegerField(min_value=1, required=False, allow_null=True, default=None)


class PlanPagoConfirmacionSerializer(serializers.Serializer):
    frecuencia = serializers.ChoiceField(choices=["semanal", "quincenal", "mensual"])
    numero_cuotas = serializers.IntegerField(min_value=1, max_value=120)
    fecha_primera_cuota = serializers.DateField()
    tasa_interes_mensual = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=0, max_value=100,
        required=False, default=Decimal("0.00"),
    )


class ConfirmarVentaSerializer(serializers.Serializer):
    cliente_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    pedido_id = serializers.IntegerField(min_value=1, required=False, allow_null=True, default=None)
    condicion_pago = serializers.ChoiceField(choices=["contado", "credito"])
    identidad_verificada = serializers.BooleanField()
    numero_nota_fisica = serializers.CharField(required=False, allow_blank=True, allow_null=True, default=None, max_length=40)
    lineas = LineaVentaSerializer(many=True, required=False, default=list)
    medios = MedioPagoSerializer(many=True, required=False, default=list)
    plan_pago = PlanPagoConfirmacionSerializer(required=False, allow_null=True, default=None)
    clave_idempotencia = serializers.CharField(max_length=100, trim_whitespace=True)


class RegistrarPagoSerializer(serializers.Serializer):
    cliente_id = serializers.IntegerField(min_value=1)
    tipo = serializers.ChoiceField(choices=["pago_venta", "abono"])
    medios = MedioPagoSerializer(many=True, allow_empty=False)
    aplicaciones = AplicacionPagoSerializer(many=True, required=False, default=list)
    fecha_pago = serializers.DateTimeField(required=False, allow_null=True, default=None)
    observacion = serializers.CharField(required=False, allow_blank=True, default="", max_length=1000)
    clave_idempotencia = serializers.CharField(max_length=100, trim_whitespace=True)


class FiltroVentasSerializer(serializers.Serializer):
    q = serializers.CharField(required=False, allow_blank=True, default="", max_length=180)
    condicion_pago = serializers.ChoiceField(required=False, allow_blank=True, default="", choices=["contado", "credito"])
    estado_pago = serializers.ChoiceField(required=False, allow_blank=True, default="", choices=["sin_pago", "parcial", "pagada"])
    fecha_desde = serializers.DateField(required=False, allow_null=True, default=None)
    fecha_hasta = serializers.DateField(required=False, allow_null=True, default=None)
    pagina = serializers.IntegerField(required=False, min_value=1, default=1)
    tamano = serializers.IntegerField(required=False, min_value=1, max_value=100, default=12)


class AnularPagoSerializer(serializers.Serializer):
    motivo = serializers.CharField(min_length=3, max_length=1000, trim_whitespace=True)
    reemplazo = RegistrarPagoSerializer(required=False, allow_null=True, default=None)


class EnviarDocumentoSerializer(serializers.Serializer):
    destinatario = serializers.EmailField()


class CrearPlanPagoSerializer(serializers.Serializer):
    venta_id = serializers.IntegerField(min_value=1)
    frecuencia = serializers.ChoiceField(choices=["semanal", "quincenal", "mensual"])
    numero_cuotas = serializers.IntegerField(min_value=1, max_value=120)
    fecha_primera_cuota = serializers.DateField()
    tasa_interes_mensual = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=0, max_value=100,
        required=False, default=Decimal("0.00"),
    )
