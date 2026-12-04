from django.db import transaction
from decimal import Decimal
import hashlib
import json

from django.db.models import BigIntegerField, Case, F, IntegerField, Q, Sum, Value, When
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.inventory.domain.exceptions import ConflictoInventario, NoEncontradoInventario
from apps.inventory.application.interfaces import IRepositorioAjustesInventario
from apps.inventory.infrastructure.models import (
    ModeloAccionAjusteInventario,
    ModeloCasoInventario,
    ModeloConfiguracionInventario,
    ModeloHistorialCasoInventario,
    ModeloMovimientoInventario,
    ModeloOperacionInventario,
)
from apps.catalog.domain.p3_revision import revision_conciliacion_p3
from apps.catalog.infrastructure.models import ModeloDistribucionIncidenciaCatalogo, ModeloIngresoCatalogo, ModeloPresentacion, ModeloProducto
from apps.sales.domain.constants import ESTADOS_CON_RESERVA
from apps.sales.infrastructure.models import ModeloDetallePedidoVenta
from apps.supply.infrastructure.models import ModeloIncidenciaRecepcion, ModeloRecepcionContenedor


class UnitOfWorkAjustesInventarioDjango:
    """Abre la transacción externa que incluye operación y auditoría."""

    def atomic(self):
        return transaction.atomic()


class RepositorioAjustesInventario(IRepositorioAjustesInventario):
    def listar_conciliaciones(self, estado=""):
        ingresos = ModeloIngresoCatalogo.objects.select_related("vinculo__presentacion__producto", "vinculo__catalogacion", "recepcion").order_by("-fecha_confirmacion")
        resultados = [self._conciliacion(i) for i in ingresos]
        if estado == "pendiente":
            resultados = [r for r in resultados if r["requiere_conciliacion"]]
        elif estado == "conciliada":
            resultados = [r for r in resultados if not r["requiere_conciliacion"]]
        return resultados

    def obtener_conciliacion(self, ingreso_id):
        ingreso = ModeloIngresoCatalogo.objects.select_related("vinculo__presentacion__producto", "vinculo__catalogacion", "recepcion").filter(pk=ingreso_id).first()
        return self._conciliacion(ingreso) if ingreso else None

    def confirmar_conciliacion(self, ingreso_id, revision, explicacion, clave, huella, usuario_id):
        with transaction.atomic():
            ingreso = ModeloIngresoCatalogo.objects.select_for_update().select_related("vinculo__presentacion__producto", "vinculo__catalogacion", "recepcion").get(pk=ingreso_id)
            ModeloRecepcionContenedor.objects.select_for_update().get(pk=ingreso.recepcion_id)
            repetida = self._accion_repetida(clave, huella)
            if repetida:
                return self._accion(repetida)
            actual = self._conciliacion(ingreso)
            if not actual["revision_valida"]:
                raise ConflictoInventario(actual["bloqueo"])
            if actual["revision_origen"] != revision:
                raise ConflictoInventario("La recepción cambió. Revise nuevamente la conciliación.")
            if not actual["requiere_conciliacion"]:
                raise ConflictoInventario("Esta revisión de P3 ya fue conciliada.")
            ajustes = [a for a in actual["ajustes"] if a["cantidad_base"]]
            producto_ids = sorted({a["producto_id"] for a in ajustes})
            configs = self._bloquear_productos(producto_ids) if producto_ids else {}
            for ajuste in ajustes:
                if ajuste["direccion"] == "salida":
                    self._validar_salida(configs[ajuste["producto_id"]], ajuste["producto_id"], ajuste["cantidad_base"])
            accion = ModeloAccionAjusteInventario.objects.create(
                tipo="conciliacion_recepcion", ingreso_catalogo=ingreso, motivo="conciliacion_recepcion",
                explicacion=explicacion, estado="confirmada", revision_origen=revision,
                resumen_aplicado={**actual, "huella": huella}, clave_idempotencia=clave,
                creado_por_id=usuario_id, confirmado_por_id=usuario_id, fecha_confirmacion=timezone.now(),
            )
            if ajustes:
                operacion = self._crear_operacion("conciliacion_recepcion", accion, clave, huella, usuario_id)
                bases = {p.producto_id: p for p in ModeloPresentacion.objects.filter(producto_id__in=producto_ids, presentacion_contenida__isnull=True)}
                for ajuste in ajustes:
                    base = bases[ajuste["producto_id"]]
                    fila = {"presentacion_id": base.pk, "cantidad": ajuste["cantidad_base"], "factor": 1, "cantidad_base": ajuste["cantidad_base"]}
                    self._crear_detalle(accion, operacion, ajuste["producto_id"], fila, ajuste["direccion"])
                accion.resumen_aplicado = {**actual, "huella": huella}
                accion.save(update_fields=["resumen_aplicado"])
            return self._accion(accion)

    def listar_casos(self, texto="", producto_id=None, motivo="", estado="", fecha_desde=None, fecha_hasta=None):
        return [self._caso(c, resumido=True) for c in self._consulta_casos(texto, producto_id, motivo, estado, fecha_desde, fecha_hasta)]

    def listar_casos_paginados(self, texto="", producto_id=None, motivo="", estado="", fecha_desde=None, fecha_hasta=None, pagina=1, tamano=12):
        qs = self._consulta_casos(texto, producto_id, motivo, estado, fecha_desde, fecha_hasta)
        total = qs.count()
        inicio = (pagina - 1) * tamano
        return [self._caso(c, resumido=True) for c in qs[inicio:inicio + tamano]], total

    @staticmethod
    def _consulta_casos(texto="", producto_id=None, motivo="", estado="", fecha_desde=None, fecha_hasta=None):
        qs = ModeloCasoInventario.objects.select_related("producto", "presentacion", "creado_por").prefetch_related("producto__presentaciones").annotate(
            saldo_pendiente_calculado=Coalesce(Sum(Case(
                When(acciones__estado="confirmada", acciones__operacion_inventario__movimientos__direccion="salida", then=F("acciones__operacion_inventario__movimientos__cantidad_base")),
                When(acciones__estado="confirmada", acciones__operacion_inventario__movimientos__direccion="entrada", then=-F("acciones__operacion_inventario__movimientos__cantidad_base")),
                default=Value(0), output_field=BigIntegerField(),
            )), 0),
        )
        if texto:
            qs = qs.filter(Q(producto__nombre__icontains=texto) | Q(explicacion__icontains=texto))
        if producto_id:
            qs = qs.filter(producto_id=producto_id)
        if motivo:
            qs = qs.filter(motivo=motivo)
        if estado:
            qs = qs.filter(estado=estado)
        if fecha_desde:
            qs = qs.filter(fecha_creacion__date__gte=fecha_desde)
        if fecha_hasta:
            qs = qs.filter(fecha_creacion__date__lte=fecha_hasta)
        return qs

    def obtener_caso(self, caso_id):
        caso = ModeloCasoInventario.objects.select_related("producto", "presentacion", "creado_por").prefetch_related("producto__presentaciones").filter(pk=caso_id).first()
        return self._caso(caso) if caso else None

    def crear_caso(self, producto_id, motivo, presentacion_id, cantidad, explicacion, fotografia, clave, huella, usuario_id):
        with transaction.atomic():
            ModeloProducto.objects.select_for_update().get(pk=producto_id)
            existente = ModeloCasoInventario.objects.filter(clave_idempotencia=clave).first()
            if existente:
                if existente.huella_solicitud != huella:
                    raise ConflictoInventario("La clave de idempotencia ya fue usada con datos diferentes.")
                return self.obtener_caso(existente.pk)
            caso = ModeloCasoInventario.objects.create(
                producto_id=producto_id, motivo=motivo, presentacion_id=presentacion_id,
                cantidad_reportada=cantidad, explicacion=explicacion, fotografia=fotografia,
                clave_idempotencia=clave, huella_solicitud=huella, creado_por_id=usuario_id,
            )
            ModeloHistorialCasoInventario.objects.create(caso=caso, accion="creacion", explicacion=explicacion, usuario_id=usuario_id)
        return self.obtener_caso(caso.pk)

    def actualizar_caso(self, caso_id, presentacion_id, cantidad, explicacion, fotografia, usuario_id):
        with transaction.atomic():
            caso = ModeloCasoInventario.objects.select_for_update().get(pk=caso_id)
            fotografia_anterior = caso.fotografia.name if caso.fotografia else ""
            almacenamiento = caso.fotografia.storage
            caso.presentacion_id = presentacion_id
            caso.cantidad_reportada = cantidad
            caso.explicacion = explicacion
            if fotografia is not None:
                caso.fotografia = fotografia
            caso.save()
            if fotografia is not None and fotografia_anterior and fotografia_anterior != caso.fotografia.name:
                transaction.on_commit(lambda: almacenamiento.delete(fotografia_anterior))
            ModeloHistorialCasoInventario.objects.create(caso=caso, accion="actualizacion", explicacion=explicacion, usuario_id=usuario_id)
        return self.obtener_caso(caso_id)

    def cambiar_estado(self, caso_id, estado, accion, explicacion, usuario_id):
        with transaction.atomic():
            caso = ModeloCasoInventario.objects.select_for_update().get(pk=caso_id)
            caso.estado = estado
            caso.save(update_fields=["estado", "fecha_actualizacion"])
            ModeloHistorialCasoInventario.objects.create(caso=caso, accion=accion, explicacion=explicacion, usuario_id=usuario_id)
        return self.obtener_caso(caso_id)

    def confirmar_perdida(self, caso_id, fila, explicacion, fotografia, clave, huella, usuario_id):
        with transaction.atomic():
            caso = ModeloCasoInventario.objects.select_for_update().get(pk=caso_id)
            fotografia_anterior = caso.fotografia.name if caso.fotografia else ""
            almacenamiento = caso.fotografia.storage
            repetida = self._accion_repetida(clave, huella)
            if repetida:
                return self._accion(repetida)
            if caso.estado != "pendiente":
                raise ConflictoInventario("Solo una observación pendiente puede confirmarse.")
            config = self._bloquear_producto(caso.producto_id)
            self._validar_salida(config, caso.producto_id, fila["cantidad_base"])
            accion = self._crear_accion("perdida", caso, None, None, caso.motivo, explicacion, fotografia, clave, usuario_id)
            operacion = self._crear_operacion("perdida", accion, clave, huella, usuario_id)
            self._crear_detalle(accion, operacion, caso.producto_id, fila, "salida")
            caso.presentacion_id = fila["presentacion_id"]
            caso.cantidad_reportada = fila["cantidad"]
            caso.estado = "confirmado"
            if fotografia is not None:
                caso.fotografia = fotografia
            caso.save()
            if fotografia is not None and fotografia_anterior and fotografia_anterior != caso.fotografia.name:
                transaction.on_commit(lambda: almacenamiento.delete(fotografia_anterior))
            ModeloHistorialCasoInventario.objects.create(caso=caso, accion="confirmacion_perdida", explicacion=explicacion, usuario_id=usuario_id)
            return self._accion(accion)

    def registrar_accion_caso(self, caso_id, tipo, fila, direccion, explicacion, fotografia, clave, huella, usuario_id, accion_corregida_id=None):
        with transaction.atomic():
            caso = ModeloCasoInventario.objects.select_for_update().get(pk=caso_id)
            repetida = self._accion_repetida(clave, huella)
            if repetida:
                return self._accion(repetida)
            if caso.estado != "confirmado":
                raise ConflictoInventario("El caso debe estar confirmado.")
            config = self._bloquear_producto(caso.producto_id)
            neto = self._neto_caso(caso.pk)
            if direccion == "salida":
                self._validar_salida(config, caso.producto_id, fila["cantidad_base"])
            elif fila["cantidad_base"] > neto:
                raise ConflictoInventario(f"Solo quedan {neto} unidades base por recuperar o compensar.")
            corregida = None
            if accion_corregida_id:
                corregida = ModeloAccionAjusteInventario.objects.filter(pk=accion_corregida_id, caso=caso, estado="confirmada").first()
                if not corregida:
                    raise NoEncontradoInventario("La acción a corregir no pertenece al caso.")
            accion = self._crear_accion(tipo, caso, None, corregida, tipo, explicacion, fotografia, clave, usuario_id)
            operacion = self._crear_operacion(tipo, accion, clave, huella, usuario_id)
            self._crear_detalle(accion, operacion, caso.producto_id, fila, direccion)
            ModeloHistorialCasoInventario.objects.create(caso=caso, accion=tipo, explicacion=explicacion, usuario_id=usuario_id)
            return self._accion(accion)

    def anular_caso(self, caso_id, explicacion, clave, huella, usuario_id):
        with transaction.atomic():
            caso = ModeloCasoInventario.objects.select_for_update().get(pk=caso_id)
            repetida = self._accion_repetida(clave, huella)
            if repetida:
                return self._accion(repetida)
            if caso.estado != "confirmado":
                raise ConflictoInventario("Solo un caso confirmado puede anularse.")
            self._bloquear_producto(caso.producto_id)
            neto = self._neto_caso(caso.pk)
            accion = self._crear_accion("anulacion", caso, None, None, "anulacion", explicacion, None, clave, usuario_id)
            if neto > 0:
                base = caso.producto.presentaciones.filter(presentacion_contenida__isnull=True).first()
                fila = {"presentacion_id": base.pk, "cantidad": neto, "factor": 1, "cantidad_base": neto}
                operacion = self._crear_operacion("anulacion", accion, clave, huella, usuario_id)
                self._crear_detalle(accion, operacion, caso.producto_id, fila, "entrada")
            else:
                accion.resumen_aplicado = {"diferencia_base": 0, "resultado": "sin_movimiento", "huella": huella}
                accion.save(update_fields=["resumen_aplicado"])
            caso.estado = "anulado"
            caso.save(update_fields=["estado", "fecha_actualizacion"])
            ModeloHistorialCasoInventario.objects.create(caso=caso, accion="anulacion", explicacion=explicacion, usuario_id=usuario_id)
            return self._accion(accion)

    def registrar_correccion(self, operacion_origen_id, filas, explicacion, fotografia, clave, huella, usuario_id):
        producto_ids = sorted({f["producto_id"] for f in filas})
        with transaction.atomic():
            configs = self._bloquear_productos(producto_ids)
            repetida = self._accion_repetida(clave, huella)
            if repetida:
                return self._accion(repetida)
            origen = ModeloOperacionInventario.objects.select_for_update().filter(pk=operacion_origen_id).first()
            if not origen:
                raise NoEncontradoInventario("La operación de origen no existe.")
            salidas = {producto_id: sum(f["cantidad_base"] for f in filas if f["producto_id"] == producto_id and f["direccion"] == "salida") for producto_id in producto_ids}
            for producto_id, cantidad in salidas.items():
                if cantidad:
                    self._validar_salida(configs[producto_id], producto_id, cantidad)
            accion = self._crear_accion("correccion", None, origen, None, "error_registro", explicacion, fotografia, clave, usuario_id)
            operacion = self._crear_operacion("correccion", accion, clave, huella, usuario_id)
            for fila in filas:
                self._crear_detalle(accion, operacion, fila["producto_id"], fila, fila["direccion"])
            return self._accion(accion)

    def registrar_aumento(self, producto_id, fila, explicacion, clave, huella, usuario_id):
        with transaction.atomic():
            self._bloquear_producto(producto_id)
            repetida = self._accion_repetida(clave, huella)
            if repetida:
                return self._accion(repetida)
            accion = self._crear_accion(
                "ajuste_entrada", None, None, None, "aumento_manual",
                explicacion, None, clave, usuario_id,
            )
            operacion = self._crear_operacion(
                "ajuste_entrada", accion, clave, huella, usuario_id
            )
            self._crear_detalle(accion, operacion, producto_id, fila, "entrada")
            return self._accion(accion)

    def obtener_operacion(self, operacion_id):
        op = ModeloOperacionInventario.objects.prefetch_related("movimientos").filter(pk=operacion_id).first()
        return {"id_operacion": op.pk, "tipo": op.tipo, "origen": op.origen, "referencia_origen": op.referencia_origen, "producto_ids": sorted({m.producto_id for m in op.movimientos.all()})} if op else None

    def _bloquear_producto(self, producto_id):
        return self._bloquear_productos([producto_id])[producto_id]

    @staticmethod
    def _bloquear_productos(producto_ids):
        configs = {c.producto_id: c for c in ModeloConfiguracionInventario.objects.select_for_update().filter(producto_id__in=producto_ids).order_by("producto_id")}
        if len(configs) != len(producto_ids) or any(not c.operacion_apertura_id for c in configs.values()):
            raise ConflictoInventario("Todos los productos deben tener el stock inicial confirmado.")
        return configs

    def _validar_salida(self, config, producto_id, cantidad):
        saldo = self._saldo(producto_id)
        if cantidad > saldo:
            raise ConflictoInventario(f"Stock insuficiente: se requieren {cantidad} unidades base y hay {saldo}.")
        reservado = ModeloDetallePedidoVenta.objects.filter(
            producto_pedido__producto_id=producto_id,
            producto_pedido__pedido__estado__in=ESTADOS_CON_RESERVA,
        ).aggregate(total=Sum("cantidad_base_reservada"))["total"] or 0
        saldo_resultante = saldo - cantidad
        if saldo_resultante < reservado:
            raise ConflictoInventario(
                f"La pérdida dejaría {saldo_resultante} unidades base, pero {reservado} están reservadas en pedidos. "
                "Cancele o resuelva los pedidos relacionados antes de confirmar la pérdida."
            )

    @staticmethod
    def _crear_accion(tipo, caso, origen, corregida, motivo, explicacion, fotografia, clave, usuario_id):
        return ModeloAccionAjusteInventario.objects.create(
            tipo=tipo, caso=caso, operacion_origen=origen, accion_corregida=corregida,
            motivo=motivo, explicacion=explicacion, fotografia=fotografia,
            clave_idempotencia=clave, creado_por_id=usuario_id, confirmado_por_id=usuario_id,
            fecha_confirmacion=timezone.now(), estado="confirmada",
        )

    @staticmethod
    def _crear_operacion(tipo, accion, clave, huella, usuario_id):
        operacion = ModeloOperacionInventario.objects.create(
            tipo=tipo, origen="i2", referencia_origen=f"accion:{accion.pk}",
            clave_idempotencia=f"i2:{clave}", huella_solicitud=huella, responsable_id=usuario_id,
            motivo=accion.explicacion,
        )
        accion.operacion_inventario = operacion
        accion.save(update_fields=["operacion_inventario"])
        return operacion

    @staticmethod
    def _crear_detalle(accion, operacion, producto_id, fila, direccion):
        movimiento = ModeloMovimientoInventario.objects.create(
            operacion=operacion, producto_id=producto_id, presentacion_id=fila["presentacion_id"],
            direccion=direccion, cantidad_presentacion=fila["cantidad"],
            factor_base_aplicado=fila["factor"], cantidad_base=fila["cantidad_base"],
            referencia_detalle_origen=f"accion:{accion.pk}",
        )
        accion.resumen_aplicado = {"detalles": [
            {"producto_id": d.producto_id, "direccion": d.direccion, "cantidad_base": d.cantidad_base}
            for d in operacion.movimientos.all()
        ]}
        accion.save(update_fields=["resumen_aplicado"])

    @staticmethod
    def _accion_repetida(clave, huella):
        accion = ModeloAccionAjusteInventario.objects.filter(clave_idempotencia=clave).first()
        if accion:
            operacion = accion.operacion_inventario
            huella_guardada = operacion.huella_solicitud if operacion else accion.resumen_aplicado.get("huella")
            if huella_guardada and huella_guardada != huella:
                raise ConflictoInventario("La clave de idempotencia ya fue usada con datos diferentes.")
        return accion

    @staticmethod
    def _saldo(producto_id):
        return ModeloMovimientoInventario.objects.filter(producto_id=producto_id).aggregate(
            total=Sum(Case(When(direccion="entrada", then=F("cantidad_base")), default=-F("cantidad_base"), output_field=IntegerField()))
        )["total"] or 0

    @staticmethod
    def _neto_caso(caso_id):
        return ModeloMovimientoInventario.objects.filter(operacion__accion_ajuste__caso_id=caso_id, operacion__accion_ajuste__estado="confirmada").aggregate(
            total=Sum(Case(When(direccion="salida", then=F("cantidad_base")), default=-F("cantidad_base"), output_field=IntegerField()))
        )["total"] or 0

    def _caso(self, caso, resumido=False):
        presentacion_base = next((p for p in caso.producto.presentaciones.all() if p.presentacion_contenida_id is None), None)
        datos = {
            "id_caso": caso.pk, "producto_id": caso.producto_id, "producto_nombre": caso.producto.nombre,
            "unidad_base": presentacion_base.nombre if presentacion_base else "unidad",
            "motivo": caso.motivo, "estado": caso.estado, "presentacion_id": caso.presentacion_id,
            "presentacion_nombre": caso.presentacion.nombre if caso.presentacion else None,
            "cantidad_reportada": caso.cantidad_reportada, "explicacion": caso.explicacion,
            "fotografia_url": caso.fotografia.url if caso.fotografia else None,
            "creado_por": caso.creado_por.nombre_completo, "fecha_creacion": caso.fecha_creacion,
            "saldo_pendiente_base": getattr(caso, "saldo_pendiente_calculado", None),
        }
        if datos["saldo_pendiente_base"] is None:
            datos["saldo_pendiente_base"] = self._neto_caso(caso.pk)
        if resumido:
            return datos
        datos["acciones"] = [self._accion(a) for a in caso.acciones.select_related("operacion_inventario", "confirmado_por").prefetch_related("operacion_inventario__movimientos__presentacion").all()]
        datos["historial"] = [{"accion": h.accion, "explicacion": h.explicacion, "usuario": h.usuario.nombre_completo, "fecha": h.fecha} for h in caso.historial.select_related("usuario").all()]
        return datos

    def _conciliacion(self, ingreso):
        producto_id = ingreso.vinculo.presentacion.producto_id
        linea_id = ingreso.vinculo.catalogacion.linea_pedido_id
        recepcion = ingreso.recepcion
        catalogacion = ingreso.vinculo.catalogacion
        revision = revision_conciliacion_p3(
            recepcion.fecha_finalizacion, catalogacion.fecha_confirmacion,
            ingreso.vinculo_id, producto_id, ingreso.vinculo.presentacion_id,
            ingreso.vinculo.cantidad_referencia_base,
        )
        incidencias = list(ModeloIncidenciaRecepcion.objects.filter(id_recepcion=recepcion, id_linea_id=linea_id, estado_registro="vigente"))
        distribuciones = {d.incidencia_id: d for d in ModeloDistribucionIncidenciaCatalogo.objects.select_related("presentacion_interpretada").filter(vinculo=ingreso.vinculo, incidencia__estado_registro="vigente")}
        incompletas = [i for i in incidencias if i.piezas_afectadas is None or i.piezas_recuperadas is None or i.pk not in distribuciones or distribuciones[i.pk].presentacion_interpretada.producto_id != producto_id]
        referencia = ingreso.vinculo.cantidad_referencia_base
        revision_valida = recepcion.estado == "finalizada" and catalogacion.estado == "confirmada" and referencia is not None and not incompletas
        utilizable = None
        bloqueo = ""
        if recepcion.estado != "finalizada":
            bloqueo = "La recepción debe finalizarse nuevamente antes de conciliar."
        elif catalogacion.estado != "confirmada":
            bloqueo = "La vinculación corregida debe confirmarse nuevamente en P3."
        elif referencia is None or incompletas:
            bloqueo = "Faltan cantidades o conversiones de incidencias por revisar en P3."
        else:
            perdida = sum((Decimal(d.afectadas_base) - Decimal(d.recuperadas_base) for d in distribuciones.values()), Decimal("0"))
            utilizable = Decimal(referencia) - perdida
            if utilizable < 0 or utilizable != utilizable.to_integral_value():
                revision_valida = False
                bloqueo = "La cantidad utilizable debe resultar en unidades base enteras y no negativas."
        original = ingreso.revision_aplicada.get("vinculo", {}) if isinstance(ingreso.revision_aplicada, dict) else {}
        producto_original_id = int(original.get("producto_id") or producto_id)
        aplicado_por_producto = {producto_original_id: Decimal(ingreso.cantidad_utilizable_base)}
        for accion in ingreso.conciliaciones_inventario.filter(estado="confirmada").select_related("operacion_inventario").prefetch_related("operacion_inventario__movimientos"):
            for detalle in accion.operacion_inventario.movimientos.all() if accion.operacion_inventario_id else []:
                signo = Decimal("1") if detalle.direccion == "entrada" else Decimal("-1")
                aplicado_por_producto[detalle.producto_id] = aplicado_por_producto.get(detalle.producto_id, Decimal("0")) + signo * Decimal(detalle.cantidad_base)
        deseado_por_producto = {producto_id: utilizable} if revision_valida else {}
        ids_ajuste = sorted(set(aplicado_por_producto) | set(deseado_por_producto))
        nombres = {p.pk: p.nombre for p in ModeloProducto.objects.filter(pk__in=ids_ajuste)}
        ajustes = []
        for pid in ids_ajuste:
            diferencia_producto = deseado_por_producto.get(pid, Decimal("0")) - aplicado_por_producto.get(pid, Decimal("0"))
            if diferencia_producto:
                ajustes.append({"producto_id": pid, "producto_nombre": nombres.get(pid, str(pid)), "direccion": "entrada" if diferencia_producto > 0 else "salida", "cantidad_base": abs(int(diferencia_producto))})
        aplicado = aplicado_por_producto.get(producto_id, Decimal("0"))
        diferencia = int(utilizable - aplicado) if revision_valida else None
        ultima = ingreso.conciliaciones_inventario.filter(estado="confirmada", revision_origen=revision).order_by("-fecha_confirmacion").first()
        cambio_origen = bool(
            (recepcion.fecha_finalizacion and recepcion.fecha_finalizacion > ingreso.fecha_confirmacion)
            or (catalogacion.fecha_confirmacion and catalogacion.fecha_confirmacion > ingreso.fecha_confirmacion)
            or producto_original_id != producto_id
        )
        requiere = revision_valida and bool(ajustes or not ultima) and cambio_origen
        return {
            "ingreso_id": ingreso.pk, "producto_id": producto_id, "producto_nombre": ingreso.vinculo.presentacion.producto.nombre,
            "producto_original_id": producto_original_id, "producto_original_nombre": nombres.get(producto_original_id, ingreso.vinculo.presentacion.producto.nombre),
            "recepcion_id": recepcion.pk, "estado_recepcion": recepcion.estado,
            "cantidad_original_base": int(Decimal(ingreso.cantidad_utilizable_base)),
            "cantidad_corregida_base": int(utilizable) if utilizable is not None and utilizable == utilizable.to_integral_value() else None,
            "cantidad_neta_aplicada_base": int(aplicado), "diferencia_base": diferencia,
            "aplicado_por_producto": [{"producto_id": pid, "producto_nombre": nombres.get(pid, str(pid)), "cantidad_base": int(cantidad)} for pid, cantidad in sorted(aplicado_por_producto.items())],
            "ajustes": ajustes,
            "revision_origen": revision, "revision_valida": revision_valida, "bloqueo": bloqueo,
            "requiere_conciliacion": bool(requiere), "ultima_accion_id": ultima.pk if ultima else None,
        }

    @staticmethod
    def _accion(accion):
        return {
            "id_accion": accion.pk, "tipo": accion.tipo, "caso_id": accion.caso_id,
            "operacion_origen_id": accion.operacion_origen_id, "accion_corregida_id": accion.accion_corregida_id,
            "ingreso_catalogo_id": accion.ingreso_catalogo_id, "motivo": accion.motivo,
            "explicacion": accion.explicacion, "estado": accion.estado,
            "operacion_inventario_id": accion.operacion_inventario_id,
            "resumen_aplicado": accion.resumen_aplicado, "fecha_confirmacion": accion.fecha_confirmacion,
            "detalles": [{"producto_id": d.producto_id, "presentacion_id": d.presentacion_id,
                          "presentacion_nombre": d.presentacion.nombre, "direccion": d.direccion,
                          "cantidad_presentacion": d.cantidad_presentacion, "factor_base_aplicado": d.factor_base_aplicado,
                          "cantidad_base": d.cantidad_base} for d in (accion.operacion_inventario.movimientos.all() if accion.operacion_inventario_id else [])],
        }
