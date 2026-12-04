from django.contrib import admin

from apps.notifications.infrastructure.models import ModeloNotificacion


@admin.register(ModeloNotificacion)
class NotificacionAdmin(admin.ModelAdmin):
    list_display = ("titulo", "destinatario", "tipo", "nivel", "leida", "vigente", "fecha_creacion")
    list_filter = ("tipo", "nivel", "leida", "vigente")
    search_fields = ("titulo", "mensaje", "clave_evento", "destinatario__username")
    readonly_fields = ("fecha_creacion", "fecha_actualizacion")
