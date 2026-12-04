from apps.clients.application.interfaces import IAuditoriaClientes
from apps.security.application.dtos.audit_dto import RegistrarEventoDTO
from apps.security.domain.constants import ResultadoEvento, SeveridadEvento, TipoEvento
from apps.security.infrastructure.audit_logger import RegistradorAuditoriaDual


class AuditoriaClientesAdapter(IAuditoriaClientes):
    def __init__(self):
        self.registrador = RegistradorAuditoriaDual()

    def registrar(self, tipo, usuario_id, ip_origen, detalle):
        self.registrador.registrar(RegistrarEventoDTO(
            tipo_evento=TipoEvento(tipo),
            severidad=SeveridadEvento.MEDIA,
            resultado=ResultadoEvento.EXITO,
            ip_origen=ip_origen or "127.0.0.1",
            id_usuario=usuario_id,
            detalle=detalle,
        ))

