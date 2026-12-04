from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

from django.test import SimpleTestCase

from apps.security.application.dtos.auth_dto import LoginRequestDTO, RefrescarTokenDTO
from apps.security.application.dtos.session_dto import RevocarSesionDTO
from apps.security.application.dtos.role_dto import AsignarPermisoDTO
from apps.security.application.dtos.user_dto import (
    ActualizarUsuarioDTO,
    ConfirmarCambioEmailDTO,
)
from apps.security.application.services.auth_service import AutenticacionService
from apps.security.application.services.session_service import SesionService
from apps.security.application.services.role_service import RolService
from apps.security.application.services.user_service import UsuarioService
from apps.security.domain.constants import EstadoToken, EstadoUsuario, NombreRol
from apps.security.domain.exceptions import (
    CuentaBloqueadaError,
    OTPInvalidoError,
    PermisoDenegadoError,
    TokenInvalidoError,
)


def crear_auth_service(**reemplazos):
    dependencias = {
        "repo_usuario": Mock(),
        "repo_credencial": Mock(),
        "repo_otp": Mock(),
        "repo_token": Mock(),
        "repo_historial": Mock(),
        "repo_politica": Mock(),
        "hasheador": Mock(),
        "generador_jwt": Mock(),
        "generador_otp": Mock(),
        "enviador_email": Mock(),
        "registrador_auditoria": Mock(),
        "validador_captcha": Mock(),
        "limitador_tasa": Mock(),
    }
    dependencias.update(reemplazos)
    return AutenticacionService(**dependencias), dependencias


class AutenticacionServiceTests(SimpleTestCase):
    def test_access_token_identifica_la_sesion_registrada(self):
        servicio, deps = crear_auth_service()
        deps["repo_politica"].obtener.return_value = SimpleNamespace(
            max_intentos_login=5,
            duracion_bloqueo_min=30,
            max_sesiones_activas=3,
            tiempo_expiracion_access_token=15,
            tiempo_expiracion_refresh_token=7,
            tiempo_expiracion_refresh_token_recordarme=30,
        )
        deps["validador_captcha"].validar.return_value = True
        deps["repo_usuario"].obtener_por_username.return_value = SimpleNamespace(
            id_usuario=7,
            username="operador",
            nombre_completo="Operador",
            id_rol=2,
            nombre_rol=NombreRol.ENCARGADO,
            estado_usuario=EstadoUsuario.ACTIVO,
            usa_2fa=False,
        )
        deps["repo_credencial"].obtener_por_usuario.return_value = SimpleNamespace(
            password_hash="hash",
            bloqueado_hasta=None,
            requiere_cambio_password=False,
        )
        deps["hasheador"].verificar.return_value = True
        deps["repo_token"].contar_activas_por_usuario.return_value = 0
        deps["repo_token"].crear.return_value = SimpleNamespace(id_token=77)
        deps["generador_jwt"].generar_refresh_token.return_value = "refresh"
        deps["generador_jwt"].generar_access_token.return_value = "access"
        deps["generador_jwt"].obtener_expiracion_access.return_value = 900
        deps["generador_jwt"].obtener_expiracion_refresh.return_value = 604800

        servicio.iniciar_sesion(
            LoginRequestDTO("operador", "clave", "captcha"),
            "127.0.0.1",
        )

        payload = deps["generador_jwt"].generar_access_token.call_args.args[0]
        self.assertEqual(payload["sid"], 77)

    def test_login_rechaza_usuario_bloqueado(self):
        servicio, deps = crear_auth_service()
        deps["repo_politica"].obtener.return_value = SimpleNamespace(
            max_intentos_login=5,
            duracion_bloqueo_min=30,
        )
        deps["validador_captcha"].validar.return_value = True
        deps["repo_usuario"].obtener_por_username.return_value = SimpleNamespace(
            id_usuario=7,
            estado_usuario=EstadoUsuario.BLOQUEADO,
        )

        with self.assertRaises(CuentaBloqueadaError):
            servicio.iniciar_sesion(
                LoginRequestDTO("bloqueado", "clave", "captcha"),
                "127.0.0.1",
            )

    def test_refresh_rechaza_un_access_token(self):
        servicio, deps = crear_auth_service()
        deps["repo_politica"].obtener.return_value = SimpleNamespace(
            tiempo_inactividad_min=60,
        )
        deps["generador_jwt"].validar_token.return_value = {
            "tipo": "access",
            "id_usuario": 1,
        }

        with self.assertRaises(TokenInvalidoError):
            servicio.refrescar_token(RefrescarTokenDTO("token-access"), "127.0.0.1")

    def test_control_de_sesiones_revoca_hasta_dejar_un_cupo(self):
        servicio, deps = crear_auth_service()
        deps["repo_token"].contar_activas_por_usuario.side_effect = [4, 3, 2]
        deps["repo_token"].obtener_sesion_mas_antigua.side_effect = [
            SimpleNamespace(id_token=10),
            SimpleNamespace(id_token=11),
        ]

        servicio._asegurar_cupo_sesion(1, 3)

        self.assertEqual(
            [llamada.args[0] for llamada in deps["repo_token"].revocar.call_args_list],
            [10, 11],
        )


class SesionServiceTests(SimpleTestCase):
    def test_identifica_la_sesion_actual(self):
        ahora = datetime.now(timezone.utc)
        repo_token = Mock()
        repo_token.listar_activos_por_usuario.return_value = [SimpleNamespace(
            id_token=15,
            ip_origen="127.0.0.1",
            user_agent="Navegador",
            fecha_creacion=ahora,
            fecha_expiracion=ahora,
            ultimo_uso=ahora,
            estado_token=EstadoToken.ACTIVO,
        )]
        servicio = SesionService(repo_token, Mock(), Mock(), Mock())

        sesiones = servicio.listar_sesiones_activas(1, id_sesion_actual=15)

        self.assertTrue(sesiones[0].es_sesion_actual)

    def test_no_permite_revocar_la_sesion_actual(self):
        repo_token = Mock()
        repo_token.obtener_por_id.return_value = SimpleNamespace(
            id_token=9,
            id_usuario=1,
        )
        servicio = SesionService(repo_token, Mock(), Mock(), Mock())

        with self.assertRaises(PermisoDenegadoError):
            servicio.revocar_sesion(
                RevocarSesionDTO(
                    id_token=9,
                    revocado_por_id=1,
                    id_sesion_actual=9,
                ),
                "127.0.0.1",
            )

        repo_token.revocar.assert_not_called()

    def test_no_permite_revocar_sesion_de_otro_usuario(self):
        repo_token = Mock()
        repo_token.obtener_por_id.return_value = SimpleNamespace(
            id_token=9,
            id_usuario=99,
        )
        servicio = SesionService(repo_token, Mock(), Mock(), Mock())

        with self.assertRaises(PermisoDenegadoError):
            servicio.revocar_sesion(
                RevocarSesionDTO(id_token=9, revocado_por_id=1),
                "127.0.0.1",
            )

        repo_token.revocar.assert_not_called()


class UsuarioServiceTests(SimpleTestCase):
    def crear_servicio(self, repo_usuario=None, repo_otp=None):
        return UsuarioService(
            repo_usuario=repo_usuario or Mock(),
            repo_credencial=Mock(),
            repo_otp=repo_otp or Mock(),
            repo_token=Mock(),
            repo_historial=Mock(),
            repo_politica=Mock(),
            repo_rol=Mock(),
            hasheador=Mock(),
            generador_token=Mock(),
            generador_otp=Mock(),
            enviador_email=Mock(),
            registrador_auditoria=Mock(),
            limitador_tasa=Mock(),
            unidad_trabajo=MagicMock(),
        )

    def test_otp_de_cambio_email_no_sirve_para_otro_correo(self):
        repo_otp = Mock()
        repo_otp.obtener_activo.return_value = SimpleNamespace(
            usado=False,
            contexto_hash="hash-de-otro-correo",
        )
        servicio = self.crear_servicio(repo_otp=repo_otp)

        with self.assertRaises(OTPInvalidoError):
            servicio.confirmar_cambio_email(
                ConfirmarCambioEmailDTO(
                    id_usuario=1,
                    nuevo_email="nuevo@example.com",
                    codigo_otp="123456",
                ),
                "127.0.0.1",
            )

    def test_no_permite_quitar_el_rol_al_ultimo_admin_activo(self):
        repo_usuario = Mock()
        admin = SimpleNamespace(
            id_usuario=1,
            id_rol=1,
            nombre_rol=NombreRol.ADMINISTRADOR,
            estado_usuario=EstadoUsuario.ACTIVO,
        )
        repo_usuario.obtener_por_id.return_value = admin
        repo_usuario.listar.return_value = [admin]
        servicio = self.crear_servicio(repo_usuario=repo_usuario)

        with self.assertRaises(PermisoDenegadoError):
            servicio.actualizar_usuario(
                ActualizarUsuarioDTO(
                    id_usuario=1,
                    nombre_completo=None,
                    id_rol=2,
                    editado_por_id=1,
                ),
                "127.0.0.1",
            )

        repo_usuario.actualizar.assert_not_called()

    def test_no_permite_convertir_un_usuario_en_administrador(self):
        repo_usuario = Mock()
        objetivo = SimpleNamespace(
            id_usuario=2,
            id_rol=2,
            nombre_rol=NombreRol.ENCARGADO,
        )
        actor = SimpleNamespace(
            id_usuario=1,
            nombre_rol=NombreRol.ADMINISTRADOR,
            estado_usuario=EstadoUsuario.ACTIVO,
        )
        repo_usuario.obtener_por_id.side_effect = [objetivo, actor]
        servicio = self.crear_servicio(repo_usuario=repo_usuario)
        servicio._repo_rol.obtener_por_id.return_value = SimpleNamespace(
            nombre_rol=NombreRol.ADMINISTRADOR,
        )

        with self.assertRaises(PermisoDenegadoError):
            servicio.actualizar_usuario(
                ActualizarUsuarioDTO(
                    id_usuario=2,
                    nombre_completo=None,
                    id_rol=1,
                    editado_por_id=1,
                ),
                "127.0.0.1",
            )

        repo_usuario.actualizar.assert_not_called()

    def test_usuario_no_puede_editar_el_perfil_de_otro(self):
        repo_usuario = Mock()
        objetivo = SimpleNamespace(
            id_usuario=2,
            nombre_rol=NombreRol.AUXILIAR,
        )
        actor = SimpleNamespace(
            id_usuario=3,
            nombre_rol=NombreRol.ENCARGADO,
            estado_usuario=EstadoUsuario.ACTIVO,
        )
        repo_usuario.obtener_por_id.side_effect = [objetivo, actor]
        servicio = self.crear_servicio(repo_usuario=repo_usuario)

        with self.assertRaises(PermisoDenegadoError):
            servicio.actualizar_usuario(
                ActualizarUsuarioDTO(
                    id_usuario=2,
                    nombre_completo="Perfil ajeno",
                    editado_por_id=3,
                ),
                "127.0.0.1",
            )

        repo_usuario.actualizar.assert_not_called()


class RolServiceTests(SimpleTestCase):
    def test_asignacion_de_permiso_genera_evento_estructurado_y_estricto(self):
        repo_permiso = Mock()
        auditoria = Mock()
        servicio = RolService(Mock(), repo_permiso, auditoria, MagicMock())

        servicio.asignar_permiso(AsignarPermisoDTO(2, 7, 1), "127.0.0.1")

        repo_permiso.asignar_a_rol.assert_called_once_with(2, 7)
        evento = auditoria.registrar.call_args.args[0]
        self.assertEqual(evento.tipo_evento.value, "MODIFICACION_PERMISOS")
        self.assertEqual(evento.objeto_id, "2")
        self.assertEqual(evento.cambios, {"permiso_agregado": 7})
        self.assertTrue(evento.exigir_persistencia)
