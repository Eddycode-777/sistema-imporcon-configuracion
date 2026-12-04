"""Servicio de auditoría. Solo lectura — el registro lo hace IRegistradorAuditoria."""

from apps.security.application.interfaces import IRepositorioAuditoria
from apps.security.application.dtos.audit_dto import (
    FiltroAuditoriaDTO, EventoAuditoriaDTO, ListaAuditoriaResponseDTO,
)


class AuditoriaService:
    """
    Servicio de consulta de auditoría.
    Solo el Administrador puede acceder a estos endpoints.
    El registro de eventos lo realiza IRegistradorAuditoria directamente
    desde cada servicio — este servicio solo expone la consulta.
    """

    def __init__(self, repo_auditoria: IRepositorioAuditoria):
        self._repo_auditoria = repo_auditoria

    def listar_eventos(self, filtro: FiltroAuditoriaDTO) -> ListaAuditoriaResponseDTO:
        """Retorna eventos de auditoría aplicando los filtros dados."""
        filtros_dict = {
            k: v for k, v in {
                "id_usuario": filtro.id_usuario,
                "tipo_evento": filtro.tipo_evento,
                "severidad": filtro.severidad,
                "resultado": filtro.resultado,
                "fecha_desde": filtro.fecha_desde,
                "fecha_hasta": filtro.fecha_hasta,
                "ip_origen": filtro.ip_origen,
                "modulo": filtro.modulo,
                "tipo_objeto": filtro.tipo_objeto,
                "objeto_id": filtro.objeto_id,
                "pagina": filtro.pagina,
                "por_pagina": filtro.por_pagina,
            }.items() if v is not None
        }
        eventos, total = self._repo_auditoria.listar(filtros_dict)
        return ListaAuditoriaResponseDTO(
            total=total,
            pagina=filtro.pagina,
            por_pagina=filtro.por_pagina,
            eventos=[
                EventoAuditoriaDTO(
                    id_evento=e.id_evento,
                    id_usuario=e.id_usuario,
                    username=getattr(e, 'username', None),
                    tipo_evento=e.tipo_evento.value,
                    severidad=e.severidad.value,
                    fecha_hora=e.fecha_hora.isoformat(),
                    ip_origen=e.ip_origen,
                    resultado=e.resultado.value,
                    detalle=e.detalle,
                    modulo=e.modulo,
                    tipo_objeto=e.tipo_objeto,
                    objeto_id=e.objeto_id,
                    motivo=e.motivo,
                    cambios=e.cambios,
                    contexto=e.contexto,
                    id_correlacion=e.id_correlacion,
                    actor_username=e.actor_username,
                )
                for e in eventos
            ],
        )
