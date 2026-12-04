"""Hash de contraseñas con Argon2 (argon2-cffi)."""

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError, InvalidHashError
from apps.security.application.interfaces import IHasheadorContrasena
from apps.security.domain.constants import AlgoritmoHash


class HasheadorArgon2(IHasheadorContrasena):
    """
    Implementa hashing de contraseñas con Argon2id.
    Argon2 es más resistente a ataques por GPU que PBKDF2.
    """

    def __init__(self):
        self._ph = PasswordHasher(
            time_cost=2,       # Iteraciones
            memory_cost=65536, # 64 MB de memoria
            parallelism=2,     # Hilos paralelos
        )

    def hashear(self, contrasena_plana: str) -> str:
        """Genera el hash Argon2 de la contraseña."""
        return self._ph.hash(contrasena_plana)

    def verificar(self, contrasena_plana: str, hash_almacenado: str) -> bool:
        """Verifica si la contraseña coincide con el hash almacenado."""
        if not hash_almacenado:
            return False
        try:
            return self._ph.verify(hash_almacenado, contrasena_plana)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False

    def obtener_algoritmo(self) -> str:
        return AlgoritmoHash.ARGON2.value
