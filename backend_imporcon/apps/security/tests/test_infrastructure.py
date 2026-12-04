from datetime import timedelta

from django.db import IntegrityError, transaction
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from apps.security.infrastructure.models import (
    ModeloOTPCodigo,
    ModeloPoliticaSeguridad,
    ModeloRol,
    ModeloTokenSesion,
    ModeloUsuario,
)
from apps.security.infrastructure.captcha_validator import ValidadorTurnstile
from apps.security.infrastructure.rate_limiter import LimitadorTasaCache
from apps.security.domain.exceptions import RateLimitExcedidoError


class ConfiguracionCaptchaTests(SimpleTestCase):
    @override_settings(TURNSTILE_BYPASS_DEV=False, TURNSTILE_SECRET_KEY="")
    def test_sin_clave_y_sin_bypass_rechaza_el_captcha(self):
        self.assertFalse(ValidadorTurnstile().validar("token", "127.0.0.1"))

    @override_settings(TURNSTILE_BYPASS_DEV=True, TURNSTILE_SECRET_KEY="")
    def test_bypass_explicito_permite_desarrollo_local(self):
        self.assertTrue(ValidadorTurnstile().validar("token", "127.0.0.1"))


class LimitadorTasaCacheTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.limitador = LimitadorTasaCache()

    def tearDown(self):
        cache.clear()

    def test_bloquea_cuando_se_supera_el_limite(self):
        self.limitador.verificar_y_registrar("login:127.0.0.1", 2, 60)
        self.limitador.verificar_y_registrar("login:127.0.0.1", 2, 60)

        with self.assertRaises(RateLimitExcedidoError):
            self.limitador.verificar_y_registrar("login:127.0.0.1", 2, 60)

    def test_resetear_permite_iniciar_una_nueva_ventana(self):
        self.limitador.verificar_y_registrar("login:127.0.0.1", 1, 60)
        self.limitador.resetear("login:127.0.0.1")

        self.limitador.verificar_y_registrar("login:127.0.0.1", 1, 60)


class RestriccionesSeguridadTests(TestCase):
    def setUp(self):
        self.rol, _ = ModeloRol.objects.get_or_create(
            nombre_rol="ADMINISTRADOR",
            defaults={"descripcion": "Administrador"},
        )
        self.usuario = ModeloUsuario.objects.create(
            username="usuario_restricciones",
            nombre_completo="Usuario de prueba",
            email="restricciones@example.com",
            id_rol=self.rol,
            estado_usuario="ACTIVO",
        )

    def test_solo_permite_un_otp_no_usado_por_usuario_y_tipo(self):
        expiracion = timezone.now() + timedelta(minutes=10)
        ModeloOTPCodigo.objects.create(
            id_usuario=self.usuario,
            codigo="111111",
            tipo="LOGIN",
            fecha_expiracion=expiracion,
        )

        with self.assertRaises(IntegrityError), transaction.atomic():
            ModeloOTPCodigo.objects.create(
                id_usuario=self.usuario,
                codigo="222222",
                tipo="LOGIN",
                fecha_expiracion=expiracion,
            )

    def test_politica_de_seguridad_es_fila_unica(self):
        ModeloPoliticaSeguridad.objects.get_or_create(id_politica=1)

        with self.assertRaises(IntegrityError), transaction.atomic():
            ModeloPoliticaSeguridad.objects.create(id_politica=2)

    def test_politica_rechaza_valores_no_positivos(self):
        politica, _ = ModeloPoliticaSeguridad.objects.get_or_create(id_politica=1)
        politica.max_sesiones_activas = 0

        with self.assertRaises(IntegrityError), transaction.atomic():
            politica.save(update_fields=["max_sesiones_activas"])

    def test_revocacion_de_sesion_conserva_motivo_fecha_y_actor(self):
        sesion = ModeloTokenSesion.objects.create(
            id_usuario=self.usuario,
            token_hash="a" * 64,
            ip_origen="127.0.0.1",
            fecha_expiracion=timezone.now() + timedelta(days=1),
            ultimo_uso=timezone.now(),
        )

        from apps.security.infrastructure.repositories import RepositorioTokenSesion
        RepositorioTokenSesion().revocar(
            sesion.id_token,
            motivo="PRUEBA",
            revocada_por_id=self.usuario.id_usuario,
        )

        sesion.refresh_from_db()
        self.assertEqual(sesion.estado_token, "REVOCADO")
        self.assertEqual(sesion.motivo_revocacion, "PRUEBA")
        self.assertEqual(sesion.revocada_por_id, self.usuario.id_usuario)
        self.assertIsNotNone(sesion.fecha_revocacion)
