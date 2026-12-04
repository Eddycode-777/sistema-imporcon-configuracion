"""
Validadores del dominio de seguridad.

Lógica de validación pura de Python, sin dependencia de Django ni DRF.
Estos validadores son invocados desde la capa Application (servicios)
antes de persistir cualquier dato.

Principio SOLID aplicado:
    - Single Responsibility: cada clase valida un único aspecto del dominio.
    - Open/Closed: se pueden agregar nuevas reglas creando nuevas clases,
      sin modificar las existentes.
"""

import re
from .exceptions import (
    ContrasenaDebilError,
    ContrasenaReutilizadaError,
)


class ValidadorEmail:
    """
    Valida y normaliza direcciones de correo electrónico.
    La normalización (minúsculas, sin espacios) evita cuentas duplicadas
    por variaciones de mayúsculas o espacios accidentales.
    """

    # Expresión regular básica para formato de email
    _PATRON_EMAIL = re.compile(r'^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$')

    @staticmethod
    def normalizar(email: str) -> str:
        """
        Convierte el email a minúsculas y elimina espacios en blanco.
        Debe llamarse antes de guardar o comparar cualquier email.
        """
        return email.strip().lower()

    @staticmethod
    def es_valido(email: str) -> bool:
        """Retorna True si el email tiene un formato válido."""
        email_normalizado = ValidadorEmail.normalizar(email)
        return bool(ValidadorEmail._PATRON_EMAIL.match(email_normalizado))

    @classmethod
    def validar(cls, email: str) -> str:
        """
        Valida y normaliza el email.
        Retorna el email normalizado si es válido.
        Lanza ValueError si el formato es incorrecto.
        """
        email_normalizado = cls.normalizar(email)
        if not cls.es_valido(email_normalizado):
            raise ValueError(f"El correo electrónico '{email}' no tiene un formato válido.")
        return email_normalizado


class ValidadorUsername:
    """
    Valida el nombre de usuario.
    El username es asignado por el Administrador y no es editable por el usuario.
    """

    LONGITUD_MIN = 3
    LONGITUD_MAX = 50
    # Solo permite letras, números, guiones y guiones bajos
    _PATRON_USERNAME = re.compile(r'^[a-zA-Z0-9_\-]+$')

    @classmethod
    def validar(cls, username: str) -> str:
        """
        Valida el username y retorna la versión normalizada (sin espacios).
        Lanza ValueError si no cumple las reglas.
        """
        username = username.strip()

        if len(username) < cls.LONGITUD_MIN:
            raise ValueError(
                f"El username debe tener al menos {cls.LONGITUD_MIN} caracteres."
            )
        if len(username) > cls.LONGITUD_MAX:
            raise ValueError(
                f"El username no puede superar los {cls.LONGITUD_MAX} caracteres."
            )
        if not cls._PATRON_USERNAME.match(username):
            raise ValueError(
                "El username solo puede contener letras, números, guiones y guiones bajos."
            )
        return username


class ValidadorContrasena:
    """
    Valida que una contraseña cumpla los requisitos de complejidad del negocio.
    La longitud mínima se toma de la política de seguridad configurable.
    """

    LONGITUD_MIN_DEFECTO = 8

    @staticmethod
    def validar(
        contrasena: str,
        username: str = "",
        email: str = "",
        longitud_min: int = LONGITUD_MIN_DEFECTO,
        historial_hashes: list = None,
        verificador_hash=None,
    ) -> None:
        """
        Valida la contraseña contra todas las reglas de complejidad.

        Args:
            contrasena: La contraseña en texto plano a validar.
            username: Username del usuario (para detectar similitud).
            email: Email del usuario (para detectar similitud).
            longitud_min: Longitud mínima requerida (viene de PoliticaSeguridad).
            historial_hashes: Lista de hashes previos para detectar reutilización.
            verificador_hash: Callable que toma (contrasena, hash) y retorna bool.

        Raises:
            ContrasenaDebilError: Si la contraseña no cumple algún requisito.
            ContrasenaReutilizadaError: Si la contraseña fue usada recientemente.
        """
        # 1. Longitud mínima
        if len(contrasena) < longitud_min:
            raise ContrasenaDebilError(
                f"La contraseña debe tener al menos {longitud_min} caracteres."
            )

        # 2. No solo numérica
        if contrasena.isdigit():
            raise ContrasenaDebilError(
                "La contraseña no puede ser completamente numérica."
            )

        # 3. No demasiado similar al username
        if username and username.lower() in contrasena.lower():
            raise ContrasenaDebilError(
                "La contraseña no puede contener tu nombre de usuario."
            )

        # 4. No demasiado similar al email (parte local del correo)
        if email:
            parte_local_email = email.split("@")[0].lower()
            if parte_local_email and parte_local_email in contrasena.lower():
                raise ContrasenaDebilError(
                    "La contraseña no puede contener partes de tu correo electrónico."
                )

        # 5. No reutilización de contraseñas recientes
        if historial_hashes and verificador_hash:
            for hash_previo in historial_hashes:
                if verificador_hash(contrasena, hash_previo):
                    raise ContrasenaReutilizadaError()

    @staticmethod
    def es_fuerte(contrasena: str) -> bool:
        """
        Evaluación rápida de fortaleza (uso opcional en la UI).
        Retorna True si tiene mayúsculas, minúsculas, dígitos y caracteres especiales.
        """
        tiene_mayuscula = any(c.isupper() for c in contrasena)
        tiene_minuscula = any(c.islower() for c in contrasena)
        tiene_digito = any(c.isdigit() for c in contrasena)
        tiene_especial = any(not c.isalnum() for c in contrasena)
        return all([tiene_mayuscula, tiene_minuscula, tiene_digito, tiene_especial])
