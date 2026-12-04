"""Comando seguro para crear administradores sin exponerlo en la API."""

from getpass import getpass

from django.core.management.base import BaseCommand, CommandError

from apps.security.application.services.admin_provisioning_service import AprovisionarAdministradorService
from apps.security.infrastructure.audit_logger import RegistradorAuditoriaDual
from apps.security.infrastructure.password_hasher import HasheadorArgon2
from apps.security.infrastructure.repositories import (
    RepositorioCredencial, RepositorioHistorialPassword, RepositorioRol,
    RepositorioUsuario,
)
from apps.security.infrastructure.unit_of_work import UnidadTrabajoDjango


class Command(BaseCommand):
    help = "Crea un Administrador de forma interactiva y auditable."

    def add_arguments(self, parser):
        parser.add_argument("--username")
        parser.add_argument("--nombre")
        parser.add_argument("--email")

    def handle(self, *args, **options):
        username = options["username"] or input("Username: ").strip()
        nombre = options["nombre"] or input("Nombre completo: ").strip()
        email = options["email"] or input("Correo electronico: ").strip()
        contrasena = getpass("Contrasena: ")
        confirmacion = getpass("Confirmar contrasena: ")
        if contrasena != confirmacion:
            raise CommandError("Las contrasenas no coinciden.")

        servicio = AprovisionarAdministradorService(
            RepositorioUsuario(), RepositorioCredencial(),
            RepositorioHistorialPassword(), RepositorioRol(), HasheadorArgon2(),
            RegistradorAuditoriaDual(), UnidadTrabajoDjango(),
        )
        try:
            usuario = servicio.ejecutar(username, nombre, email, contrasena)
        except Exception as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(
            f"Administrador '{usuario.username}' creado correctamente."
        ))
