import jwt
from unittest.mock import Mock, patch

from django.conf import settings
from django.test import SimpleTestCase
from rest_framework.test import APIRequestFactory

from apps.security.presentation.permissions import EstaAutenticado
from apps.security.presentation.views import _validar_acceso_usuario
from apps.security.presentation.views import LoginView
from apps.security.application.dtos.auth_dto import IniciarSesionFase1ResponseDTO
from apps.security.domain.exceptions import PermisoDenegadoError


class PermisosJWTTests(SimpleTestCase):
    def setUp(self):
        self.factory = APIRequestFactory()

    def test_autorizacion_acepta_access_token(self):
        token = jwt.encode(
            {"id_usuario": 1, "tipo": "access"},
            settings.JWT_SECRET_KEY,
            algorithm="HS256",
        )
        request = self.factory.get("/", HTTP_AUTHORIZATION=f"Bearer {token}")

        self.assertTrue(EstaAutenticado().has_permission(request, None))

    def test_autorizacion_rechaza_refresh_token(self):
        token = jwt.encode(
            {"id_usuario": 1, "tipo": "refresh"},
            settings.JWT_SECRET_KEY,
            algorithm="HS256",
        )
        request = self.factory.get("/", HTTP_AUTHORIZATION=f"Bearer {token}")

        self.assertFalse(EstaAutenticado().has_permission(request, None))

    def test_usuario_no_puede_acceder_al_perfil_ajeno(self):
        with self.assertRaises(PermisoDenegadoError):
            _validar_acceso_usuario(
                {"id_usuario": 1, "nombre_rol": "ENCARGADO"},
                2,
            )

    def test_administrador_puede_acceder_a_otro_perfil(self):
        _validar_acceso_usuario(
            {"id_usuario": 1, "nombre_rol": "ADMINISTRADOR"},
            2,
        )

    @patch("apps.security.presentation.views._crear_auth_service")
    def test_login_directo_no_expone_refresh_token_en_json(self, crear_servicio):
        servicio = Mock()
        servicio.iniciar_sesion.return_value = IniciarSesionFase1ResponseDTO(
            requiere_otp=False,
            id_usuario=1,
            username="usuario",
            nombre_completo="Usuario",
            nombre_rol="ADMINISTRADOR",
            access_token="access",
            refresh_token="refresh-secreto",
            access_token_expiry_segundos=900,
            refresh_token_expiry_segundos=604800,
            requiere_cambio_password=False,
        )
        crear_servicio.return_value = servicio
        request = self.factory.post(
            "/api/security/auth/login/",
            {
                "username": "usuario",
                "contrasena": "clave",
                "captcha_token": "captcha",
            },
            format="json",
        )

        response = LoginView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("refresh_token", response.data)
        self.assertEqual(response.cookies["refresh_token"].value, "refresh-secreto")
