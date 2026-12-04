"""
Base común de las pruebas del módulo de Abastecimiento.

Centraliza lo que TODAS las pruebas necesitan hacer igual: crear un usuario real (el
historial de cambios tiene `PROTECT` contra el usuario, así que no se puede usar un id
inventado) y armar un token JWT para las pruebas de API.

Se separa en su propio módulo porque los usuarios y los tokens son andamiaje, no
prueba: mezclados en cada archivo se repiten veinte veces y taparían lo que cada
prueba está comprobando.
"""

from datetime import timedelta

import jwt
from django.conf import settings
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.security.infrastructure.models import ModeloRol, ModeloUsuario
from apps.supply.infrastructure.servicios_infraestructura import RelojFijo


class BaseSupplyTest(TestCase):
    """
    Andamiaje común: usuario real y token JWT.

    `client_class` es `APIClient` y no el `Client` de Django, y no es cosmético:
    `Client.post(path, data, content_type=MULTIPART)` ignora `format="json"` y manda
    un `multipart/form-data`. Con un payload anidado —los precios del paso a gestión son
    una lista dentro de un diccionario— Django stringifica el dict entero y el serializer
    responde "Este campo es requerido" sobre un JSON que nunca llegó a existir. Lo que
    falló en las primeras pruebas de esta suite fue exactamente eso.
    """

    client_class = APIClient

    @classmethod
    def setUpTestData(cls):
        cls.rol = ModeloRol.objects.create(
            nombre_rol="ADMINISTRADOR",
            descripcion="Rol de prueba",
        )
        cls.usuario = ModeloUsuario.objects.create(
            username="duena_prueba",
            nombre_completo="Dueña de Prueba",
            email="duena@prueba.test",
            email_verificado=True,
            id_rol=cls.rol,
            estado_usuario="ACTIVO",
            usa_2fa=False,
        )
        cls.otro_usuario = ModeloUsuario.objects.create(
            username="encargado_prueba",
            nombre_completo="Encargado de Prueba",
            email="encargado@prueba.test",
            email_verificado=True,
            id_rol=cls.rol,
            estado_usuario="ACTIVO",
            usa_2fa=False,
        )

    def _token(self, usuario=None) -> str:
        """
        Minta un access token con la misma forma que produce el módulo de Seguridad.

        Se usa `settings.JWT_SECRET_KEY` y HS256 porque es exactamente lo que hace
        `apps.security.presentation.permissions._obtener_payload`. Si el módulo de
        Seguridad cambiara de algoritmo, estas pruebas fallarían con 403 en todas las
        peticiones, que es la señal correcta.
        """
        usuario = usuario or self.usuario
        payload = {
            "id_usuario": usuario.id_usuario,
            "username": usuario.username,
            "nombre_rol": self.rol.nombre_rol if usuario is self.otro_usuario else "ADMINISTRADOR",
            "tipo": "access",
            "exp": timezone.now() + timedelta(hours=1),
        }
        return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm="HS256")

    def _auth(self, usuario=None) -> dict:
        """Cabecera `Authorization` lista para el cliente de DRF."""
        return {"HTTP_AUTHORIZATION": "Bearer %s" % self._token(usuario)}

    @property
    def _cabecera_admin(self) -> dict:
        """Atajo de `_auth()` para las pruebas que no necesitan cambiar de usuario."""
        return self._auth()

    def _reloj_en(self, momento):
        """
        Devuelve un reloj fijo.

        La ventana de 48 horas es la regla más sensible del módulo y no se puede
        probar con el reloj real sin esperar dos días. Con un reloj inyectado, "a las 47
        horas la ventana sigue abierta y a las 49 ya no" es una aserción normal.
        """
        return RelojFijo(momento)


class BaseSupplyConServiciosTest(BaseSupplyTest):
    """Además de lo de `BaseSupplyTest`, construye los servicios con un reloj fijo."""

    def setUp(self):
        super().setUp()
        # El instante base: antes de crear nada, para que las fechas que se guarden
        # sean deterministas.
        self.ahora = timezone.now().replace(microsecond=0)
        self.reloj = self._reloj_en(self.ahora)

    def _servicio_pedido(self, reloj=None, pdf=None):
        from apps.supply.application.services.pedido_service import PedidoService
        from apps.supply.infrastructure.repositories import (
            RepositorioAgenteCompra,
            RepositorioConsultaPrecioReferencia,
            RepositorioDocumentoPedido,
            RepositorioHistorialPedido,
            RepositorioPedido,
            RepositorioProveedor,
            RepositorioSolicitudCotizacion,
        )
        from apps.supply.infrastructure.servicios_infraestructura import (
            GeneradorPdfPedido,
            UnitOfWorkDjango,
        )

        return PedidoService(
            repo_pedido=RepositorioPedido(),
            repo_proveedor=RepositorioProveedor(),
            repo_agente=RepositorioAgenteCompra(),
            repo_consulta_referencia=RepositorioConsultaPrecioReferencia(),
            repo_cotizacion=RepositorioSolicitudCotizacion(),
            repo_documentos=RepositorioDocumentoPedido(),
            repo_historial=RepositorioHistorialPedido(),
            generador_pdf=pdf or GeneradorPdfPedido(),
            reloj=reloj or self.reloj,
            uow=UnitOfWorkDjango(),
        )

    def _servicio_cotizacion(self, reloj=None):
        from apps.supply.application.services.cotizacion_service import CotizacionService
        from apps.supply.infrastructure.repositories import (
            RepositorioEnvioCotizacion,
            RepositorioConfirmacionCotizacion,
            RepositorioHistorialPedido,
            RepositorioPedido,
            RepositorioSolicitudCotizacion,
        )
        from apps.supply.infrastructure.servicios_infraestructura import (
            GeneradorToken,
            UnitOfWorkDjango,
        )
        from apps.supply.infrastructure.exportacion_confirmacion import GeneradorPdfConfirmacion

        return CotizacionService(
            repo_pedido=RepositorioPedido(),
            repo_cotizacion=RepositorioSolicitudCotizacion(),
            repo_envio=RepositorioEnvioCotizacion(),
            repo_historial=RepositorioHistorialPedido(),
            generador_token=GeneradorToken(),
            reloj=reloj or self.reloj,
            uow=UnitOfWorkDjango(),
            repo_confirmacion=RepositorioConfirmacionCotizacion(),
            generador_pdf_confirmacion=GeneradorPdfConfirmacion(),
        )

    # ─── Atajos de escenario ───
    #
    # Montar el escenario completo en cada prueba distracting de lo que se prueba.
    # Estos helpers lo dejan en dos líneas.

    def _agente(self, nombre="Agente China"):
        from apps.supply.application.dtos.pedido_dto import CrearAgenteCompraDTO
        return self._servicio_pedido().registrar_agente(
            nombre=CrearAgenteCompraDTO(nombre=nombre).nombre,
            empresa="Cargill Enterprise",
            telefono_wechat="+8613800138000",
            email="agente@china.test",
        )

    def _proveedor(self, codigo="TIENDA-001", agente_compra_id=None):
        from apps.supply.application.dtos.pedido_dto import CrearProveedorDTO
        return self._servicio_pedido().registrar_proveedor(
            CrearProveedorDTO(
                codigo_tienda=codigo,
                nombre="Tienda %s" % codigo,
                telefono="+8613900139000",
                linea_producto="decoracion",
                agente_compra_id=agente_compra_id,
            )
        )
