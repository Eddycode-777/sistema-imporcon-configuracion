import hashlib
import json
import uuid
from contextlib import contextmanager
from decimal import Decimal

from django.db import transaction
from django.db.models import Case, Count, F, IntegerField, Prefetch, Q, Sum, When
from django.utils import timezone

from apps.catalog.infrastructure.models import (
    ModeloCodigoPresentacion,
    ModeloPresentacion,
    ModeloProducto,
)
from apps.clients.infrastructure.models import ModeloCliente
from apps.inventory.infrastructure.models import (
    ModeloConfiguracionInventario,
    ModeloMovimientoInventario,
)
from apps.sales.application.interfaces import IIntegracionesPedidos, IRepositorioPedidos, IUnitOfWorkPedidos
from apps.sales.domain.constants import ESTADOS_CON_RESERVA, EstadoPedido
from apps.sales.infrastructure.models import (
    ModeloAsignacionProductoPreparacion,
    ModeloDetallePedidoVenta,
    ModeloEventoPreparacion,
    ModeloHistorialPedidoVenta,
    ModeloIncidenciaPreparacion,
    ModeloPedidoPreparador,
    ModeloPedidoVenta,
    ModeloProductoPedidoVenta,
)
from apps.security.infrastructure.models import ModeloUsuario


def _huella(datos):
    return hashlib.sha256(json.dumps(datos, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


class UnitOfWorkPedidosDjango(IUnitOfWorkPedidos):
    @contextmanager
    def atomic(self):
        with transaction.atomic():
            yield


class RelojDjango:
    def ahora(self):
        return timezone.now()

    def hoy(self):
        return timezone.localdate()


class IntegracionesPedidosDjango(IIntegracionesPedidos):
    def cliente(self, cliente_id):
        m = ModeloCliente.objects.filter(pk=cliente_id).first()
        return None if not m else {
            "id_cliente": m.pk, "nombre_completo": m.nombre_completo,
            "ci": m.ci, "clasificacion": m.clasificacion_id, "activo": m.activo,
        }

    @staticmethod
    def _factor(modelo):
        total, vistos, actual = 1, set(), modelo
        while actual.presentacion_contenida_id is not None:
            if actual.pk in vistos:
                return None
            vistos.add(actual.pk)
            total *= actual.cantidad_contenida
            actual = ModeloPresentacion.objects.filter(pk=actual.presentacion_contenida_id).first()
            if actual is None:
                return None
        return total, actual

    def presentacion(self, producto_id, presentacion_id):
        m = ModeloPresentacion.objects.select_related("producto").filter(pk=presentacion_id, producto_id=producto_id).first()
        if not m:
            return None
        calculo = self._factor(m)
        if not calculo:
            return None
        factor, base = calculo
        codigo = m.codigos_presentacion.filter(estado="vigente").first()
        return {
            "producto_id": m.producto_id, "producto_nombre": m.producto.nombre,
            "producto_codigo_interno": m.producto.codigo_interno,
            "producto_activo": m.producto.activo, "presentacion_id": m.pk,
            "presentacion_nombre": m.nombre, "presentacion_activa": m.activa,
            "factor": factor, "precio_base": base.precio_lista_bs,
            "codigo": codigo.valor if codigo else "",
        }

    def codigo(self, valor):
        codigo = ModeloCodigoPresentacion.objects.select_related("presentacion__producto").filter(valor=valor, estado="vigente").first()
        if not codigo:
            return None
        return self.presentacion(codigo.presentacion.producto_id, codigo.presentacion_id)

    def consultar_codigo(self, valor):
        codigo = ModeloCodigoPresentacion.objects.select_related(
            "presentacion__producto",
        ).prefetch_related(
            "presentacion__producto__fotos",
            "presentacion__producto__ubicaciones_inventario__ubicacion__padre__padre",
        ).filter(valor=valor, estado="vigente").first()
        if codigo:
            presentacion = codigo.presentacion
            producto = presentacion.producto
            valor_identificado = codigo.valor
            simbologia = codigo.simbologia
        else:
            producto = ModeloProducto.objects.prefetch_related(
                "presentaciones", "fotos",
                "ubicaciones_inventario__ubicacion__padre__padre",
            ).filter(codigo_interno=(valor or "").strip().upper()).first()
            if not producto:
                return None
            presentacion = next(
                (p for p in producto.presentaciones.all() if p.presentacion_contenida_id is None),
                None,
            )
            if not presentacion:
                return None
            valor_identificado = producto.codigo_interno
            simbologia = "interno"
        calculo = self._factor(presentacion)
        if not calculo:
            return None
        factor, base = calculo
        fotos = list(producto.fotos.all())
        principal = next((foto for foto in fotos if foto.es_principal), fotos[0] if fotos else None)
        ubicaciones = []
        for asignacion in producto.ubicaciones_inventario.all():
            actual, codigos, nombres = asignacion.ubicacion, [], []
            while actual:
                codigos.append(actual.codigo)
                nombres.append(actual.nombre)
                actual = actual.padre
            ubicaciones.append({
                "referencia": "-".join(reversed(codigos)),
                "ruta": " / ".join(reversed(nombres)),
            })
        return {
            "codigo": valor_identificado,
            "simbologia": simbologia,
            "producto_id": producto.pk,
            "producto_codigo_interno": producto.codigo_interno,
            "producto_nombre": producto.nombre,
            "producto_activo": producto.activo,
            "presentacion_id": presentacion.pk,
            "presentacion_nombre": presentacion.nombre,
            "presentacion_activa": presentacion.activa,
            "equivalencia_base": factor,
            "unidad_base": base.nombre,
            "contenido": f"{factor} × {base.nombre}",
            "imagen_url": principal.archivo_url if principal else "",
            "ubicaciones": ubicaciones,
        }

    def usuarios_activos(self, ids=None):
        qs = ModeloUsuario.objects.filter(estado_usuario="ACTIVO")
        if ids is not None:
            qs = qs.filter(pk__in=ids)
        return [{"id_usuario": u.pk, "nombre_completo": u.nombre_completo, "username": u.username} for u in qs.order_by("nombre_completo")]

    def bloquear_inventario(self, producto_ids):
        return list(ModeloConfiguracionInventario.objects.select_for_update().filter(producto_id__in=sorted(set(producto_ids))).order_by("producto_id").values_list("producto_id", flat=True))

    def stock_fisico(self, producto_id):
        config = ModeloConfiguracionInventario.objects.filter(producto_id=producto_id).first()
        if not config or not config.operacion_apertura_id:
            return None
        return ModeloMovimientoInventario.objects.filter(producto_id=producto_id).aggregate(
            total=Sum(Case(When(direccion="entrada", then=F("cantidad_base")), default=-F("cantidad_base"), output_field=IntegerField()))
        )["total"] or 0

    def opciones(self):
        clientes = list(ModeloCliente.objects.filter(activo=True).order_by("nombre_completo").values(
            "id_cliente", "nombre_completo", "ci", "clasificacion", "estado_credito",
            "correo", "limite_creditos_activos", "limite_credito_bs",
        ))
        usuarios = self.usuarios_activos()
        productos = []
        presentaciones_qs = ModeloPresentacion.objects.prefetch_related(
            "codigos_presentacion",
        ).order_by("id_presentacion")
        lista_productos = list(
            ModeloProducto.objects.filter(activo=True).select_related("categoria").prefetch_related(
                Prefetch("presentaciones", queryset=presentaciones_qs),
                "ubicaciones_inventario__ubicacion__padre__padre",
            ).order_by("nombre")
        )
        producto_ids = [producto.pk for producto in lista_productos]
        configuraciones = {
            fila["producto_id"]: fila
            for fila in ModeloConfiguracionInventario.objects.filter(
                producto_id__in=producto_ids,
            ).values("producto_id", "stock_minimo_base", "operacion_apertura_id")
        }
        saldos = {
            fila["producto_id"]: fila["total"] or 0
            for fila in ModeloMovimientoInventario.objects.filter(
                producto_id__in=producto_ids,
            ).values("producto_id").annotate(
                total=Sum(Case(
                    When(direccion="entrada", then=F("cantidad_base")),
                    default=-F("cantidad_base"), output_field=IntegerField(),
                )),
            )
        }
        reservas = {
            fila["producto_pedido__producto_id"]: fila["total"] or 0
            for fila in ModeloDetallePedidoVenta.objects.filter(
                producto_pedido__producto_id__in=producto_ids,
                producto_pedido__pedido__estado__in=ESTADOS_CON_RESERVA,
            ).values("producto_pedido__producto_id").annotate(
                total=Sum("cantidad_base_reservada"),
            )
        }
        for producto in lista_productos:
            config = configuraciones.get(producto.pk)
            saldo = saldos.get(producto.pk, 0) if config and config["operacion_apertura_id"] else None
            reservado = reservas.get(producto.pk, 0)
            minimo = config["stock_minimo_base"] if config else None
            presentaciones_producto = list(producto.presentaciones.all())
            por_id = {presentacion.pk: presentacion for presentacion in presentaciones_producto}
            presentaciones = []
            for p in presentaciones_producto:
                if not p.activa:
                    continue
                actual, factor, visitadas = p, 1, set()
                while actual.presentacion_contenida_id:
                    if actual.pk in visitadas or actual.presentacion_contenida_id not in por_id:
                        actual = None
                        break
                    visitadas.add(actual.pk)
                    factor *= actual.cantidad_contenida
                    actual = por_id[actual.presentacion_contenida_id]
                if actual is None:
                    continue
                codigo = next(
                    (c.valor for c in p.codigos_presentacion.all() if c.estado == "vigente"), "",
                )
                presentaciones.append({
                    "id_presentacion": p.pk, "nombre": p.nombre,
                    "factor_base": factor, "precio_base": actual.precio_lista_bs,
                    "codigo": codigo,
                })
            ubicaciones = []
            for asignacion in producto.ubicaciones_inventario.all():
                u, partes = asignacion.ubicacion, []
                while u:
                    partes.append(u.codigo)
                    u = u.padre
                ubicaciones.append("-".join(reversed(partes)))
            productos.append({
                "id_producto": producto.pk, "codigo_interno": producto.codigo_interno, "nombre": producto.nombre,
                "categoria": producto.categoria.nombre, "stock_fisico": saldo,
                "stock_reservado": reservado,
                "stock_disponible": None if saldo is None else saldo - reservado,
                "stock_minimo": minimo,
                "en_minimo": saldo is not None and minimo is not None and saldo - reservado <= minimo,
                "ubicaciones": ubicaciones, "presentaciones": presentaciones,
            })
        return {"clientes": clientes, "usuarios": usuarios, "productos": productos}

class RepositorioPedidos(IRepositorioPedidos):
    def _query(self):
        return ModeloPedidoVenta.objects.select_related("cliente", "creado_por", "actualizado_por").prefetch_related(
            "productos_pedido__producto__fotos",
            "productos_pedido__detalles__presentacion_solicitada",
            "productos_pedido__producto__ubicaciones_inventario__ubicacion__padre__padre",
            "asignaciones__usuario",
            "productos_pedido__eventos_preparacion__usuario",
            "productos_pedido__asignaciones_preparacion__usuario",
            "productos_pedido__eventos_preparacion__presentacion_escaneada",
            "productos_pedido__incidencias_preparacion",
            "historial__usuario",
        )

    def listar(self, filtros):
        qs = self._query()
        if filtros.get("q"):
            q = filtros["q"]
            qs = qs.filter(Q(codigo__icontains=q) | Q(cliente__nombre_completo__icontains=q)).distinct()
        if filtros.get("estado"):
            qs = qs.filter(estado=filtros["estado"])
        if filtros.get("asignado_a"):
            qs = qs.filter(asignaciones__usuario_id=filtros["asignado_a"], asignaciones__activo=True).distinct()
        qs = qs.order_by("fecha_hora_entrega", "id_pedido")
        total = qs.count()
        pagina, tamano = filtros.get("pagina", 1), filtros.get("tamano", 12)
        inicio = (pagina - 1) * tamano
        resultados = [self._pedido(m, completo=False) for m in qs[inicio:inicio + tamano]]
        metricas = ModeloPedidoVenta.objects.aggregate(
            borradores=Count("pk", filter=Q(estado="borrador")),
            por_preparar=Count("pk", filter=Q(estado__in=["pendiente_preparacion", "en_preparacion"])),
            preparados=Count("pk", filter=Q(estado="preparado")),
        )
        return {"resultados": resultados, "total": total, "pagina": pagina, "tamano_pagina": tamano, "total_paginas": max(1, (total + tamano - 1) // tamano), "metricas": metricas}

    def obtener(self, pedido_id, bloquear=False):
        qs = self._query()
        if bloquear:
            qs = qs.select_for_update(of=("self",))
        return self._pedido(qs.filter(pk=pedido_id).first(), completo=True)

    def pedido_por_clave(self, clave):
        return self._pedido(
            self._query().filter(clave_idempotencia=clave).first(), completo=True
        )

    def crear(self, datos, usuario_id, ahora):
        temporal = f"TMP-{uuid.uuid4().hex[:20]}"
        pedido = ModeloPedidoVenta.objects.create(
            codigo=temporal, cliente_id=datos.get("cliente_id"), fecha_hora_entrega=datos.get("fecha_hora_entrega"),
            observaciones=datos.get("observaciones", ""), creado_por_id=usuario_id, actualizado_por_id=usuario_id,
            clave_idempotencia=datos["clave_idempotencia"], huella_solicitud=datos["huella_solicitud"],
        )
        pedido.codigo = f"PED-{ahora.year}-{pedido.pk:06d}"
        pedido.save(update_fields=["codigo"])
        self._crear_lineas(pedido.pk, datos.get("lineas", []))
        self.reemplazar_preparadores(pedido.pk, datos.get("preparador_ids", []), usuario_id, ahora)
        self._historial(pedido.pk, "creacion", "", "borrador", "Pedido creado en borrador.", usuario_id, ahora)
        return self.obtener(pedido.pk)

    def reemplazar_borrador(self, pedido_id, datos, usuario_id):
        ModeloPedidoVenta.objects.filter(pk=pedido_id).update(
            cliente_id=datos.get("cliente_id"), fecha_hora_entrega=datos.get("fecha_hora_entrega"),
            observaciones=datos.get("observaciones", ""), actualizado_por_id=usuario_id,
        )
        ModeloDetallePedidoVenta.objects.filter(producto_pedido__pedido_id=pedido_id).delete()
        ModeloProductoPedidoVenta.objects.filter(pedido_id=pedido_id).delete()
        self._crear_lineas(pedido_id, datos.get("lineas", []))

    @staticmethod
    def _crear_lineas(pedido_id, lineas):
        productos = {
            producto_id: ModeloProductoPedidoVenta.objects.create(
                pedido_id=pedido_id, producto_id=producto_id,
            )
            for producto_id in sorted({linea["producto_id"] for linea in lineas})
        }
        ModeloDetallePedidoVenta.objects.bulk_create([
            ModeloDetallePedidoVenta(
                producto_pedido=productos[l["producto_id"]],
                presentacion_solicitada_id=l["presentacion_id"],
                cantidad_solicitada_original=l["cantidad"], cantidad_vigente=l["cantidad"],
            ) for l in lineas
        ])

    def confirmar(self, pedido_id, snapshots, usuario_id, ahora):
        for detalle_id, snapshot in snapshots.items():
            ModeloDetallePedidoVenta.objects.filter(
                pk=detalle_id, producto_pedido__pedido_id=pedido_id,
            ).update(
                factor_base_snapshot=snapshot["factor"], cantidad_base_reservada=snapshot["cantidad_base"],
                precio_unitario_base_snapshot=snapshot["precio_base"],
            )
        ModeloPedidoVenta.objects.filter(pk=pedido_id).update(
            estado="pendiente_preparacion", fecha_confirmacion=ahora, actualizado_por_id=usuario_id,
        )
        self._historial(pedido_id, "confirmacion", "borrador", "pendiente_preparacion", "Stock reservado y pedido enviado a preparación.", usuario_id, ahora)

    def cancelar(self, pedido_id, motivo, usuario_id, ahora):
        pedido = ModeloPedidoVenta.objects.get(pk=pedido_id)
        anterior = pedido.estado
        pedido.estado = "cancelado"
        pedido.cancelado_por_id = usuario_id
        pedido.fecha_cancelacion = ahora
        pedido.motivo_cancelacion = motivo
        pedido.actualizado_por_id = usuario_id
        pedido.save(update_fields=["estado", "cancelado_por", "fecha_cancelacion", "motivo_cancelacion", "actualizado_por", "fecha_actualizacion"])
        self._historial(pedido_id, "cancelacion", anterior, "cancelado", motivo, usuario_id, ahora)

    def reemplazar_preparadores(self, pedido_id, usuario_ids, usuario_id, ahora):
        actuales = {a.usuario_id: a for a in ModeloPedidoPreparador.objects.filter(pedido_id=pedido_id, activo=True)}
        nuevos = set(usuario_ids)
        cambiaron = set(actuales) != nuevos
        for uid, asignacion in actuales.items():
            if uid not in nuevos:
                asignacion.activo = False
                asignacion.fecha_retiro = ahora
                asignacion.retirado_por_id = usuario_id
                asignacion.save(update_fields=["activo", "fecha_retiro", "retirado_por"])
        for uid in nuevos - set(actuales):
            ModeloPedidoPreparador.objects.create(pedido_id=pedido_id, usuario_id=uid, asignado_por_id=usuario_id, fecha_asignacion=ahora)
        if cambiaron:
            estado = ModeloPedidoVenta.objects.only("estado").get(pk=pedido_id).estado
            self._historial(pedido_id, "asignacion_preparadores", estado, estado, f"Preparadores activos: {','.join(map(str, sorted(nuevos))) or 'ninguno'}.", usuario_id, ahora)

    def reservado_producto(self, producto_id, excluir_pedido_id=None):
        qs = ModeloDetallePedidoVenta.objects.filter(
            producto_pedido__producto_id=producto_id,
            producto_pedido__pedido__estado__in=ESTADOS_CON_RESERVA,
        )
        if excluir_pedido_id:
            qs = qs.exclude(producto_pedido__pedido_id=excluir_pedido_id)
        return qs.aggregate(total=Sum("cantidad_base_reservada"))["total"] or 0

    def progreso_producto(self, pedido_id, producto_id):
        return ModeloEventoPreparacion.objects.filter(
            producto_pedido__pedido_id=pedido_id,
            producto_pedido__producto_id=producto_id,
        ).aggregate(total=Sum("delta_cantidad_base"))["total"] or 0

    def asignacion_producto(self, pedido_id, producto_id):
        asignacion = ModeloAsignacionProductoPreparacion.objects.select_related(
            "usuario", "producto_pedido",
        ).filter(
            producto_pedido__pedido_id=pedido_id,
            producto_pedido__producto_id=producto_id,
            activo=True,
        ).first()
        return self._asignacion_producto(asignacion)

    def tomar_producto(self, pedido_id, producto_id, usuario_id, ahora):
        producto_pedido = ModeloProductoPedidoVenta.objects.get(
            pedido_id=pedido_id, producto_id=producto_id,
        )
        asignacion = ModeloAsignacionProductoPreparacion.objects.create(
            producto_pedido=producto_pedido, usuario_id=usuario_id,
            fecha_asignacion=ahora,
        )
        estado = ModeloPedidoVenta.objects.only("estado").get(pk=pedido_id).estado
        self._historial(
            pedido_id, "toma_producto", estado, estado,
            f"Producto #{producto_id} tomado para preparaciÃ³n.", usuario_id, ahora,
        )
        return self._asignacion_producto(
            ModeloAsignacionProductoPreparacion.objects.select_related(
                "usuario", "producto_pedido",
            ).get(pk=asignacion.pk),
        )

    def liberar_producto(self, pedido_id, producto_id, usuario_id, ahora, motivo):
        asignacion = ModeloAsignacionProductoPreparacion.objects.filter(
            producto_pedido__pedido_id=pedido_id,
            producto_pedido__producto_id=producto_id,
            activo=True,
        ).first()
        if not asignacion:
            return None
        asignacion.activo = False
        asignacion.fecha_liberacion = ahora
        asignacion.liberado_por_id = usuario_id
        asignacion.motivo_liberacion = motivo
        asignacion.save(update_fields=["activo", "fecha_liberacion", "liberado_por", "motivo_liberacion"])
        estado = ModeloPedidoVenta.objects.only("estado").get(pk=pedido_id).estado
        self._historial(
            pedido_id, "liberacion_producto", estado, estado,
            f"Producto #{producto_id} liberado ({motivo}).", usuario_id, ahora,
        )
        return self._asignacion_producto(asignacion)

    def evento_por_clave(self, clave):
        return self._evento(ModeloEventoPreparacion.objects.filter(clave_idempotencia=clave).first())

    def registrar_evento(self, datos):
        pedido_id = datos.pop("pedido_id")
        producto_id = datos.pop("producto_id")
        datos["producto_pedido_id"] = ModeloProductoPedidoVenta.objects.only("pk").get(
            pedido_id=pedido_id, producto_id=producto_id,
        ).pk
        evento = ModeloEventoPreparacion.objects.create(**datos)
        pedido = ModeloPedidoVenta.objects.get(pk=pedido_id)
        if pedido.estado == "pendiente_preparacion" and datos["delta_cantidad_base"] > 0:
            pedido.estado = "en_preparacion"
            pedido.save(update_fields=["estado", "fecha_actualizacion"])
            self._historial(pedido.pk, "inicio_preparacion", "pendiente_preparacion", "en_preparacion", "Se registró la primera cantidad preparada.", datos["usuario_id"], datos["fecha_hora"])
        return self._evento(evento)

    def obtener_evento(self, evento_id, bloquear=False):
        qs = ModeloEventoPreparacion.objects.select_related(
            "presentacion_escaneada", "producto_pedido",
        )
        if bloquear:
            qs = qs.select_for_update()
        return self._evento(qs.filter(pk=evento_id).first())

    def incidencia_abierta(self, pedido_id, producto_id):
        return ModeloIncidenciaPreparacion.objects.filter(
            producto_pedido__pedido_id=pedido_id,
            producto_pedido__producto_id=producto_id,
            estado="abierta",
        ).exists()

    def crear_incidencia(self, datos):
        pedido_id = datos.pop("pedido_id")
        producto_id = datos.pop("producto_id")
        datos["producto_pedido_id"] = ModeloProductoPedidoVenta.objects.only("pk").get(
            pedido_id=pedido_id, producto_id=producto_id,
        ).pk
        i = ModeloIncidenciaPreparacion.objects.create(**datos)
        return self._incidencia(i)

    def obtener_incidencia(self, incidencia_id, bloquear=False):
        qs = ModeloIncidenciaPreparacion.objects.select_related(
            "producto_pedido__pedido", "producto_pedido__producto",
        )
        if bloquear:
            qs = qs.select_for_update()
        return self._incidencia(qs.filter(pk=incidencia_id).first())

    def resolver_incidencia(self, incidencia_id, resolucion, usuario_id, ahora):
        ModeloIncidenciaPreparacion.objects.filter(pk=incidencia_id).update(estado="resuelta", resolucion=resolucion, resuelta_por_id=usuario_id, fecha_resolucion=ahora)

    def ajustar_detalle(self, detalle_id, nueva_cantidad, cantidad_base, usuario_id, ahora):
        detalle = ModeloDetallePedidoVenta.objects.select_related(
            "producto_pedido__pedido",
        ).get(pk=detalle_id)
        anterior = detalle.cantidad_vigente
        detalle.cantidad_vigente = nueva_cantidad
        detalle.cantidad_base_reservada = cantidad_base
        detalle.save(update_fields=["cantidad_vigente", "cantidad_base_reservada"])
        pedido = detalle.producto_pedido.pedido
        self._historial(pedido.pk, "ajuste_faltante", pedido.estado, pedido.estado, f"Detalle #{detalle_id}: {anterior} -> {nueva_cantidad} por faltante.", usuario_id, ahora)

    def marcar_preparado(self, pedido_id, usuario_id, ahora):
        pedido = ModeloPedidoVenta.objects.get(pk=pedido_id)
        anterior = pedido.estado
        pedido.estado = "preparado"
        pedido.fecha_preparado = ahora
        pedido.actualizado_por_id = usuario_id
        pedido.save(update_fields=["estado", "fecha_preparado", "actualizado_por", "fecha_actualizacion"])
        self._historial(pedido_id, "preparado", anterior, "preparado", "Preparación completada con cantidades exactas.", usuario_id, ahora)

    @staticmethod
    def _historial(pedido_id, evento, anterior, nuevo, detalle, usuario_id, ahora):
        ModeloHistorialPedidoVenta.objects.create(pedido_id=pedido_id, evento=evento, estado_anterior=anterior, estado_nuevo=nuevo, detalle=detalle, usuario_id=usuario_id, fecha_hora=ahora)

    @staticmethod
    def _asignacion_producto(m):
        if not m:
            return None
        return {
            "id_asignacion": m.pk,
            "pedido_id": m.producto_pedido.pedido_id,
            "producto_id": m.producto_pedido.producto_id,
            "usuario_id": m.usuario_id, "nombre_completo": m.usuario.nombre_completo,
            "username": m.usuario.username, "fecha_asignacion": m.fecha_asignacion,
            "activo": m.activo,
        }

    @staticmethod
    def _evento(m):
        if not m:
            return None
        return {
            "id_evento": m.pk,
            "pedido_id": m.producto_pedido.pedido_id,
            "producto_id": m.producto_pedido.producto_id,
            "presentacion_id": m.presentacion_escaneada_id, "presentacion_nombre": getattr(m.presentacion_escaneada, "nombre", ""),
            "tipo": m.tipo, "codigo_leido": m.codigo_leido, "cantidad_presentacion": m.cantidad_presentacion,
            "factor_base_snapshot": m.factor_base_snapshot, "delta_cantidad_base": m.delta_cantidad_base,
            "evento_revertido_id": m.evento_revertido_id, "usuario_id": m.usuario_id,
            "fecha_hora": m.fecha_hora, "observacion": m.observacion,
            "clave_idempotencia": m.clave_idempotencia, "huella_solicitud": m.huella_solicitud,
            "tiene_reversion": ModeloEventoPreparacion.objects.filter(evento_revertido_id=m.pk).exists(),
        }

    @staticmethod
    def _incidencia(m):
        if not m:
            return None
        return {
            "id_incidencia": m.pk,
            "pedido_id": m.producto_pedido.pedido_id,
            "producto_id": m.producto_pedido.producto_id,
            "producto_nombre": m.producto_pedido.producto.nombre, "tipo": m.tipo,
            "cantidad_base_faltante": m.cantidad_base_faltante, "descripcion": m.descripcion,
            "reportado_por_id": m.reportado_por_id, "fecha_reporte": m.fecha_reporte,
            "estado": m.estado, "resuelta_por_id": m.resuelta_por_id,
            "fecha_resolucion": m.fecha_resolucion, "resolucion": m.resolucion,
        }

    def _pedido(self, m, completo):
        if not m:
            return None
        productos_pedido = list(m.productos_pedido.all())
        eventos = [
            evento
            for producto_pedido in productos_pedido
            for evento in producto_pedido.eventos_preparacion.all()
        ]
        progreso = {}
        for e in eventos:
            producto_id = e.producto_pedido.producto_id
            progreso[producto_id] = progreso.get(producto_id, 0) + e.delta_cantidad_base
        detalles = []
        total_base = 0
        for producto_pedido in productos_pedido:
            producto = producto_pedido.producto
            detalles_producto = list(producto_pedido.detalles.all())
            objetivo_producto = sum((d.cantidad_base_reservada or 0) for d in detalles_producto)
            preparado_producto = progreso.get(producto.pk, 0)
            foto = next((f.archivo_url for f in producto.fotos.all() if f.es_principal), "")
            ubicaciones = []
            for asignacion in producto.ubicaciones_inventario.all():
                actual, partes = asignacion.ubicacion, []
                while actual:
                    partes.append(actual.codigo)
                    actual = actual.padre
                ubicaciones.append("-".join(reversed(partes)))
            total_base += objetivo_producto
            for d in detalles_producto:
                objetivo = d.cantidad_base_reservada or 0
                detalles.append({
                    "id_detalle": d.pk, "producto_id": producto.pk,
                    "producto_nombre": producto.nombre,
                    "presentacion_id": d.presentacion_solicitada_id,
                    "presentacion_nombre": d.presentacion_solicitada.nombre,
                    "cantidad_original": d.cantidad_solicitada_original,
                    "cantidad_vigente": d.cantidad_vigente,
                    "factor_base": d.factor_base_snapshot,
                    "cantidad_base_reservada": d.cantidad_base_reservada,
                    "precio_base": d.precio_unitario_base_snapshot,
                    # La preparación es por producto; el avance de la agrupación
                    # no se atribuye artificialmente a una presentación concreta.
                    "cantidad_base_preparada": preparado_producto,
                    "cantidad_base_pendiente": max(objetivo_producto - preparado_producto, 0),
                    "foto_url": foto, "ubicaciones": ubicaciones,
                })
        preparadores = [{
            "id_asignacion": a.pk, "usuario_id": a.usuario_id,
            "nombre_completo": a.usuario.nombre_completo, "username": a.usuario.username,
            "activo": a.activo,
        } for a in m.asignaciones.all() if a.activo]
        asignaciones_producto = [
            self._asignacion_producto(asignacion)
            for producto_pedido in productos_pedido
            for asignacion in producto_pedido.asignaciones_preparacion.all()
            if asignacion.activo
        ]
        preparado_total = sum(max(v, 0) for v in progreso.values())
        resultado = {
            "id_pedido": m.pk, "codigo": m.codigo, "estado": m.estado,
            "clave_idempotencia": m.clave_idempotencia,
            "huella_solicitud": m.huella_solicitud,
            "cliente_id": m.cliente_id, "cliente_nombre": m.cliente.nombre_completo if m.cliente else "Sin cliente",
            "fecha_hora_entrega": m.fecha_hora_entrega, "observaciones": m.observaciones,
            "fecha_creacion": m.fecha_creacion, "fecha_confirmacion": m.fecha_confirmacion,
            "fecha_preparado": m.fecha_preparado, "motivo_cancelacion": m.motivo_cancelacion,
            "creado_por": m.creado_por.nombre_completo, "detalles": detalles,
            "preparadores": preparadores, "total_lineas": len(detalles), "total_base": total_base,
            "asignaciones_productos": asignaciones_producto,
            "preparado_base": preparado_total,
            "progreso_porcentaje": 0 if not total_base else min(100, round(preparado_total * 100 / total_base)),
            "atrasado": bool(m.fecha_hora_entrega and m.fecha_hora_entrega < timezone.now() and m.estado not in ["preparado", "cancelado", "convertido_venta"]),
        }
        if completo:
            resultado["eventos"] = [{**self._evento(e), "usuario_nombre": e.usuario.nombre_completo} for e in eventos]
            resultado["incidencias"] = [
                self._incidencia(incidencia)
                for producto_pedido in productos_pedido
                for incidencia in producto_pedido.incidencias_preparacion.all()
            ]
            resultado["historial"] = [{"evento": h.evento, "estado_anterior": h.estado_anterior, "estado_nuevo": h.estado_nuevo, "detalle": h.detalle, "usuario": h.usuario.nombre_completo, "fecha_hora": h.fecha_hora} for h in m.historial.all()]
        return resultado
