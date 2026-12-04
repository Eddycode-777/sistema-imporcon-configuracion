from datetime import timedelta

import jwt
from django.conf import settings
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.catalog.application.services import CatalogoService
from apps.catalog.application.codigo_service import CodigoEtiquetaService
from apps.catalog.infrastructure.barcode_generator import GeneradorEtiquetasBarcode
from apps.catalog.infrastructure.repositories import (
    RepositorioCatalogo,
    RepositorioCodigos,
    RelojCatalogoDjango,
    UnitOfWorkCatalogoDjango,
)
from apps.security.infrastructure.models import ModeloRol, ModeloUsuario


class BaseCatalogoTest(TestCase):
    client_class = APIClient

    @classmethod
    def setUpTestData(cls):
        cls.rol_admin = ModeloRol.objects.create(
            nombre_rol="ADMINISTRADOR", descripcion="Administración"
        )
        cls.rol_encargado = ModeloRol.objects.create(
            nombre_rol="ENCARGADO", descripcion="Consulta"
        )
        cls.rol_auxiliar, _ = ModeloRol.objects.get_or_create(
            nombre_rol="AUXILIAR",
            defaults={"descripcion": "Operación"},
        )
        cls.admin = ModeloUsuario.objects.create(
            username="admin_catalogo",
            nombre_completo="Administradora Catálogo",
            email="admin.catalogo@test.local",
            email_verificado=True,
            id_rol=cls.rol_admin,
            estado_usuario="ACTIVO",
            usa_2fa=False,
        )
        cls.encargado = ModeloUsuario.objects.create(
            username="encargado_catalogo",
            nombre_completo="Encargado Catálogo",
            email="encargado.catalogo@test.local",
            email_verificado=True,
            id_rol=cls.rol_encargado,
            estado_usuario="ACTIVO",
            usa_2fa=False,
        )
        cls.auxiliar = ModeloUsuario.objects.create(
            username="auxiliar_catalogo",
            nombre_completo="Auxiliar Catálogo",
            email="auxiliar.catalogo@test.local",
            email_verificado=True,
            id_rol=cls.rol_auxiliar,
            estado_usuario="ACTIVO",
            usa_2fa=False,
        )

    def setUp(self):
        self.servicio = CatalogoService(
            RepositorioCatalogo(), UnitOfWorkCatalogoDjango()
        )
        self.servicio_codigos = CodigoEtiquetaService(
            RepositorioCatalogo(),
            RepositorioCodigos(RelojCatalogoDjango()),
            GeneradorEtiquetasBarcode(),
            UnitOfWorkCatalogoDjango(),
        )

    def auth(self, usuario=None):
        usuario = usuario or self.admin
        token = jwt.encode(
            {
                "id_usuario": usuario.pk,
                "username": usuario.username,
                "nombre_rol": usuario.id_rol.nombre_rol,
                "tipo": "access",
                "exp": timezone.now() + timedelta(hours=1),
            },
            settings.JWT_SECRET_KEY,
            algorithm="HS256",
        )
        return {"HTTP_AUTHORIZATION": f"Bearer {token}"}
