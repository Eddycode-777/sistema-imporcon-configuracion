from django.urls import path
from .views import ResumenAdministradorView

app_name = "dashboard"
urlpatterns = [path("administrador/resumen/", ResumenAdministradorView.as_view(), name="resumen-administrador")]
