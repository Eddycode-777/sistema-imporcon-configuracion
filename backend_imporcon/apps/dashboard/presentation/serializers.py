from rest_framework import serializers


class ConsultaDashboardSerializer(serializers.Serializer):
    periodo = serializers.ChoiceField(choices=["hoy", "7d", "mes", "6m"], default="mes")
