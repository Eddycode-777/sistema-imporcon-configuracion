"""
Registro dual de auditoría: archivo en modo append + tabla en base de datos.
Nunca registra valores sensibles (contraseñas, OTPs, tokens).
"""

import os
import logging
from django.conf import settings
from django.db import transaction
from apps.security.application.interfaces import IRegistradorAuditoria
from apps.security.application.dtos.audit_dto import RegistrarEventoDTO
from apps.security.domain.constants import SeveridadEvento
from core.audit_context import contexto_actual

# Logger de Python configurado para escritura incremental.
logger = logging.getLogger("imporcon.auditoria")

_CLAVES_SENSIBLES = ("password", "contrasena", "contraseña", "otp", "token", "authorization", "secret")


def _sanitizar(valor):
    """Elimina por defensa adicional claves estructuradas potencialmente sensibles."""
    if isinstance(valor, dict):
        return {
            str(clave): _sanitizar(contenido)
            for clave, contenido in valor.items()
            if not any(fragmento in str(clave).casefold() for fragmento in _CLAVES_SENSIBLES)
        }
    if isinstance(valor, (list, tuple)):
        return [_sanitizar(item) for item in valor]
    return valor


def _configurar_logger_archivo():
    """Configura el logger de auditoría para escribir en archivo si no está configurado."""
    if not logger.handlers:
        log_dir = getattr(settings, "AUDIT_LOG_DIR", "logs")
        os.makedirs(log_dir, exist_ok=True)
        handler = logging.FileHandler(
            os.path.join(log_dir, "auditoria.log"),
            mode="a",           # Agrega eventos sin truncar el archivo.
            encoding="utf-8",
        )
        handler.setFormatter(
            logging.Formatter("%(asctime)s | %(message)s", datefmt="%Y-%m-%dT%H:%M:%SZ")
        )
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False


_configurar_logger_archivo()


class RegistradorAuditoriaDual(IRegistradorAuditoria):
    """
    Registra eventos de auditoría en dos destinos simultáneamente:
    1. Archivo en modo append como copia operativa adicional.
    2. Tabla auditoria_acceso en la base de datos — consultable desde el sistema.
    """

    def registrar(self, dto: RegistrarEventoDTO) -> None:
        """
        Registra el evento en archivo y en BD.
        Nunca incluye valores sensibles en el detalle.
        """
        contexto_request = contexto_actual()
        ip_origen = dto.ip_origen or contexto_request.get("ip_origen", "")
        contexto = {
            clave: valor for clave, valor in {
                "user_agent": contexto_request.get("user_agent"),
                "metodo_http": contexto_request.get("metodo_http"),
                "ruta": contexto_request.get("ruta"),
                **_sanitizar(dto.contexto or {}),
            }.items() if valor not in (None, "")
        }
        correlacion = dto.id_correlacion or contexto_request.get("id_correlacion")
        actor_username = None
        if dto.id_usuario:
            from apps.security.infrastructure.models import ModeloUsuario
            actor_username = ModeloUsuario.objects.filter(
                pk=dto.id_usuario
            ).values_list("username", flat=True).first()

        nivel = (
            logging.WARNING
            if dto.severidad == SeveridadEvento.MEDIA
            else logging.CRITICAL
            if dto.severidad == SeveridadEvento.ALTA
            else logging.INFO
        )
        mensaje_log = (
            f"[{dto.tipo_evento.value}] "
            f"usuario={dto.id_usuario or 'anonimo'} | "
            f"modulo={dto.modulo} | objeto={dto.tipo_objeto or '-'}:{dto.objeto_id or '-'} | "
            f"resultado={dto.resultado.value} | "
            f"ip={ip_origen} | "
            f"detalle={dto.detalle or '-'}"
        )

        def guardar_bd():
            from apps.security.infrastructure.models import ModeloAuditoriaAcceso
            campos = dict(
                id_usuario_id=dto.id_usuario,
                tipo_evento=dto.tipo_evento.value,
                severidad=dto.severidad.value,
                ip_origen=ip_origen or None,
                resultado=dto.resultado.value,
                detalle=dto.detalle,
                modulo=dto.modulo,
                tipo_objeto=dto.tipo_objeto,
                objeto_id=str(dto.objeto_id) if dto.objeto_id is not None else None,
                motivo=dto.motivo,
                cambios=_sanitizar(dto.cambios),
                contexto=contexto or None,
                id_correlacion=correlacion,
                actor_username=actor_username,
            )
            if correlacion and dto.tipo_objeto and dto.objeto_id is not None:
                claves = {
                    "tipo_evento": dto.tipo_evento.value,
                    "modulo": dto.modulo,
                    "tipo_objeto": dto.tipo_objeto,
                    "objeto_id": str(dto.objeto_id),
                    "id_correlacion": correlacion,
                }
                defaults = {k: v for k, v in campos.items() if k not in claves}
                _, creado = ModeloAuditoriaAcceso.objects.get_or_create(
                    **claves, defaults=defaults
                )
                return creado
            ModeloAuditoriaAcceso.objects.create(**campos)
            return True

        if dto.exigir_persistencia:
            # La llamada se realiza dentro de la misma transacción del negocio.
            # El archivo se escribe solo después del commit para no afirmar un
            # éxito que finalmente fue revertido.
            creado = guardar_bd()
            if creado:
                transaction.on_commit(lambda: logger.log(nivel, mensaje_log))
            return

        # Los rechazos de seguridad deben sobrevivir aunque no exista una
        # transacción de negocio. El archivo actúa como respaldo operativo.
        logger.log(nivel, mensaje_log)
        try:
            guardar_bd()
        except Exception as e:
            logger.error(f"[ERROR_AUDITORIA_BD] No se pudo guardar en BD: {e}")
