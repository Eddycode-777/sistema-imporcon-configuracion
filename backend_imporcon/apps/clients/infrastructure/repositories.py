from contextlib import contextmanager

from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.utils import timezone

from apps.clients.application.interfaces import IRepositorioClientes, IUnitOfWorkClientes
from apps.clients.domain.entities import ClienteEntidad, DescuentoClasificacionEntidad
from apps.clients.domain.exceptions import ConflictoClientes
from apps.clients.domain.validators import normalizar_ci
from apps.clients.infrastructure.models import ModeloClasificacionCliente, ModeloCliente


def _cliente(m):
    if not m:
        return None
    return ClienteEntidad(
        id_cliente=m.pk,
        nombre_completo=m.nombre_completo,
        nombre_negocio=m.nombre_negocio,
        ci=m.ci,
        ci_normalizada=m.ci_normalizada,
        telefono=m.telefono,
        correo=m.correo,
        referencia_nombre=m.referencia_nombre,
        referencia_telefono=m.referencia_telefono,
        referencia_relacion=m.referencia_relacion,
        clasificacion=m.clasificacion_id,
        estado_credito=m.estado_credito,
        limite_creditos_activos=m.limite_creditos_activos,
        limite_credito_bs=m.limite_credito_bs,
        observaciones=m.observaciones,
        activo=m.activo,
        creado_por_id=m.creado_por_id,
        actualizado_por_id=m.actualizado_por_id,
        fecha_creacion=m.fecha_creacion,
        fecha_actualizacion=m.fecha_actualizacion,
    )


def _descuento(m):
    return DescuentoClasificacionEntidad(
        clasificacion=m.codigo,
        porcentaje=m.porcentaje_descuento,
        actualizado_por_id=m.actualizado_por_id,
        fecha_actualizacion=m.fecha_actualizacion,
    )


class RepositorioClientes(IRepositorioClientes):
    def listar(self, filtros):
        qs = ModeloCliente.objects.all()
        if filtros.texto:
            ci_normalizada = normalizar_ci(filtros.texto)
            consulta = (
                Q(nombre_completo__icontains=filtros.texto)
                | Q(nombre_negocio__icontains=filtros.texto)
                | Q(telefono__icontains=filtros.texto)
            )
            if ci_normalizada:
                consulta |= Q(ci_normalizada__icontains=ci_normalizada)
            qs = qs.filter(consulta)
        if filtros.clasificacion:
            qs = qs.filter(clasificacion_id=filtros.clasificacion)
        if filtros.estado_credito:
            qs = qs.filter(estado_credito=filtros.estado_credito)
        if filtros.activo is not None:
            qs = qs.filter(activo=filtros.activo)
        total = qs.count()
        inicio = (filtros.pagina - 1) * filtros.tamano
        return [_cliente(m) for m in qs[inicio:inicio + filtros.tamano]], total

    def obtener(self, cliente_id):
        try:
            return _cliente(ModeloCliente.objects.get(pk=cliente_id))
        except ModeloCliente.DoesNotExist:
            return None

    def crear(self, entidad):
        try:
            return _cliente(ModeloCliente.objects.create(
                nombre_completo=entidad.nombre_completo,
                nombre_negocio=entidad.nombre_negocio,
                ci=entidad.ci,
                ci_normalizada=entidad.ci_normalizada,
                telefono=entidad.telefono,
                correo=entidad.correo,
                referencia_nombre=entidad.referencia_nombre,
                referencia_telefono=entidad.referencia_telefono,
                referencia_relacion=entidad.referencia_relacion,
                clasificacion_id=entidad.clasificacion,
                estado_credito=entidad.estado_credito,
                limite_creditos_activos=entidad.limite_creditos_activos,
                limite_credito_bs=entidad.limite_credito_bs,
                observaciones=entidad.observaciones,
                creado_por_id=entidad.creado_por_id,
                actualizado_por_id=entidad.actualizado_por_id,
            ))
        except IntegrityError as exc:
            raise ConflictoClientes("Ya existe un cliente con la misma cédula completa.") from exc

    def actualizar(self, cliente_id, campos, usuario_id):
        try:
            modelo = ModeloCliente.objects.get(pk=cliente_id)
            for campo, valor in campos.items():
                if campo == "clasificacion":
                    modelo.clasificacion_id = valor
                else:
                    setattr(modelo, campo, valor)
            modelo.actualizado_por_id = usuario_id
            modelo.save(update_fields=[*campos.keys(), "actualizado_por", "fecha_actualizacion"])
            return _cliente(modelo)
        except IntegrityError as exc:
            raise ConflictoClientes("Ya existe otro cliente con la misma cédula completa.") from exc

    def existe_ci(self, ci_normalizada, excluir_id=None):
        qs = ModeloCliente.objects.filter(ci_normalizada=ci_normalizada)
        if excluir_id:
            qs = qs.exclude(pk=excluir_id)
        return qs.exists()

    def coincidencias(self, texto, limite=8):
        normalizada = normalizar_ci(texto)
        consulta = (
            Q(nombre_completo__icontains=texto)
            | Q(nombre_negocio__icontains=texto)
            | Q(telefono__icontains=texto)
        )
        if normalizada:
            consulta |= Q(ci_normalizada__icontains=normalizada)
        return [_cliente(m) for m in ModeloCliente.objects.filter(consulta)[:limite]]

    def metricas(self):
        return ModeloCliente.objects.aggregate(
            activos=Count("pk", filter=Q(activo=True)),
            fijos=Count("pk", filter=Q(activo=True, clasificacion_id="fijo")),
            credito_habilitado=Count(
                "pk", filter=Q(activo=True, estado_credito="habilitado")
            ),
        )

    def obtener_descuentos(self):
        items = list(ModeloClasificacionCliente.objects.all())
        datos = {m.codigo: _descuento(m) for m in items}
        version = max((m.fecha_actualizacion for m in items), default=None)
        return datos, version.isoformat() if version else ""

    def actualizar_descuentos(self, nuevo, fijo, version, usuario_id):
        filas = list(ModeloClasificacionCliente.objects.select_for_update().all())
        actual = max((m.fecha_actualizacion for m in filas), default=None)
        if not actual or actual.isoformat() != version:
            raise ValueError("La configuración cambió. Actualice la pantalla antes de guardar.")
        ahora = timezone.now()
        valores = {"nuevo": nuevo, "fijo": fijo}
        for fila in filas:
            fila.porcentaje_descuento = valores[fila.codigo]
            fila.actualizado_por_id = usuario_id
            fila.fecha_actualizacion = ahora
            fila.save(update_fields=["porcentaje_descuento", "actualizado_por", "fecha_actualizacion"])


class UnitOfWorkClientesDjango(IUnitOfWorkClientes):
    @contextmanager
    def atomic(self):
        with transaction.atomic():
            yield
