"""
Configuración principal de URLs — IMPORCON S.R.L.

Registra todas las rutas del proyecto.
Los módulos del sistema se montan bajo /api/<modulo>/.
"""

from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.http import JsonResponse


def health_check(_request):
    """Comprobación mínima usada por Docker sin exponer información interna."""
    return JsonResponse({"status": "ok"})

urlpatterns = [
    path("health/", health_check, name="health-check"),
    path("admin/", admin.site.urls),

    # ── Módulo de Seguridad ───────────────────────────────────────────────────
    path("api/security/", include("apps.security.presentation.urls", namespace="security")),

    # ── Módulo de Abastecimiento e Importación ────────────────────────────────
    # Fase 1 (pedido y cotización) activa. La importación del Excel y la recepción
    # todavía no existen: sus rutas no se registran acá hasta que existan de verdad,
    # para que un 404 signifique "no implementado" y no "ruta mal escrita".
    path("api/supply/", include("apps.supply.presentation.urls", namespace="supply")),
    path("api/catalog/", include("apps.catalog.presentation.urls", namespace="catalog")),
    path("api/inventory/", include("apps.inventory.presentation.urls", namespace="inventory")),
    path("api/clients/", include("apps.clients.presentation.urls", namespace="clients")),
    path("api/sales/", include("apps.sales.presentation.urls", namespace="sales")),
    path("api/dashboard/", include("apps.dashboard.presentation.urls", namespace="dashboard")),
    path("api/reports/", include("apps.reports.presentation.urls", namespace="reports")),
    path("api/forecasting/", include("apps.forecasting.presentation.urls", namespace="forecasting")),
    path("api/notifications/", include("apps.notifications.presentation.urls", namespace="notifications")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
