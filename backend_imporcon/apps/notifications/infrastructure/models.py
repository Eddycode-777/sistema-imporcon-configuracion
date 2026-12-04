from django.db import models
from django.db.models import Q

from apps.notifications.domain.constants import NivelNotificacion, TipoNotificacion


class ModeloNotificacion(models.Model):
    id_notificacion = models.BigAutoField(primary_key=True)
    destinatario = models.ForeignKey(
        "security.ModeloUsuario",
        on_delete=models.PROTECT,
        db_column="destinatario_id",
        related_name="notificaciones",
    )
    tipo = models.CharField(max_length=32, choices=[(x.value, x.value) for x in TipoNotificacion])
    nivel = models.CharField(max_length=16, choices=[(x.value, x.value) for x in NivelNotificacion])
    clave_evento = models.CharField(max_length=120)
    titulo = models.CharField(max_length=120)
    mensaje = models.CharField(max_length=320)
    ruta = models.CharField(max_length=240, blank=True, default="")
    datos = models.JSONField(default=dict, blank=True)
    leida = models.BooleanField(default=False)
    fecha_leida = models.DateTimeField(null=True, blank=True)
    vigente = models.BooleanField(default=True)
    fecha_resolucion = models.DateTimeField(null=True, blank=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "notificacion"
        ordering = ["-fecha_creacion", "-id_notificacion"]
        indexes = [
            models.Index(fields=["destinatario", "leida", "-fecha_creacion"], name="idx_notif_usuario_leida"),
            models.Index(fields=["destinatario", "tipo", "-fecha_creacion"], name="idx_notif_usuario_tipo"),
            models.Index(fields=["tipo", "vigente"], name="idx_notif_tipo_vigente"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["destinatario", "clave_evento"],
                condition=Q(vigente=True),
                name="uq_notif_evento_vigente_usuario",
            ),
            models.CheckConstraint(
                condition=(
                    Q(leida=False, fecha_leida__isnull=True)
                    | Q(leida=True, fecha_leida__isnull=False)
                ),
                name="ck_notif_lectura_fecha",
            ),
            models.CheckConstraint(
                condition=(
                    Q(vigente=True, fecha_resolucion__isnull=True)
                    | Q(vigente=False, fecha_resolucion__isnull=False)
                ),
                name="ck_notif_vigencia_fecha",
            ),
            models.CheckConstraint(
                condition=Q(tipo__in=[x.value for x in TipoNotificacion]),
                name="ck_notif_tipo_valido",
            ),
            models.CheckConstraint(
                condition=Q(nivel__in=[x.value for x in NivelNotificacion]),
                name="ck_notif_nivel_valido",
            ),
            models.CheckConstraint(
                condition=~Q(clave_evento="") & ~Q(titulo="") & ~Q(mensaje=""),
                name="ck_notif_textos_requeridos",
            ),
        ]
