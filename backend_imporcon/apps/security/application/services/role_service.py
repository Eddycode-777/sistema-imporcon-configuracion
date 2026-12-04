"""Servicio de roles y permisos (RBAC)."""

from apps.security.application.interfaces import (
    IRepositorioRol, IRepositorioPermiso, IRegistradorAuditoria, IUnidadTrabajo,
)
from apps.security.application.dtos.role_dto import RolDTO, PermisoDTO, AsignarPermisoDTO, RevocarPermisoDTO
from apps.security.application.dtos.audit_dto import RegistrarEventoDTO
from apps.security.domain.constants import TipoEvento, SeveridadEvento, ResultadoEvento


class RolService:
    """Servicio de gestión de roles y permisos del sistema IMPORCON."""

    def __init__(
        self,
        repo_rol: IRepositorioRol,
        repo_permiso: IRepositorioPermiso,
        registrador_auditoria: IRegistradorAuditoria,
        unidad_trabajo: IUnidadTrabajo,
    ):
        self._repo_rol = repo_rol
        self._repo_permiso = repo_permiso
        self._auditoria = registrador_auditoria
        self._uow = unidad_trabajo

    def listar_roles(self) -> list:
        """Lista todos los roles con sus permisos asignados."""
        roles = self._repo_rol.listar()
        resultado = []
        for rol in roles:
            permisos = self._repo_permiso.listar_por_rol(rol.id_rol)
            resultado.append(RolDTO(
                id_rol=rol.id_rol,
                nombre_rol=rol.nombre_rol.value,
                descripcion=rol.descripcion,
                permisos=[
                    PermisoDTO(
                        id_permiso=p.id_permiso,
                        nombre_permiso=p.nombre_permiso,
                        recurso=p.recurso,
                        tipo_permiso=p.tipo_permiso.value,
                    )
                    for p in permisos
                ],
            ))
        return resultado

    def listar_permisos(self) -> list:
        """Lista todos los permisos disponibles en el sistema."""
        permisos = self._repo_permiso.listar_todos()
        return [
            PermisoDTO(
                id_permiso=p.id_permiso,
                nombre_permiso=p.nombre_permiso,
                recurso=p.recurso,
                tipo_permiso=p.tipo_permiso.value,
            )
            for p in permisos
        ]

    def asignar_permiso(self, dto: AsignarPermisoDTO, ip_origen: str) -> None:
        """Asigna un permiso a un rol."""
        with self._uow:
            self._repo_permiso.asignar_a_rol(dto.id_rol, dto.id_permiso)
            self._auditoria.registrar(RegistrarEventoDTO(
                tipo_evento=TipoEvento.MODIFICACION_PERMISOS,
                severidad=SeveridadEvento.MEDIA,
                resultado=ResultadoEvento.EXITO,
                ip_origen=ip_origen,
                id_usuario=dto.asignado_por_id,
                detalle=f"Permiso {dto.id_permiso} asignado al rol {dto.id_rol}.",
                modulo="SEGURIDAD",
                tipo_objeto="ROL",
                objeto_id=str(dto.id_rol),
                cambios={"permiso_agregado": dto.id_permiso},
                exigir_persistencia=True,
            ))

    def revocar_permiso(self, dto: RevocarPermisoDTO, ip_origen: str) -> None:
        """Revoca un permiso de un rol."""
        with self._uow:
            self._repo_permiso.revocar_de_rol(dto.id_rol, dto.id_permiso)
            self._auditoria.registrar(RegistrarEventoDTO(
                tipo_evento=TipoEvento.MODIFICACION_PERMISOS,
                severidad=SeveridadEvento.MEDIA,
                resultado=ResultadoEvento.EXITO,
                ip_origen=ip_origen,
                id_usuario=dto.revocado_por_id,
                detalle=f"Permiso {dto.id_permiso} revocado del rol {dto.id_rol}.",
                modulo="SEGURIDAD",
                tipo_objeto="ROL",
                objeto_id=str(dto.id_rol),
                cambios={"permiso_revocado": dto.id_permiso},
                exigir_persistencia=True,
            ))
