"""
Rate limiting basado en caché de Django.
Controla el número de solicitudes en puntos críticos: login, OTP, recuperación.
"""

from django.core.cache import cache
from apps.security.application.interfaces import ILimitadorTasa
from apps.security.domain.exceptions import RateLimitExcedidoError


class LimitadorTasaCache(ILimitadorTasa):
    """
    Implementa rate limiting usando la caché de Django (memoria en desarrollo,
    Redis u otro backend en producción).
    Prefijo de clave: 'rl:' para evitar colisiones con otras claves en caché.
    """

    _PREFIJO = "rl:"

    def verificar_y_registrar(self, clave: str, limite: int, ventana_segundos: int) -> None:
        """
        Verifica si el número de solicitudes para la clave dada superó el límite.
        Si no superó, registra la solicitud actual.
        Lanza RateLimitExcedidoError si se excedió.
        """
        clave_cache = f"{self._PREFIJO}{clave}"
        conteo = cache.get(clave_cache, 0)

        if conteo >= limite:
            raise RateLimitExcedidoError(
                f"Límite de {limite} solicitudes superado. Intenta más tarde."
            )

        # Incrementar contador
        if conteo == 0:
            # Primera solicitud en la ventana: crear con TTL
            cache.set(clave_cache, 1, timeout=ventana_segundos)
        else:
            # Incrementar manteniendo el TTL existente
            cache.set(clave_cache, conteo + 1, timeout=ventana_segundos)

    def resetear(self, clave: str) -> None:
        """Elimina el contador de la clave (ej. tras un login exitoso)."""
        cache.delete(f"{self._PREFIJO}{clave}")
