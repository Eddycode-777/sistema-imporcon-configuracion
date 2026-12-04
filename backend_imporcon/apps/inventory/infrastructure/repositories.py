from django.db import transaction
from django.db.models import BigIntegerField, Case, Count, F, IntegerField, OuterRef, Q, Subquery, Sum, When
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.inventory.domain.exceptions import ConflictoInventario
from apps.inventory.application.interfaces import IRepositorioInventario
from apps.catalog.infrastructure.models import ModeloIngresoCatalogo, ModeloProducto, ModeloVinculoCatalogoDetalle
from apps.inventory.infrastructure.models import ModeloAccionAjusteInventario, ModeloCasoInventario, ModeloConfiguracionInventario, ModeloHistorialCasoInventario, ModeloMovimientoInventario, ModeloOperacionInventario, ModeloProductoUbicacion, ModeloUbicacion
from apps.supply.infrastructure.models import ModeloLineaPedido


class RepositorioInventario(IRepositorioInventario):
    def __init__(self, notificador_stock=None):
        self.notificador_stock = notificador_stock

    def asegurar_configuracion(self, producto_id):
        return ModeloConfiguracionInventario.objects.get_or_create(producto_id=producto_id)[0]

    def resumen_producto(self, producto_id):
        config = ModeloConfiguracionInventario.objects.filter(producto_id=producto_id).first()
        apertura_id = config.operacion_apertura_id if config else None
        minimo = config.stock_minimo_base if config else None
        saldo = self._saldo(producto_id) if apertura_id else None
        return {"producto_id": producto_id, "apertura_confirmada": apertura_id is not None, "operacion_apertura_id": apertura_id, "saldo_base": saldo, "stock_minimo_base": minimo, "en_minimo": apertura_id is not None and minimo is not None and saldo <= minimo}

    def listar_existencias(self, texto=None, ubicacion_id=None, apertura=None, bajo_minimo=False, incluir_inactivos=False, con_ingresos_pendientes=False):
        qs = self._consulta_existencias(texto, ubicacion_id, apertura, bajo_minimo, incluir_inactivos, con_ingresos_pendientes)
        return self._serializar_existencias(list(qs.order_by("nombre")))

    def listar_existencias_paginadas(self, texto=None, ubicacion_id=None, apertura=None, bajo_minimo=False, incluir_inactivos=False, con_ingresos_pendientes=False, pagina=1, tamano=12):
        qs = self._consulta_existencias(texto, ubicacion_id, apertura, bajo_minimo, incluir_inactivos, con_ingresos_pendientes)
        total = qs.count()
        inicio = (pagina - 1) * tamano
        return self._serializar_existencias(list(qs.order_by("nombre")[inicio:inicio + tamano])), total

    def _consulta_existencias(self, texto, ubicacion_id, apertura, bajo_minimo, incluir_inactivos, con_ingresos_pendientes):
        saldo = ModeloMovimientoInventario.objects.filter(producto_id=OuterRef("pk")).values("producto_id").annotate(
            total=Sum(Case(When(direccion="entrada", then=F("cantidad_base")), default=-F("cantidad_base"), output_field=BigIntegerField())),
        ).values("total")[:1]
        pendientes = ModeloVinculoCatalogoDetalle.objects.filter(
            presentacion__producto_id=OuterRef("pk"), estado="vigente", catalogacion__estado="confirmada",
            catalogacion__linea_pedido__estado_cumplimiento="embarcada",
            catalogacion__linea_pedido__id_pedido__estado="confirmado",
            catalogacion__linea_pedido__id_pedido__contenedor__recepcion__estado="finalizada", ingresos__isnull=True,
        ).values("presentacion__producto_id").annotate(total=Count("pk")).values("total")[:1]
        qs=ModeloProducto.objects.select_related("categoria","configuracion_inventario").prefetch_related("presentaciones","presentaciones__codigos_presentacion","ubicaciones_inventario__ubicacion").annotate(
            saldo_calculado=Coalesce(Subquery(saldo, output_field=BigIntegerField()), 0),
            ingresos_pendientes_calculados=Coalesce(Subquery(pendientes, output_field=IntegerField()), 0),
        )
        if not incluir_inactivos: qs=qs.filter(activo=True)
        if texto: qs=qs.filter(Q(codigo_interno=texto.strip().upper())|Q(nombre__icontains=texto)|Q(categoria__nombre__icontains=texto)|Q(presentaciones__codigos_presentacion__valor__icontains=texto)).distinct()
        if ubicacion_id:
            ids=self._ubicacion_y_descendientes(ubicacion_id);qs=qs.filter(ubicaciones_inventario__ubicacion_id__in=ids).distinct()
        if apertura=="pendiente":qs=qs.filter(configuracion_inventario__operacion_apertura__isnull=True)
        elif apertura=="iniciada":qs=qs.filter(configuracion_inventario__operacion_apertura__isnull=False)
        if bajo_minimo:qs=qs.filter(configuracion_inventario__operacion_apertura__isnull=False,configuracion_inventario__stock_minimo_base__isnull=False,saldo_calculado__lte=F("configuracion_inventario__stock_minimo_base"))
        if con_ingresos_pendientes:qs=qs.filter(ingresos_pendientes_calculados__gt=0)
        return qs

    def _serializar_existencias(self, productos):
        proveedores_referencia={}
        producto_ids=[p.pk for p in productos]

        def registrar_proveedor(producto_id,linea):
            if producto_id in proveedores_referencia:
                return
            proveedor=linea.id_proveedor
            nombre=(f"{proveedor.codigo_tienda} · {proveedor.nombre}" if proveedor and proveedor.nombre else proveedor.codigo_tienda if proveedor else (linea.proveedor_texto or "").strip())
            if nombre:
                proveedores_referencia[producto_id]={"proveedor_referencia_id":linea.id_proveedor_id,"proveedor_referencia_nombre":nombre}

        lineas_referencia=ModeloLineaPedido.objects.filter(
            producto_id__in=producto_ids,
            estado_linea="activa",
        ).exclude(
            id_pedido__estado="cancelado",
        ).filter(
            Q(id_proveedor__isnull=False)|Q(proveedor_texto__isnull=False)
        ).select_related("id_proveedor").order_by("producto_id","-id_linea")
        vinculos_referencia=ModeloVinculoCatalogoDetalle.objects.filter(
            presentacion__producto_id__in=producto_ids,
            estado="vigente",
            catalogacion__linea_pedido__estado_linea="activa",
        ).exclude(
            catalogacion__linea_pedido__id_pedido__estado="cancelado",
        ).filter(
            Q(catalogacion__linea_pedido__id_proveedor__isnull=False)|Q(catalogacion__linea_pedido__proveedor_texto__isnull=False)
        ).select_related(
            "presentacion__producto", "catalogacion__linea_pedido__id_proveedor"
        ).order_by("presentacion__producto_id","-catalogacion__linea_pedido_id")
        candidatos=[(linea.id_linea,linea.producto_id,linea) for linea in lineas_referencia]
        candidatos.extend((vinculo.catalogacion.linea_pedido_id,vinculo.presentacion.producto_id,vinculo.catalogacion.linea_pedido) for vinculo in vinculos_referencia)
        for _,producto_id,linea in sorted(candidatos,key=lambda item:item[0],reverse=True):
            registrar_proveedor(producto_id,linea)
        salida=[]
        for p in productos:
            try:config=p.configuracion_inventario
            except ModeloConfiguracionInventario.DoesNotExist:config=None
            abierto=bool(config and config.operacion_apertura_id);saldo=p.saldo_calculado if abierto else None
            minimo=config.stock_minimo_base if config else None
            en_minimo=abierto and minimo is not None and saldo<=minimo
            base=next((x for x in p.presentaciones.all() if x.presentacion_contenida_id is None),None)
            referencia=proveedores_referencia.get(p.pk,{"proveedor_referencia_id":None,"proveedor_referencia_nombre":""})
            salida.append({"producto_id":p.pk,"codigo_interno":p.codigo_interno,"nombre":p.nombre,"categoria":p.categoria.nombre,"activo":p.activo,"unidad_base":base.nombre if base else "Unidad base","apertura_confirmada":abierto,"saldo_base":saldo,"stock_minimo_base":minimo,"en_minimo":en_minimo,"ingresos_pendientes":p.ingresos_pendientes_calculados,"ubicaciones":[self._ubicacion(a.ubicacion) for a in p.ubicaciones_inventario.all()],**referencia})
        return salida

    def detalle_producto(self, producto_id):
        p=ModeloProducto.objects.select_related("categoria").prefetch_related("presentaciones","ubicaciones_inventario__ubicacion").filter(pk=producto_id).first()
        if not p:return None
        resumen=self.resumen_producto(producto_id);presentaciones=list(p.presentaciones.all());mapa={x.pk:x for x in presentaciones}
        movimientos=ModeloMovimientoInventario.objects.filter(producto_id=producto_id).select_related("operacion","operacion__responsable","presentacion").order_by("-operacion__fecha_confirmacion","-id_movimiento")
        return {**resumen,"codigo_interno":p.codigo_interno,"nombre":p.nombre,"categoria":p.categoria.nombre,"activo":p.activo,"unidad_base":next((x.nombre for x in presentaciones if x.presentacion_contenida_id is None),"Unidad base"),"presentaciones":[{"id_presentacion":x.pk,"nombre":x.nombre,"es_base":x.presentacion_contenida_id is None,"cantidad_contenida":x.cantidad_contenida,"equivalencia_base":self._factor(x,mapa),"activa":x.activa} for x in presentaciones],"ubicaciones":[self._ubicacion(a.ubicacion) for a in p.ubicaciones_inventario.all()],"movimientos":[{"id_movimiento":m.pk,"operacion_id":m.operacion_id,"tipo":m.operacion.tipo,"origen":m.operacion.origen,"referencia_origen":m.operacion.referencia_origen,"motivo":m.operacion.motivo,"direccion":m.direccion,"presentacion":m.presentacion.nombre,"cantidad_presentacion":m.cantidad_presentacion,"factor_base_aplicado":m.factor_base_aplicado,"cantidad_base":m.cantidad_base,"responsable":m.operacion.responsable.nombre_completo,"fecha":m.operacion.fecha_confirmacion} for m in movimientos]}

    def listar_compras_producto(self, producto_id):
        ingresos = ModeloIngresoCatalogo.objects.filter(
            vinculo__presentacion__producto_id=producto_id,
            operacion_inventario__isnull=False,
        ).select_related(
            "vinculo__catalogacion__linea_pedido__id_pedido",
            "vinculo__catalogacion__linea_pedido__id_proveedor",
            "vinculo__presentacion__producto",
            "recepcion",
        ).order_by("-recepcion__fecha_finalizacion", "-fecha_confirmacion", "-id_ingreso")
        salida=[]
        for ingreso in ingresos:
            linea=ingreso.vinculo.catalogacion.linea_pedido;pedido=linea.id_pedido
            proveedor=linea.id_proveedor.nombre if linea.id_proveedor_id else linea.proveedor_texto
            salida.append({
                "id_ingreso":ingreso.pk,"id_pedido":pedido.pk,"numero_pedido":pedido.numero_pedido,
                "fecha_recepcion":ingreso.recepcion.fecha_finalizacion,
                "cantidad_ingresada_base":ingreso.cantidad_utilizable_base,
                "cantidad_pedido":linea.cantidad,"unidad_pedido":linea.unidad_texto or "",
                "precio_unitario_rmb":linea.precio_unitario_rmb,"precio_fob_usd":linea.precio_fob_usd,
                "codigo_item":linea.codigo_item_excel or "","proveedor":proveedor or "",
            })
        return salida

    def configurar_producto(self, producto_id, stock_minimo_base, ubicacion_ids):
        self.asegurar_configuracion(producto_id)
        with transaction.atomic():
            config=ModeloConfiguracionInventario.objects.select_for_update().get(producto_id=producto_id);config.stock_minimo_base=stock_minimo_base;config.save(update_fields=["stock_minimo_base"])
            ModeloProductoUbicacion.objects.filter(producto_id=producto_id).exclude(ubicacion_id__in=ubicacion_ids).delete()
            existentes=set(ModeloProductoUbicacion.objects.filter(producto_id=producto_id).values_list("ubicacion_id",flat=True))
            ModeloProductoUbicacion.objects.bulk_create([ModeloProductoUbicacion(producto_id=producto_id,ubicacion_id=i) for i in ubicacion_ids if i not in existentes])
            self._sincronizar_alertas_stock([producto_id])
        return self.detalle_producto(producto_id)

    def listar_ubicaciones(self,incluir_inactivas=False):
        qs=ModeloUbicacion.objects.select_related("padre","padre__padre").annotate(total_productos=Count("productos_asignados"))
        if not incluir_inactivas:qs=qs.filter(activa=True)
        return [self._ubicacion(u) for u in qs.order_by("tipo","codigo")]

    def obtener_ubicacion(self,ubicacion_id):
        u=ModeloUbicacion.objects.select_related("padre","padre__padre").filter(pk=ubicacion_id).first();return self._ubicacion(u) if u else None

    def existe_codigo_ubicacion(self,codigo,padre_id): return ModeloUbicacion.objects.filter(codigo__iexact=codigo,padre_id=padre_id).exists()
    def crear_ubicacion(self,datos): return self._ubicacion(ModeloUbicacion.objects.create(**datos))
    def actualizar_ubicacion(self,ubicacion_id,nombre,descripcion):
        ModeloUbicacion.objects.filter(pk=ubicacion_id).update(nombre=nombre,descripcion=descripcion);return self.obtener_ubicacion(ubicacion_id)
    def ubicacion_tiene_dependencias(self,ubicacion_id): return ModeloUbicacion.objects.filter(padre_id=ubicacion_id,activa=True).exists() or ModeloProductoUbicacion.objects.filter(ubicacion_id=ubicacion_id).exists()
    def desactivar_ubicacion(self,ubicacion_id):
        ModeloUbicacion.objects.filter(pk=ubicacion_id).update(activa=False);return self.obtener_ubicacion(ubicacion_id)

    def registrar_salida(self,filas,referencia,clave,huella,usuario_id):
        producto_ids=sorted({f["producto_id"] for f in filas})
        for producto_id in producto_ids:self.asegurar_configuracion(producto_id)
        with transaction.atomic():
            configs={c.producto_id:c for c in ModeloConfiguracionInventario.objects.select_for_update().filter(producto_id__in=producto_ids).order_by("producto_id")}
            existente=ModeloOperacionInventario.objects.filter(Q(clave_idempotencia=clave)|Q(origen="ventas",referencia_origen=referencia)).first()
            if existente:
                if existente.huella_solicitud!=huella:raise ConflictoInventario("La referencia de venta ya fue aplicada con datos diferentes.")
                return self._operacion(existente)
            requeridos={p:sum(f["cantidad"]*f["factor"] for f in filas if f["producto_id"]==p) for p in producto_ids}
            for producto_id in producto_ids:
                if not configs[producto_id].operacion_apertura_id:raise ConflictoInventario("Todos los productos deben tener apertura confirmada.")
                saldo=self._saldo(producto_id)
                if requeridos[producto_id]>saldo:raise ConflictoInventario(f"Stock insuficiente para el producto {producto_id}: solicitado {requeridos[producto_id]}, disponible {saldo}.")
            op=ModeloOperacionInventario.objects.create(tipo="salida_venta",origen="ventas",referencia_origen=referencia,clave_idempotencia=clave,huella_solicitud=huella,responsable_id=usuario_id)
            ModeloMovimientoInventario.objects.bulk_create([ModeloMovimientoInventario(operacion=op,producto_id=f["producto_id"],presentacion_id=f["presentacion_id"],direccion="salida",cantidad_presentacion=f["cantidad"],factor_base_aplicado=f["factor"],cantidad_base=f["cantidad"]*f["factor"],referencia_detalle_origen=referencia) for f in filas])
            self._sincronizar_alertas_stock(producto_ids)
            return self._operacion(op)

    def obtener_operacion_por_clave(self, clave):
        op = ModeloOperacionInventario.objects.filter(clave_idempotencia=clave).first()
        return self._operacion(op) if op else None

    def obtener_operacion_por_origen(self,origen,referencia):
        op=ModeloOperacionInventario.objects.filter(origen=origen,referencia_origen=referencia).first()
        return self._operacion(op) if op else None

    def confirmar_apertura(self, producto_id, filas, clave, huella, usuario_id):
        self.asegurar_configuracion(producto_id)
        with transaction.atomic():
            config = ModeloConfiguracionInventario.objects.select_for_update().get(producto_id=producto_id)
            if config.operacion_apertura_id:
                existente = config.operacion_apertura
                if existente.clave_idempotencia == clave and existente.huella_solicitud == huella:
                    return self._operacion(existente)
                raise ConflictoInventario("El inventario de este producto ya fue abierto.")
            op = ModeloOperacionInventario.objects.create(tipo="apertura", origen="inventario", referencia_origen=f"producto:{producto_id}", clave_idempotencia=clave, huella_solicitud=huella, responsable_id=usuario_id)
            self._movimientos(op, producto_id, filas, f"apertura:{producto_id}")
            config.operacion_apertura = op; config.save(update_fields=["operacion_apertura"])
            self._sincronizar_alertas_stock([producto_id])
            return self._operacion(op)

    def registrar_ingreso(self, producto_id, filas, referencia, clave, huella, usuario_id):
        self.asegurar_configuracion(producto_id)
        with transaction.atomic():
            config = ModeloConfiguracionInventario.objects.select_for_update().get(producto_id=producto_id)
            if not config.operacion_apertura_id:
                raise ConflictoInventario("Confirme primero el stock inicial del producto.")
            existente = ModeloOperacionInventario.objects.filter(Q(clave_idempotencia=clave)|Q(origen="p3",referencia_origen=referencia)).first()
            if existente:
                if existente.huella_solicitud != huella:
                    raise ConflictoInventario("El ingreso ya fue aplicado con datos diferentes.")
                return self._operacion(existente)
            op = ModeloOperacionInventario.objects.create(tipo="ingreso_recepcion", origen="p3", referencia_origen=referencia, clave_idempotencia=clave, huella_solicitud=huella, responsable_id=usuario_id)
            self._movimientos(op, producto_id, filas, referencia)
            self._sincronizar_alertas_stock([producto_id])
            return self._operacion(op)

    @staticmethod
    def _movimientos(op, producto_id, filas, referencia):
        ModeloMovimientoInventario.objects.bulk_create([ModeloMovimientoInventario(operacion=op, producto_id=producto_id, presentacion_id=f["presentacion_id"], direccion="entrada", cantidad_presentacion=f["cantidad"], factor_base_aplicado=f["factor"], cantidad_base=f["cantidad"] * f["factor"], referencia_detalle_origen=referencia) for f in filas])

    def _sincronizar_alertas_stock(self, producto_ids):
        # bulk_create no emite post_save; se notifica una vez por producto afectado.
        if self.notificador_stock is None:
            return
        for producto_id in set(producto_ids):
            self.notificador_stock.notificar(producto_id)

    @staticmethod
    def _operacion(op):
        return {"id_operacion": op.pk, "tipo": op.tipo, "origen": op.origen, "referencia_origen": op.referencia_origen, "clave_idempotencia": op.clave_idempotencia, "huella_solicitud": op.huella_solicitud, "responsable_id": op.responsable_id, "fecha_confirmacion": op.fecha_confirmacion}

    @staticmethod
    def _saldo(producto_id):
        return ModeloMovimientoInventario.objects.filter(producto_id=producto_id).aggregate(total=Sum(Case(When(direccion="entrada",then=F("cantidad_base")),default=-F("cantidad_base"),output_field=IntegerField())))["total"] or 0

    @classmethod
    def _ubicacion(cls,u):
        partes=[];actual=u
        while actual:partes.append(actual.codigo);actual=actual.padre
        return {"id_ubicacion":u.pk,"tipo":u.tipo,"padre_id":u.padre_id,"codigo":u.codigo,"nombre":u.nombre,"descripcion":u.descripcion,"activa":u.activa,"referencia":"-".join(reversed(partes)),"total_productos":getattr(u,"total_productos",None)}

    @staticmethod
    def _factor(p,mapa):
        total=1;vistos=set()
        while p.presentacion_contenida_id is not None:
            if p.pk in vistos:return None
            vistos.add(p.pk);total*=p.cantidad_contenida;p=mapa.get(p.presentacion_contenida_id)
            if not p:return None
        return total

    @staticmethod
    def _ubicacion_y_descendientes(ubicacion_id):
        ids={ubicacion_id};pendientes=[ubicacion_id]
        while pendientes:
            nuevos=list(ModeloUbicacion.objects.filter(padre_id__in=pendientes).values_list("pk",flat=True));ids.update(nuevos);pendientes=nuevos
        return ids
