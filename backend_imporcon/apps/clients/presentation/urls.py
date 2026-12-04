from django.urls import path

from apps.clients.presentation.views import (
    ClienteCreditoView,
    ClienteDetailView,
    ClienteEstadoView,
    ClienteLimitesCreditoView,
    ClientesListCreateView,
    CoincidenciasClientesView,
    DescuentosClientesView,
)

app_name = "clients"

urlpatterns = [
    path("clientes/", ClientesListCreateView.as_view(), name="lista"),
    path("clientes/coincidencias/", CoincidenciasClientesView.as_view(), name="coincidencias"),
    path("clientes/descuentos/", DescuentosClientesView.as_view(), name="descuentos"),
    path("clientes/<int:cliente_id>/", ClienteDetailView.as_view(), name="detalle"),
    path("clientes/<int:cliente_id>/credito/", ClienteCreditoView.as_view(), name="credito"),
    path("clientes/<int:cliente_id>/limites-credito/", ClienteLimitesCreditoView.as_view(), name="limites-credito"),
    path("clientes/<int:cliente_id>/estado/", ClienteEstadoView.as_view(), name="estado"),
]

