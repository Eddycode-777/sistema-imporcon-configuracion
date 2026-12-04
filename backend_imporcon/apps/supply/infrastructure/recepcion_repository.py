from decimal import Decimal

from apps.supply.application.reception_interfaces import IRepositorioRecepcion
from apps.supply.infrastructure.models import (
    ModeloHistorialRecepcion, ModeloIncidenciaRecepcion, ModeloLineaPedido,
    ModeloRecepcionContenedor,
)
from apps.supply.domain.recepcion_exceptions import DatoRecepcionInvalidoError, RecepcionNoEditableError


def _jsonable(valor):
    if isinstance(valor, Decimal):
        return str(valor)
    if hasattr(valor, "isoformat"):
        return valor.isoformat()
    return valor


def _valores(incidencia):
    campos = ("tipo", "id_linea_id", "cajas_afectadas", "piezas_afectadas",
              "piezas_recuperadas", "nota", "estado_resolucion", "estado_registro")
    return {campo: _jsonable(getattr(incidencia, campo)) for campo in campos}


class RepositorioRecepcion(IRepositorioRecepcion):
    def bloquear(self, id_recepcion):
        return ModeloRecepcionContenedor.objects.select_for_update().get(
            pk=id_recepcion
        )

    def id_por_pedido(self, id_pedido):
        return ModeloRecepcionContenedor.objects.filter(id_contenedor__id_pedido_id=id_pedido).values_list("pk", flat=True).first()

    def _modelo(self, id_recepcion):
        return ModeloRecepcionContenedor.objects.select_related("id_contenedor__id_pedido").filter(pk=id_recepcion).first()

    def obtener(self, id_recepcion):
        recepcion = self._modelo(id_recepcion)
        if not recepcion:
            return None
        pedido = recepcion.id_contenedor.id_pedido
        embarcadas = list(pedido.lineas.filter(es_detalle_excel=True, estado_cumplimiento="embarcada").select_related("id_grupo_carton"))
        total = Decimal("0")
        incompleto = False
        grupos = {}
        for linea in embarcadas:
            if linea.id_grupo_carton_id:
                grupos[linea.id_grupo_carton_id] = linea.id_grupo_carton
            elif linea.cartones is None:
                incompleto = True
            else:
                total += linea.cartones
        for grupo in grupos.values():
            if grupo.cartones is None:
                incompleto = True
            else:
                total += grupo.cartones
        esperadas = None if incompleto else total
        diferencia = None if esperadas is None or recepcion.cajas_contadas is None else Decimal(recepcion.cajas_contadas) - esperadas
        incidencias = list(recepcion.incidencias.select_related("id_linea", "usuario").all())
        from apps.catalog.infrastructure.models import ModeloIngresoCatalogo
        lineas_con_ingreso = set(ModeloIngresoCatalogo.objects.filter(
            vinculo__catalogacion__linea_pedido_id__in=[i.id_linea_id for i in incidencias if i.id_linea_id]
        ).values_list("vinculo__catalogacion__linea_pedido_id", flat=True))
        vigentes = [i for i in incidencias if i.estado_registro == "vigente"]
        informativas = pedido.lineas.filter(es_detalle_excel=True, estado_cumplimiento__in=["en_bodega", "no_entregada"])
        resumen_catalogo = []
        for linea in embarcadas:
            relacionadas = [i for i in vigentes if i.id_linea_id == linea.pk]
            conocidas = sum((i.piezas_afectadas - i.piezas_recuperadas for i in relacionadas
                             if i.piezas_afectadas is not None and i.piezas_recuperadas is not None), Decimal("0"))
            resumen_catalogo.append({"linea_pedido_id": linea.pk, "codigo_item_excel": linea.codigo_item_excel,
                "descripcion": linea.descripcion_nueva, "cantidad_esperada": str(linea.cantidad),
                "unidad_texto": linea.unidad_texto, "piezas_perdidas_conocidas": str(conocidas),
                "perdida_parcial": any(i.piezas_afectadas is None or i.piezas_recuperadas is None for i in relacionadas)})
        return {
            "id_recepcion": recepcion.pk, "estado": recepcion.estado,
            "cajas_contadas": recepcion.cajas_contadas,
            "cajas_esperadas": str(esperadas) if esperadas is not None else None,
            "cajas_esperadas_incompletas": incompleto,
            "diferencia_cajas": str(diferencia) if diferencia is not None else None,
            "fecha_creacion": recepcion.fecha_creacion, "fecha_finalizacion": recepcion.fecha_finalizacion,
            "usuario_finalizacion_id": recepcion.usuario_finalizacion_id,
            "contenedor": {"id_contenedor": recepcion.id_contenedor_id,
                "codigo_contenedor": recepcion.id_contenedor.codigo_contenedor,
                "numero_sello": recepcion.id_contenedor.numero_sello,
                "tipo_contenedor": recepcion.id_contenedor.tipo_contenedor,
                "buque": recepcion.id_contenedor.buque,
                "puerto_origen": recepcion.id_contenedor.puerto_origen,
                "puerto_destino": recepcion.id_contenedor.puerto_destino,
                "fecha_partida": recepcion.id_contenedor.fecha_partida,
                "fecha_estimada_llegada": recepcion.id_contenedor.fecha_estimada_llegada,
                "pedido_id": pedido.pk, "numero_pedido": pedido.numero_pedido},
            "lineas_embarcadas": [self._linea(l) for l in embarcadas],
            "lineas_informativas": [self._linea(l) for l in informativas],
            "incidencias": [self._incidencia(i, lineas_con_ingreso) for i in incidencias],
            "incidencias_pendientes": sum(i.estado_resolucion == "pendiente" for i in vigentes),
            "incidencias_datos_pendientes": sum(i.id_linea_id is None or i.piezas_afectadas is None or i.piezas_recuperadas is None for i in vigentes),
            "informacion_catalogo": {"detalles": resumen_catalogo,
                "incidencias_sin_asignar": [self._incidencia(i, lineas_con_ingreso) for i in vigentes if i.id_linea_id is None]},
            "historial": [{"id_historial": h.pk, "incidencia_id": h.id_incidencia_id,
                "accion": h.accion, "valores_anteriores": h.valores_anteriores,
                "valores_nuevos": h.valores_nuevos, "motivo": h.motivo,
                "usuario_id": h.usuario_id, "usuario_nombre": h.usuario.nombre_completo,
                "fecha": h.fecha} for h in recepcion.historial.select_related("usuario").all()],
        }

    @staticmethod
    def _linea(linea):
        return {"id_linea": linea.pk, "codigo_item_excel": linea.codigo_item_excel,
                "descripcion": linea.descripcion_nueva, "cantidad": str(linea.cantidad),
                "unidad_texto": linea.unidad_texto, "estado_cumplimiento": linea.estado_cumplimiento}

    @staticmethod
    def _incidencia(i, lineas_con_ingreso=None):
        lineas_con_ingreso = lineas_con_ingreso or set()
        perdidas = None
        if i.piezas_afectadas is not None and i.piezas_recuperadas is not None:
            perdidas = i.piezas_afectadas - i.piezas_recuperadas
        return {"id_incidencia": i.pk, "linea_pedido_id": i.id_linea_id,
                "linea_descripcion": i.id_linea.descripcion_nueva if i.id_linea_id else None,
                "linea_codigo": i.id_linea.codigo_item_excel if i.id_linea_id else None,
                "unidad_texto": i.id_linea.unidad_texto if i.id_linea_id else None,
                "tipo": i.tipo, "cajas_afectadas": i.cajas_afectadas,
                "piezas_afectadas": str(i.piezas_afectadas) if i.piezas_afectadas is not None else None,
                "piezas_recuperadas": str(i.piezas_recuperadas) if i.piezas_recuperadas is not None else None,
                "piezas_perdidas": str(perdidas) if perdidas is not None else None,
                "foto_evidencia": i.foto_evidencia.url if i.foto_evidencia else None,
                "nota": i.nota, "estado_resolucion": i.estado_resolucion,
                "estado_registro": i.estado_registro, "motivo_anulacion": i.motivo_anulacion,
                "usuario_id": i.usuario_id, "usuario_nombre": i.usuario.nombre_completo,
                "fecha_registro": i.fecha_registro,
                "puede_rectificar": bool(i.id_linea_id and i.id_linea_id not in lineas_con_ingreso and i.estado_registro == "vigente")}

    def linea_tiene_ingreso(self, linea_id):
        from apps.catalog.infrastructure.models import ModeloIngresoCatalogo
        return ModeloIngresoCatalogo.objects.filter(
            vinculo__catalogacion__linea_pedido_id=linea_id
        ).exists()

    def registrar_conteo(self, id_recepcion, cajas, usuario_id, motivo, ahora):
        r = ModeloRecepcionContenedor.objects.select_for_update().get(pk=id_recepcion)
        if r.estado == "finalizada":
            raise RecepcionNoEditableError()
        anterior = r.cajas_contadas
        r.cajas_contadas = cajas
        if r.estado == "pendiente": r.estado = "en_proceso"
        r.save(update_fields=["cajas_contadas", "estado"])
        ModeloHistorialRecepcion.objects.create(id_recepcion=r,
            accion="registro_conteo" if anterior is None else "correccion_conteo",
            valores_anteriores={"cajas_contadas": anterior}, valores_nuevos={"cajas_contadas": cajas},
            motivo=motivo, usuario_id=usuario_id)

    def crear_incidencia(self, id_recepcion, datos, usuario_id, ahora):
        r = ModeloRecepcionContenedor.objects.select_for_update().get(pk=id_recepcion)
        if r.estado == "finalizada":
            raise RecepcionNoEditableError()
        incidencia = ModeloIncidenciaRecepcion.objects.create(id_recepcion=r, usuario_id=usuario_id, **datos)
        if r.estado == "pendiente":
            r.estado = "en_proceso"; r.save(update_fields=["estado"])
        ModeloHistorialRecepcion.objects.create(id_recepcion=r, id_incidencia=incidencia,
            accion="registro_incidencia", valores_nuevos=_valores(incidencia), usuario_id=usuario_id)
        return incidencia.pk

    def actualizar_incidencia(self, id_incidencia, datos, usuario_id, motivo, ahora):
        i = ModeloIncidenciaRecepcion.objects.select_for_update().select_related("id_recepcion").get(pk=id_incidencia)
        ModeloRecepcionContenedor.objects.select_for_update().get(pk=i.id_recepcion_id)
        if i.id_recepcion.estado == "finalizada":
            raise RecepcionNoEditableError()
        if i.estado_registro == "anulada":
            raise RecepcionNoEditableError("Una incidencia anulada no se modifica.")
        anterior = _valores(i)
        solo_seguimiento = set(datos).issubset({"estado_resolucion", "nota"})
        for campo, valor in datos.items(): setattr(i, campo, valor)
        i.save()
        ModeloHistorialRecepcion.objects.create(id_recepcion=i.id_recepcion, id_incidencia=i,
            accion="actualizacion_resolucion_nota" if solo_seguimiento else "correccion_incidencia",
            valores_anteriores=anterior, valores_nuevos=_valores(i), motivo=motivo, usuario_id=usuario_id)

    def rectificar_incidencia_finalizada(self, id_incidencia, datos, usuario_id, motivo, ahora):
        i = ModeloIncidenciaRecepcion.objects.select_for_update().get(pk=id_incidencia)
        recepcion = ModeloRecepcionContenedor.objects.select_for_update().get(pk=i.id_recepcion_id)
        if recepcion.estado != "finalizada":
            raise RecepcionNoEditableError("La recepcion debe estar finalizada para rectificarla.")
        if self.linea_tiene_ingreso(i.id_linea_id):
            raise RecepcionNoEditableError(
                "El producto ya ingreso al inventario. Realice una correccion de inventario vinculada al movimiento original."
            )
        anterior = _valores(i)
        for campo, valor in datos.items():
            setattr(i, campo, valor)
        i.save(update_fields=list(datos))
        ModeloHistorialRecepcion.objects.create(
            id_recepcion=recepcion, id_incidencia=i, accion="correccion_incidencia",
            valores_anteriores=anterior, valores_nuevos=_valores(i),
            motivo=motivo, usuario_id=usuario_id,
        )
        from apps.catalog.infrastructure.models import ModeloCatalogacionLinea
        catalogacion = ModeloCatalogacionLinea.objects.filter(linea_pedido_id=i.id_linea_id).first()
        if catalogacion:
            catalogacion.estado = "en_revision"
            catalogacion.fecha_confirmacion = None
            catalogacion.responsable_confirmacion = None
            catalogacion.save(update_fields=["estado", "fecha_confirmacion", "responsable_confirmacion"])

    def anular_incidencia(self, id_incidencia, motivo, usuario_id, ahora):
        i = ModeloIncidenciaRecepcion.objects.select_for_update().select_related("id_recepcion").get(pk=id_incidencia)
        ModeloRecepcionContenedor.objects.select_for_update().get(pk=i.id_recepcion_id)
        if i.id_recepcion.estado == "finalizada":
            raise RecepcionNoEditableError()
        if i.estado_registro == "anulada":
            raise RecepcionNoEditableError("La incidencia ya está anulada.")
        anterior = _valores(i)
        i.estado_registro="anulada"; i.motivo_anulacion=motivo; i.usuario_anulacion_id=usuario_id; i.fecha_anulacion=ahora; i.save()
        ModeloHistorialRecepcion.objects.create(id_recepcion=i.id_recepcion, id_incidencia=i,
            accion="anulacion_incidencia", valores_anteriores=anterior, valores_nuevos=_valores(i), motivo=motivo, usuario_id=usuario_id)

    def finalizar(self, id_recepcion, usuario_id, ahora):
        r=ModeloRecepcionContenedor.objects.select_for_update().get(pk=id_recepcion)
        if r.estado == "finalizada":
            return
        if r.cajas_contadas is None:
            raise DatoRecepcionInvalidoError("Registre las cajas contadas antes de finalizar.")
        r.estado="finalizada"; r.fecha_finalizacion=ahora; r.usuario_finalizacion_id=usuario_id; r.save()
        ModeloHistorialRecepcion.objects.create(id_recepcion=r, accion="finalizacion",
            valores_nuevos={"fecha_finalizacion": ahora.isoformat(), "usuario_finalizacion_id": usuario_id}, usuario_id=usuario_id)

    def reabrir(self, id_recepcion, motivo, usuario_id, ahora):
        r=ModeloRecepcionContenedor.objects.select_for_update().get(pk=id_recepcion)
        if r.estado != "finalizada":
            raise RecepcionNoEditableError("Solo una recepción finalizada puede reabrirse.")
        anterior={"estado":r.estado,"fecha_finalizacion":_jsonable(r.fecha_finalizacion),"usuario_finalizacion_id":r.usuario_finalizacion_id}
        r.estado="en_proceso"; r.fecha_finalizacion=None; r.usuario_finalizacion=None; r.save()
        ModeloHistorialRecepcion.objects.create(id_recepcion=r, accion="reapertura", valores_anteriores=anterior,
            valores_nuevos={"estado":"en_proceso"}, motivo=motivo, usuario_id=usuario_id)
