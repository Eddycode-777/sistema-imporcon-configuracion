from django.test import SimpleTestCase

from apps.security.domain.secret_hash import hashear_secreto, secreto_coincide


class HashSecretoTests(SimpleTestCase):
    def test_no_conserva_el_otp_en_texto_reutilizable(self):
        huella = hashear_secreto("123456")

        self.assertNotEqual(huella, "123456")
        self.assertEqual(len(huella), 64)
        self.assertTrue(secreto_coincide("123456", huella))
        self.assertFalse(secreto_coincide("654321", huella))
