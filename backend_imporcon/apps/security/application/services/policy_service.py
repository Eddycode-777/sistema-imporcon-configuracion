"""Servicio de aplicacion para la politica de seguridad."""

from apps.security.application.dtos.audit_dto import RegistrarEventoDTO
from apps.security.application.dtos.policy_dto import ActualizarPoliticaDTO
from apps.security.application.interfaces import IRegistradorAuditoria, IRepositorioPolitica
from apps.security.domain.constants import ResultadoEvento, SeveridadEvento, TipoEvento
from apps.security.domain.entities import PoliticaSeguridadEntidad


class PoliticaSeguridadService:
    def __init__(self, repo_politica: IRepositorioPolitica,
                 auditoria: IRegistradorAuditoria):
        self._repo = repo_politica
        self._auditoria = auditoria

    def obtener(self):
        return self._repo.obtener()

    def actualizar(self, dto: ActualizarPoliticaDTO, ip_origen: str):
        actual = self._repo.obtener()
        if actual is None:
            return None
        campos = (
            "max_intentos_login", "duracion_bloqueo_min",
            "longitud_min_password", "vigencia_otp_min", "max_intentos_otp",
            "max_sesiones_activas", "tiempo_inactividad_min",
            "tiempo_expiracion_access_token", "tiempo_expiracion_refresh_token",
            "tiempo_expiracion_refresh_token_recordarme",
        )
        valores = {
            campo: getattr(dto, campo) if getattr(dto, campo) is not None
            else getattr(actual, campo)
            for campo in campos
        }
        guardada = self._repo.actualizar(PoliticaSeguridadEntidad(
            id_politica=actual.id_politica,
            **valores,
        ))
        self._auditoria.registrar(RegistrarEventoDTO(
            tipo_evento=TipoEvento.ACTUALIZACION_POLITICA,
            severidad=SeveridadEvento.ALTA,
            resultado=ResultadoEvento.EXITO,
            ip_origen=ip_origen,
            id_usuario=dto.actualizado_por_id,
            detalle="Politica de seguridad actualizada por un administrador.",
        ))
        return guardada
