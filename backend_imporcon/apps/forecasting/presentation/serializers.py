from rest_framework import serializers


class SolicitudPronosticoSerializer(serializers.Serializer):
    familia = serializers.RegexField(
        regex=r"^[A-Z0-9_]+$",
        max_length=80,
        trim_whitespace=True,
    )
    fecha_desde = serializers.DateField()
    semanas = serializers.IntegerField(min_value=1, max_value=52)

    def validate_familia(self, value):
        return value.upper()


class SolicitudPlanificacionPronosticoSerializer(serializers.Serializer):
    fecha_estimada_llegada = serializers.DateField()
    semanas_cobertura = serializers.IntegerField(min_value=1, max_value=26)
    familias = serializers.ListField(
        child=serializers.RegexField(regex=r"^[A-Za-z0-9_]+$", max_length=80),
        min_length=1,
        max_length=20,
    )

    def validate_familias(self, value):
        familias = [familia.strip().upper() for familia in value]
        if len(familias) != len(set(familias)):
            raise serializers.ValidationError("No repita familias predictivas.")
        return tuple(familias)


class PronosticoSemanalSerializer(serializers.Serializer):
    semana = serializers.DateField()
    demanda_estimada = serializers.IntegerField(min_value=0)
    limite_inferior = serializers.IntegerField(min_value=0)
    limite_superior = serializers.IntegerField(min_value=0)


class ResultadoPronosticoSerializer(serializers.Serializer):
    familia = serializers.CharField()
    transformacion = serializers.CharField()
    estado_modelo = serializers.CharField()
    origen_datos = serializers.CharField()
    fecha_corte_modelo = serializers.DateField()
    total_demanda_estimada = serializers.IntegerField(min_value=0)
    advertencias = serializers.ListField(child=serializers.CharField())
    pronosticos = PronosticoSemanalSerializer(many=True)


class PronosticoFamiliaPlanificacionSerializer(serializers.Serializer):
    familia = serializers.CharField()
    demanda_hasta_llegada = serializers.IntegerField(min_value=0)
    demanda_cobertura = serializers.IntegerField(min_value=0)
    limite_inferior = serializers.IntegerField(min_value=0)
    limite_superior = serializers.IntegerField(min_value=0)
    estado_modelo = serializers.CharField()
    transformacion = serializers.CharField()
    advertencias = serializers.ListField(child=serializers.CharField())
    pronosticos_hasta_llegada = PronosticoSemanalSerializer(many=True)
    pronosticos_cobertura = PronosticoSemanalSerializer(many=True)


class ResultadoPlanificacionPronosticoSerializer(serializers.Serializer):
    fecha_estimada_llegada = serializers.DateField()
    fecha_inicio_pronostico = serializers.DateField()
    fecha_inicio_cobertura = serializers.DateField()
    semanas_hasta_llegada = serializers.IntegerField(min_value=1)
    semanas_cobertura = serializers.IntegerField(min_value=1)
    resultados = PronosticoFamiliaPlanificacionSerializer(many=True)


class ParticipacionProductoSerializer(serializers.Serializer):
    producto_id = serializers.IntegerField(min_value=1)
    porcentaje = serializers.DecimalField(
        max_digits=7,
        decimal_places=4,
        min_value=0,
        max_value=100,
    )


class DistribucionManualFamiliaSerializer(serializers.Serializer):
    familia = serializers.RegexField(regex=r"^[A-Za-z0-9_]+$", max_length=80)
    participaciones = ParticipacionProductoSerializer(many=True, allow_empty=False)


class SolicitudNecesidadCompraSerializer(SolicitudPlanificacionPronosticoSerializer):
    distribuciones_manuales = DistribucionManualFamiliaSerializer(
        many=True,
        required=False,
        default=list,
    )


class GuardarPlanificacionCompraSerializer(SolicitudNecesidadCompraSerializer):
    escenario = serializers.ChoiceField(
        choices=("esperado", "optimista", "conservador"),
        default="esperado",
    )


class CrearBorradorPedidoSerializer(serializers.Serializer):
    agente_compra_id = serializers.IntegerField(min_value=1)
    clave_idempotencia = serializers.CharField(min_length=8, max_length=100)


class DistribucionProductoCompraSerializer(serializers.Serializer):
    producto_id = serializers.IntegerField()
    codigo_interno = serializers.CharField()
    nombre = serializers.CharField()
    ventas_comparables = serializers.IntegerField(min_value=0)
    producto_nuevo_sin_historial = serializers.BooleanField()
    participacion_porcentual = serializers.DecimalField(
        max_digits=7, decimal_places=4, allow_null=True
    )
    cantidad_objetivo_base = serializers.IntegerField(min_value=0, allow_null=True)
    presentacion_id = serializers.IntegerField()
    presentacion_nombre = serializers.CharField()
    factor_base = serializers.IntegerField(min_value=1)
    cantidad_presentaciones = serializers.IntegerField(min_value=0, allow_null=True)
    cantidad_compra_base = serializers.IntegerField(min_value=0, allow_null=True)
    excedente_empaque_base = serializers.IntegerField(min_value=0, allow_null=True)


class RecomendacionCompraFamiliaSerializer(serializers.Serializer):
    familia = serializers.CharField()
    demanda_hasta_llegada = serializers.IntegerField(min_value=0)
    demanda_cobertura = serializers.IntegerField(min_value=0)
    limite_inferior_cobertura = serializers.IntegerField(min_value=0)
    limite_superior_cobertura = serializers.IntegerField(min_value=0)
    stock_fisico = serializers.IntegerField(allow_null=True)
    cantidad_reservada = serializers.IntegerField(min_value=0)
    stock_disponible = serializers.IntegerField(allow_null=True)
    stock_minimo = serializers.IntegerField(min_value=0)
    ingresos_antes_llegada = serializers.IntegerField(min_value=0)
    ingresos_durante_cobertura = serializers.IntegerField(min_value=0)
    stock_proyectado_llegada = serializers.IntegerField(allow_null=True)
    necesidad_recomendada_base = serializers.IntegerField(min_value=0, allow_null=True)
    estado_modelo = serializers.CharField()
    estado_calculo = serializers.CharField()
    origen_distribucion = serializers.CharField()
    suma_participacion = serializers.DecimalField(max_digits=7, decimal_places=4)
    advertencias = serializers.ListField(child=serializers.CharField())
    productos = DistribucionProductoCompraSerializer(many=True)


class ResultadoNecesidadCompraSerializer(serializers.Serializer):
    fecha_estimada_llegada = serializers.DateField()
    fecha_inicio_pronostico = serializers.DateField()
    fecha_inicio_cobertura = serializers.DateField()
    semanas_cobertura = serializers.IntegerField(min_value=1)
    recomendaciones = RecomendacionCompraFamiliaSerializer(many=True)


class PlanificacionCompraGuardadaSerializer(serializers.Serializer):
    id_planificacion = serializers.IntegerField()
    escenario = serializers.CharField()
    estado = serializers.CharField()
    creada_en = serializers.DateTimeField()
    pedido_borrador_id = serializers.IntegerField(allow_null=True)
    resultado = ResultadoNecesidadCompraSerializer()


class BorradorPedidoCreadoSerializer(serializers.Serializer):
    id_planificacion = serializers.IntegerField()
    id_pedido = serializers.IntegerField()
    numero_pedido = serializers.CharField()
    estado = serializers.CharField()
    origen = serializers.CharField()
    creado_ahora = serializers.BooleanField()


class ModeloPredictivoDisponibleSerializer(serializers.Serializer):
    familia = serializers.CharField()
    transformacion = serializers.CharField()
    fecha_corte = serializers.DateField()
    estado = serializers.CharField()
    origen_datos = serializers.CharField()
    regresores = serializers.ListField(child=serializers.CharField())
    wape = serializers.DecimalField(max_digits=10, decimal_places=4, allow_null=True)
    sesgo = serializers.DecimalField(max_digits=10, decimal_places=4, allow_null=True)


class FamiliaPredictivaSerializer(serializers.Serializer):
    id_familia_predictiva = serializers.IntegerField()
    codigo = serializers.CharField()
    nombre = serializers.CharField()
    descripcion = serializers.CharField()
    activa = serializers.BooleanField()
