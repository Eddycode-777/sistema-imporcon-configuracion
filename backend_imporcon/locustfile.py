"""Carga de lectura para el staging de IMPORCON.

Requiere LOCUST_ACCESS_TOKEN o un usuario sin 2FA mediante
LOCUST_USERNAME/LOCUST_PASSWORD. No ejecuta operaciones de escritura.
"""

import os

from locust import HttpUser, between, task
from locust.exception import StopUser


class UsuarioConsultaImporcon(HttpUser):
    wait_time = between(1, 3)

    def on_start(self):
        token = os.getenv("LOCUST_ACCESS_TOKEN", "").strip()
        if not token:
            username = os.getenv("LOCUST_USERNAME", "").strip()
            password = os.getenv("LOCUST_PASSWORD", "").strip()
            if not username or not password:
                raise StopUser(
                    "Define LOCUST_ACCESS_TOKEN o LOCUST_USERNAME/LOCUST_PASSWORD."
                )

            with self.client.post(
                "/api/security/auth/login/",
                json={
                    "username": username,
                    "contrasena": password,
                    "captcha_token": "locust-staging",
                    "recordarme": False,
                },
                name="POST /api/security/auth/login/",
                catch_response=True,
            ) as response:
                if response.status_code != 200:
                    response.failure(f"Login rechazado: HTTP {response.status_code}")
                    raise StopUser()
                datos = response.json()
                if datos.get("requiere_otp"):
                    response.failure("El usuario de carga requiere OTP.")
                    raise StopUser()
                token = datos.get("access_token", "")
                if not token:
                    response.failure("La respuesta no contiene access_token.")
                    raise StopUser()

        self.client.headers.update({"Authorization": f"Bearer {token}"})

    def _consultar(self, ruta: str, nombre: str):
        with self.client.get(ruta, name=nombre, catch_response=True) as response:
            if response.status_code != 200:
                response.failure(f"HTTP {response.status_code}")

    @task(4)
    def consultar_productos(self):
        self._consultar(
            "/api/catalog/productos/?pagina=1&tamano=20",
            "GET /api/catalog/productos/",
        )

    @task(4)
    def consultar_inventario(self):
        self._consultar(
            "/api/inventory/productos/?pagina=1&tamano=20",
            "GET /api/inventory/productos/",
        )

    @task(2)
    def consultar_notificaciones(self):
        self._consultar(
            "/api/notifications/?pagina=1&tamano=20",
            "GET /api/notifications/",
        )

    @task(1)
    def comprobar_salud(self):
        self._consultar("/health/", "GET /health/")
