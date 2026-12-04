"""Funciones puras para proteger desafíos de un solo uso."""

import hashlib
import hmac


def hashear_secreto(valor: str) -> str:
    """Retorna una huella estable sin conservar el secreto reutilizable."""
    return hashlib.sha256(valor.encode("utf-8")).hexdigest()


def secreto_coincide(valor: str, huella: str) -> bool:
    """Compara en tiempo constante el valor recibido con la huella almacenada."""
    return hmac.compare_digest(hashear_secreto(valor), huella)
