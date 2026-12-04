"""Persistencia Django para Catálogo. Ninguna regla de negocio vive aquí."""

import uuid

from django.db import IntegrityError, transaction
from django.db.models import Q

from apps.catalog.application.interfaces import (
    IRepositorioCatalogo,
    IRepositorioCodigos,
    IRelojCatalogo,
    IUnitOfWorkCatalogo,
)
from apps.catalog.domain.entities import (
    CategoriaEntidad,
    CodigoPresentacionEntidad,
    EmisionEtiquetaEntidad,
    FotoProductoEntidad,
    GtinAutorizadoEntidad,
    IdentificacionCatalogoEntidad,
    PresentacionEntidad,
    ProductoEntidad,
)
from apps.catalog.domain.constants import (
    EstadoCodigo,
    EstadoGtin,
    OrigenCodigo,
    SimbologiaCodigo,
)
from apps.catalog.domain.exceptions import ConflictoCatalogoError
from apps.catalog.infrastructure.models import (
    ModeloCategoria,
    ModeloCodigoPresentacion,
    ModeloEmisionEtiqueta,
    ModeloGtinAutorizado,
    ModeloEtiqueta,
    ModeloPresentacion,
    ModeloProducto,
    ModeloProductoEtiqueta,
    ModeloProductoFoto,
)


def _codigo(modelo):
    if modelo is None:
        return None
    presentacion = modelo.presentacion
    producto = presentacion.producto
    return CodigoPresentacionEntidad(
        id_codigo=modelo.pk,
        presentacion_id=modelo.presentacion_id,
        valor=modelo.valor,
        simbologia=modelo.simbologia,
        origen=modelo.origen,
        estado=modelo.estado,
        usuario_id=modelo.usuario_id,
        fecha_creacion=modelo.fecha_creacion,
        fecha_primera_emision=modelo.fecha_primera_emision,
        fecha_retiro=modelo.fecha_retiro,
        usuario_retiro_id=modelo.usuario_retiro_id,
        motivo_retiro=modelo.motivo_retiro,
        producto_id=producto.pk,
        producto_codigo_interno=producto.codigo_interno,
        producto_nombre=producto.nombre,
        producto_activo=producto.activo,
        presentacion_nombre=presentacion.nombre,
        presentacion_activa=presentacion.activa,
    )


def _categoria(modelo):
    if modelo is None:
        return None
    return CategoriaEntidad(
        id_categoria=modelo.pk,
        nombre=modelo.nombre,
        categoria_padre_id=modelo.categoria_padre_id,
        categoria_padre_nombre=modelo.categoria_padre.nombre if modelo.categoria_padre else None,
        activa=modelo.activa,
        fecha_creacion=modelo.fecha_creacion,
    )


def _presentacion(modelo):
    if modelo is None:
        return None
    vigente = next(
        (
            codigo
            for codigo in modelo.codigos_presentacion.all()
            if codigo.estado == EstadoCodigo.VIGENTE.value
        ),
        None,
    )
    return PresentacionEntidad(
        id_presentacion=modelo.pk,
        producto_id=modelo.producto_id,
        nombre=modelo.nombre,
        presentacion_contenida_id=modelo.presentacion_contenida_id,
        presentacion_contenida_nombre=(
            modelo.presentacion_contenida.nombre if modelo.presentacion_contenida else None
        ),
        cantidad_contenida=modelo.cantidad_contenida,
        precio_lista_bs=modelo.precio_lista_bs,
        activa=modelo.activa,
        fecha_creacion=modelo.fecha_creacion,
        fecha_actualizacion=modelo.fecha_actualizacion,
        codigo_vigente=_codigo(vigente),
    )


def _foto(modelo):
    return FotoProductoEntidad(
        id_foto=modelo.pk,
        producto_id=modelo.producto_id,
        archivo_url=modelo.archivo_url,
        es_principal=modelo.es_principal,
        orden=modelo.orden,
    )


def _producto(modelo):
    if modelo is None:
        return None
    return ProductoEntidad(
        id_producto=modelo.pk,
        codigo_interno=modelo.codigo_interno,
        nombre=modelo.nombre,
        categoria_id=modelo.categoria_id,
        categoria_nombre=modelo.categoria.nombre,
        categoria_padre_id=modelo.categoria.categoria_padre_id,
        categoria_padre_nombre=(
            modelo.categoria.categoria_padre.nombre
            if modelo.categoria.categoria_padre else None
        ),
        familia_predictiva_id=modelo.familia_predictiva_id,
        familia_predictiva_codigo=(modelo.familia_predictiva.codigo if modelo.familia_predictiva else None),
        familia_predictiva_nombre=(modelo.familia_predictiva.nombre if modelo.familia_predictiva else None),
        descripcion=modelo.descripcion,
        activo=modelo.activo,
        fecha_creacion=modelo.creado_en,
        fecha_actualizacion=modelo.actualizado_en,
        etiquetas=[pe.etiqueta.nombre for pe in modelo.etiquetas_producto.all()],
        presentaciones=[_presentacion(p) for p in modelo.presentaciones.all()],
        fotos=[_foto(f) for f in modelo.fotos.all()],
    )


class UnitOfWorkCatalogoDjango(IUnitOfWorkCatalogo):
    def atomic(self):
        return transaction.atomic()


class RelojCatalogoDjango(IRelojCatalogo):
    def ahora(self):
        from django.utils import timezone

        return timezone.now()


class RepositorioCatalogo(IRepositorioCatalogo):
    def _categorias(self):
        return ModeloCategoria.objects.select_related("categoria_padre")

    def _productos(self):
        return ModeloProducto.objects.select_related(
            "categoria", "categoria__categoria_padre", "familia_predictiva"
        ).prefetch_related(
            "presentaciones__presentacion_contenida",
            "presentaciones__codigos_presentacion",
            "etiquetas_producto__etiqueta",
            "fotos",
        )

    def listar_categorias(self, activas=None):
        qs = self._categorias()
        if activas is not None:
            qs = qs.filter(activa=activas)
        return [_categoria(c) for c in qs.order_by("categoria_padre_id", "nombre")]

    def obtener_categoria(self, categoria_id):
        return _categoria(self._categorias().filter(pk=categoria_id).first())

    def guardar_categoria(self, categoria):
        if categoria.id_categoria:
            modelo = ModeloCategoria.objects.get(pk=categoria.id_categoria)
            modelo.nombre = categoria.nombre
            modelo.categoria_padre_id = categoria.categoria_padre_id
            modelo.activa = categoria.activa
            modelo.save(update_fields=["nombre", "categoria_padre", "activa"])
        else:
            modelo = ModeloCategoria.objects.create(
                nombre=categoria.nombre,
                categoria_padre_id=categoria.categoria_padre_id,
                activa=categoria.activa,
            )
        return self.obtener_categoria(modelo.pk)

    def existe_categoria_nombre(self, nombre, categoria_padre_id, excluir_id=None):
        qs = ModeloCategoria.objects.filter(
            nombre__iexact=nombre, categoria_padre_id=categoria_padre_id
        )
        if excluir_id:
            qs = qs.exclude(pk=excluir_id)
        return qs.exists()

    def desactivar_categoria(self, categoria_id):
        ModeloCategoria.objects.filter(pk=categoria_id).update(activa=False)
        return self.obtener_categoria(categoria_id)

    def listar_productos(self, texto=None, categoria_id=None, activos=None):
        qs = self._productos()
        if texto:
            qs = qs.filter(
                Q(nombre__icontains=texto)
                | Q(codigo_interno=(texto or "").strip().upper())
                | Q(descripcion__icontains=texto)
                | Q(categoria__nombre__icontains=texto)
                | Q(familia_predictiva__nombre__icontains=texto)
                | Q(familia_predictiva__codigo__icontains=texto)
                | Q(etiquetas_producto__etiqueta__nombre__icontains=texto)
                | Q(presentaciones__codigos_presentacion__valor__icontains=texto)
            ).distinct()
        if categoria_id:
            qs = qs.filter(
                Q(categoria_id=categoria_id)
                | Q(categoria__categoria_padre_id=categoria_id)
            )
        if activos is not None:
            qs = qs.filter(activo=activos)
        return [_producto(p) for p in qs.order_by("nombre")]

    def obtener_producto(self, producto_id):
        return _producto(self._productos().filter(pk=producto_id).first())

    def obtener_producto_por_codigo_interno(self, codigo_interno):
        valor = (codigo_interno or "").strip().upper()
        return _producto(self._productos().filter(codigo_interno=valor).first())

    def crear_producto(self, nombre, categoria_id, descripcion, activo, familia_predictiva_id=None):
        modelo = ModeloProducto.objects.create(
            codigo_interno=f"TMP{uuid.uuid4().hex[:17]}",
            nombre=nombre,
            categoria_id=categoria_id,
            descripcion=descripcion,
            activo=activo,
            familia_predictiva_id=familia_predictiva_id,
        )
        modelo.codigo_interno = f"IMP-P{modelo.pk:06d}"
        modelo.save(update_fields=["codigo_interno"])
        return self.obtener_producto(modelo.pk)

    def existe_producto_nombre(self, nombre, categoria_id, excluir_id=None):
        consulta = ModeloProducto.objects.filter(
            nombre__iexact=nombre,
            categoria_id=categoria_id,
        )
        if excluir_id is not None:
            consulta = consulta.exclude(pk=excluir_id)
        return consulta.exists()

    def actualizar_producto(self, producto_id, **campos):
        traduccion = {
            "categoria_id": "categoria_id",
            "familia_predictiva_id": "familia_predictiva_id",
        }
        modelo = ModeloProducto.objects.get(pk=producto_id)
        actualizados = []
        for campo, valor in campos.items():
            destino = traduccion.get(campo, campo)
            setattr(modelo, destino, valor)
            actualizados.append(destino)
        modelo.save(update_fields=actualizados + ["actualizado_en"])
        return self.obtener_producto(producto_id)

    def desactivar_producto(self, producto_id):
        return self.actualizar_producto(producto_id, activo=False)

    def reemplazar_etiquetas_producto(self, producto_id, nombres):
        producto = ModeloProducto.objects.get(pk=producto_id)
        ModeloProductoEtiqueta.objects.filter(producto=producto).delete()
        for nombre in nombres:
            etiqueta = ModeloEtiqueta.objects.filter(nombre__iexact=nombre).first()
            if etiqueta is None:
                etiqueta = ModeloEtiqueta.objects.create(nombre=nombre)
            ModeloProductoEtiqueta.objects.get_or_create(
                producto=producto, etiqueta=etiqueta
            )

    def listar_presentaciones(self, producto_id):
        return [
            _presentacion(p)
            for p in ModeloPresentacion.objects.filter(producto_id=producto_id)
            .select_related("presentacion_contenida", "producto")
            .prefetch_related("codigos_presentacion")
            .order_by("id_presentacion")
        ]

    def obtener_presentacion(self, presentacion_id):
        modelo = ModeloPresentacion.objects.select_related(
            "presentacion_contenida", "producto"
        ).prefetch_related(
            "codigos_presentacion"
        ).filter(pk=presentacion_id).first()
        return _presentacion(modelo)

    def crear_presentacion(self, producto_id, nombre, presentacion_contenida_id,
                           cantidad_contenida, precio_lista_bs, activa):
        modelo = ModeloPresentacion.objects.create(
            producto_id=producto_id,
            nombre=nombre,
            presentacion_contenida_id=presentacion_contenida_id,
            cantidad_contenida=cantidad_contenida,
            precio_lista_bs=precio_lista_bs,
            activa=activa,
        )
        return self.obtener_presentacion(modelo.pk)

    def actualizar_presentacion(self, presentacion_id, **campos):
        modelo = ModeloPresentacion.objects.get(pk=presentacion_id)
        for campo, valor in campos.items():
            setattr(modelo, campo, valor)
        modelo.save()
        return self.obtener_presentacion(presentacion_id)

    def desactivar_presentacion(self, presentacion_id):
        return self.actualizar_presentacion(presentacion_id, activa=False)

    def presentacion_esta_comprometida(self, presentacion_id):
        pendientes = {presentacion_id}
        revisadas = set()
        while pendientes:
            actuales = pendientes - revisadas
            if not actuales:
                break
            if ModeloCodigoPresentacion.objects.filter(
                presentacion_id__in=actuales,
                fecha_primera_emision__isnull=False,
            ).exists():
                return True
            revisadas.update(actuales)
            pendientes.update(
                ModeloPresentacion.objects.filter(
                    presentacion_contenida_id__in=actuales
                ).values_list("id_presentacion", flat=True)
            )
        # Inventario ampliará esta consulta cuando existan movimientos.
        return False

    def crear_foto(self, producto_id, archivo_url, es_principal, orden):
        if es_principal:
            ModeloProductoFoto.objects.filter(producto_id=producto_id).update(
                es_principal=False
            )
        elif not ModeloProductoFoto.objects.filter(producto_id=producto_id).exists():
            es_principal = True
        foto = ModeloProductoFoto.objects.create(
            producto_id=producto_id,
            archivo_url=archivo_url,
            es_principal=es_principal,
            orden=orden,
        )
        return _foto(foto)

    def eliminar_foto(self, producto_id, foto_id):
        foto = ModeloProductoFoto.objects.filter(
            pk=foto_id, producto_id=producto_id
        ).first()
        if foto is None:
            return False
        era_principal = foto.es_principal
        foto.delete()
        if era_principal:
            siguiente = ModeloProductoFoto.objects.filter(
                producto_id=producto_id
            ).order_by("orden", "id_foto").first()
            if siguiente:
                siguiente.es_principal = True
                siguiente.save(update_fields=["es_principal"])
        return True

    def marcar_foto_principal(self, producto_id, foto_id):
        foto = ModeloProductoFoto.objects.filter(
            pk=foto_id, producto_id=producto_id
        ).first()
        if foto is None:
            return None
        ModeloProductoFoto.objects.filter(producto_id=producto_id).update(
            es_principal=False
        )
        foto.es_principal = True
        foto.save(update_fields=["es_principal"])
        return _foto(foto)

    def listar_etiquetas(self):
        return list(
            ModeloEtiqueta.objects.filter(activa=True)
            .order_by("nombre")
            .values_list("nombre", flat=True)
        )


class RepositorioCodigos(IRepositorioCodigos):
    def __init__(self, reloj: IRelojCatalogo):
        self._reloj = reloj

    def _codigos(self):
        return ModeloCodigoPresentacion.objects.select_related(
            "presentacion", "presentacion__producto"
        )

    @staticmethod
    def _gtin(modelo):
        if modelo is None:
            return None
        codigo = modelo.codigo_asignado
        presentacion = codigo.presentacion if codigo else None
        return GtinAutorizadoEntidad(
            id_gtin=modelo.pk,
            valor=modelo.valor,
            estado=modelo.estado,
            procedencia=modelo.procedencia,
            referencia=modelo.referencia,
            usuario_id=modelo.usuario_id,
            codigo_asignado_id=modelo.codigo_asignado_id,
            presentacion_id=presentacion.pk if presentacion else None,
            producto_nombre=presentacion.producto.nombre if presentacion else "",
            presentacion_nombre=presentacion.nombre if presentacion else "",
            fecha_registro=modelo.fecha_registro,
            fecha_asignacion=modelo.fecha_asignacion,
        )

    def _gtins(self):
        return ModeloGtinAutorizado.objects.select_related(
            "codigo_asignado__presentacion__producto"
        )

    def listar_gtins(self, estado=None):
        qs = self._gtins()
        if estado:
            qs = qs.filter(estado=estado)
        return [self._gtin(item) for item in qs]

    def obtener_gtin(self, gtin_id):
        return self._gtin(self._gtins().filter(pk=gtin_id).first())

    def registrar_gtin(self, valor, referencia, usuario_id):
        try:
            modelo = ModeloGtinAutorizado.objects.create(
                valor=valor,
                referencia=referencia,
                usuario_id=usuario_id,
            )
        except IntegrityError as exc:
            raise ConflictoCatalogoError(
                f"El GTIN {valor} ya está registrado y no puede duplicarse."
            ) from exc
        return self._gtin(modelo)

    def obtener_codigo(self, codigo_id):
        return _codigo(self._codigos().filter(pk=codigo_id).first())

    def obtener_vigente_por_presentacion(self, presentacion_id):
        return _codigo(self._codigos().filter(
            presentacion_id=presentacion_id,
            estado=EstadoCodigo.VIGENTE.value,
        ).first())

    def obtener_por_valor(self, valor):
        return _codigo(self._codigos().filter(valor=valor).first())

    def listar_identificaciones(self, texto=None, simbologia=None,
                                 solo_pendientes=False, incluir_inactivos=False):
        qs = ModeloPresentacion.objects.select_related(
            "producto", "producto__categoria", "presentacion_contenida"
        ).prefetch_related("codigos_presentacion")
        if texto:
            qs = qs.filter(
                Q(producto__nombre__icontains=texto)
                | Q(producto__codigo_interno=(texto or "").strip().upper())
                | Q(nombre__icontains=texto)
                | Q(codigos_presentacion__valor__icontains=texto)
            ).distinct()
        if not incluir_inactivos:
            qs = qs.filter(activa=True, producto__activo=True)
        if solo_pendientes:
            qs = qs.filter(
                presentacion_contenida__isnull=True
            ).exclude(
                codigos_presentacion__estado=EstadoCodigo.VIGENTE.value
            )
        if simbologia:
            qs = qs.filter(
                codigos_presentacion__estado=EstadoCodigo.VIGENTE.value,
                codigos_presentacion__simbologia=simbologia,
            )
        return [
            IdentificacionCatalogoEntidad(
                producto_id=modelo.producto_id,
                producto_codigo_interno=modelo.producto.codigo_interno,
                producto_nombre=modelo.producto.nombre,
                producto_activo=modelo.producto.activo,
                categoria_nombre=modelo.producto.categoria.nombre,
                presentacion=_presentacion(modelo),
            )
            for modelo in qs.order_by("producto__nombre", "id_presentacion")
        ]

    def asignar_gtin(self, gtin_id, presentacion_id, usuario_id):
        try:
            with transaction.atomic():
                gtin = ModeloGtinAutorizado.objects.select_for_update().get(pk=gtin_id)
                if gtin.estado != EstadoGtin.DISPONIBLE.value:
                    raise ConflictoCatalogoError(
                        "El GTIN seleccionado ya fue asignado o retirado."
                    )
                modelo = ModeloCodigoPresentacion.objects.create(
                    presentacion_id=presentacion_id,
                    valor=gtin.valor,
                    simbologia=SimbologiaCodigo.EAN13.value,
                    origen=OrigenCodigo.GTIN_AUTORIZADO.value,
                    usuario_id=usuario_id,
                )
                gtin.estado = EstadoGtin.ASIGNADO.value
                gtin.codigo_asignado = modelo
                gtin.fecha_asignacion = self._reloj.ahora()
                gtin.save(update_fields=["estado", "codigo_asignado", "fecha_asignacion"])
        except IntegrityError as exc:
            raise ConflictoCatalogoError(
                "El código o la presentación recibió otra asignación simultánea."
            ) from exc
        return self.obtener_codigo(modelo.pk)

    def crear_code128(self, presentacion_id, usuario_id):
        import uuid

        try:
            with transaction.atomic():
                modelo = ModeloCodigoPresentacion.objects.create(
                    presentacion_id=presentacion_id,
                    valor=f"TEMP-{uuid.uuid4().hex}",
                    simbologia=SimbologiaCodigo.CODE128.value,
                    origen=OrigenCodigo.INTERNO_GENERADO.value,
                    usuario_id=usuario_id,
                )
                modelo.valor = f"IMP-E{modelo.pk:06d}"
                modelo.save(update_fields=["valor"])
        except IntegrityError as exc:
            raise ConflictoCatalogoError(
                "El código o la presentación recibió otra asignación simultánea."
            ) from exc
        return self.obtener_codigo(modelo.pk)

    def retirar_codigo(self, codigo_id, motivo, usuario_id):
        modelo = ModeloCodigoPresentacion.objects.select_for_update().get(pk=codigo_id)
        modelo.estado = EstadoCodigo.RETIRADO.value
        modelo.fecha_retiro = self._reloj.ahora()
        modelo.usuario_retiro_id = usuario_id
        modelo.motivo_retiro = motivo
        modelo.save(update_fields=[
            "estado", "fecha_retiro", "usuario_retiro", "motivo_retiro"
        ])
        ModeloGtinAutorizado.objects.filter(codigo_asignado_id=codigo_id).update(
            estado=EstadoGtin.RETIRADO.value
        )
        return self.obtener_codigo(codigo_id)

    def registrar_emision(self, codigo_id, accion, formato, copias, usuario_id):
        codigo = ModeloCodigoPresentacion.objects.select_for_update().get(
            pk=codigo_id
        )
        emision = ModeloEmisionEtiqueta.objects.create(
            codigo=codigo,
            accion=accion,
            formato=formato,
            copias=copias,
            usuario_id=usuario_id,
        )
        if codigo.fecha_primera_emision is None:
            codigo.fecha_primera_emision = self._reloj.ahora()
            codigo.save(update_fields=["fecha_primera_emision"])
        return EmisionEtiquetaEntidad(
            id_emision=emision.pk,
            codigo_id=emision.codigo_id,
            accion=emision.accion,
            formato=emision.formato,
            copias=emision.copias,
            usuario_id=emision.usuario_id,
            fecha=emision.fecha,
        )

    def listar_emisiones(self, codigo_id):
        return [
            EmisionEtiquetaEntidad(
                id_emision=item.pk,
                codigo_id=item.codigo_id,
                accion=item.accion,
                formato=item.formato,
                copias=item.copias,
                usuario_id=item.usuario_id,
                fecha=item.fecha,
            )
            for item in ModeloEmisionEtiqueta.objects.filter(codigo_id=codigo_id)
        ]
