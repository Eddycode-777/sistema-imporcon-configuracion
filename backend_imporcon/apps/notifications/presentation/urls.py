from django.urls import path

from .views import (
    ContadorNotificacionesView,
    LeerNotificacionView,
    LeerTodasNotificacionesView,
    NotificacionesView,
)

app_name = "notifications"

urlpatterns = [
    path("", NotificacionesView.as_view(), name="listado"),
    path("contador/", ContadorNotificacionesView.as_view(), name="contador"),
    path("<int:notificacion_id>/leer/", LeerNotificacionView.as_view(), name="leer"),
    path("leer-todas/", LeerTodasNotificacionesView.as_view(), name="leer-todas"),
]
