"""
Manejador global de excepciones para Django REST Framework.

Convierte las excepciones del dominio en respuestas HTTP con formato JSON
consistente. Este handler se registra en REST_FRAMEWORK['EXCEPTION_HANDLER'].
"""

from rest_framework.views import exception_handler
from rest_framework.response import Response
from rest_framework import status
from apps.security.domain.exceptions import ErrorDominio
from apps.supply.domain.exceptions import ErrorAbastecimiento
from apps.catalog.domain.exceptions import ErrorCatalogo
from apps.inventory.domain.exceptions import ErrorInventario
from apps.clients.domain.exceptions import ErrorClientes
from apps.sales.domain.exceptions import ErrorPedidos
from apps.reports.domain.exceptions import ErrorReportes
from apps.forecasting.domain.exceptions import ErrorPronostico


def manejador_excepcion_global(exc, context):
    """
    Handler personalizado para DRF.

    Convierte las excepciones de dominio en respuestas JSON con el código HTTP que
    la propia excepción declara. Eso es lo que permite que el frontend distinga "esto
    ya no se puede" (409) de "esto está mal escrito" (422) sin adivinar por el texto
    del mensaje.

    Sin este handler, un error de dominio no recognized por DRF caería en el 500 de
    "Error interno del servidor", que es exactamente el mensaje equivocado para algo
    que el usuario puede corregir.

    Cubre dos bases de error, una por módulo:
      · `ErrorDominio`         → módulo de Seguridad.
      · `ErrorAbastecimiento`  → módulo de Abastecimiento e Importaciones.
    """
    if isinstance(exc, ErrorDominio):
        return Response(
            {"error": exc.mensaje, "codigo": type(exc).__name__},
            status=exc.codigo_http,
        )

    if isinstance(exc, ErrorAbastecimiento):
        return Response(
            {"error": exc.mensaje, "codigo": type(exc).__name__},
            status=exc.codigo_http,
        )

    if isinstance(exc, ErrorCatalogo):
        return Response(
            {"error": exc.mensaje, "codigo": type(exc).__name__},
            status=exc.codigo_http,
        )

    if isinstance(exc, ErrorInventario):
        return Response(
            {"error": exc.mensaje, "codigo": type(exc).__name__},
            status=exc.codigo_http,
        )

    if isinstance(exc, ErrorClientes):
        return Response(
            {"error": exc.mensaje, "codigo": type(exc).__name__},
            status=exc.codigo_http,
        )

    if isinstance(exc, ErrorPedidos):
        return Response(
            {"error": exc.mensaje, "codigo": type(exc).__name__},
            status=exc.codigo_http,
        )

    if isinstance(exc, ErrorReportes):
        return Response(
            {"error": exc.mensaje, "codigo": type(exc).__name__},
            status=exc.codigo_http,
        )

    if isinstance(exc, ErrorPronostico):
        return Response(
            {"error": exc.mensaje, "codigo": type(exc).__name__},
            status=exc.codigo_http,
        )

    # Delegar al handler estándar de DRF para el resto de excepciones
    respuesta = exception_handler(exc, context)

    if respuesta is None:
        import traceback
        traceback.print_exc()
        return Response(
            {"error": "Error interno del servidor."},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    return respuesta
