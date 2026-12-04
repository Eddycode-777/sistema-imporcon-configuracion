from decimal import Decimal

from django.db.models import Count, Q

from apps.catalog.application.interfaces import IRepositorioCatalogacionP3, IRelojCatalogo
from apps.catalog.infrastructure.models import ModeloCatalogacionLinea, ModeloDistribucionIncidenciaCatalogo, ModeloHistorialCatalogacion, ModeloIngresoCatalogo, ModeloVinculoCatalogoDetalle
from apps.catalog.domain.p3_revision import revision_conciliacion_p3
from apps.supply.infrastructure.models import ModeloIncidenciaRecepcion, ModeloLineaPedido, ModeloPedido, ModeloRecepcionContenedor


class RepositorioCatalogacionP3(IRepositorioCatalogacionP3):
    def __init__(self, reloj: IRelojCatalogo):
        self._reloj = reloj

    def listar_ingresos_pendientes(self, producto_id=None):
        qs = ModeloVinculoCatalogoDetalle.objects.filter(
            estado="vigente",
            catalogacion__estado="confirmada",
            catalogacion__linea_pedido__estado_cumplimiento="embarcada",
            catalogacion__linea_pedido__id_pedido__estado="confirmado",
            catalogacion__linea_pedido__id_pedido__contenedor__recepcion__estado="finalizada",
            ingresos__isnull=True,
        ).select_related(
            "presentacion__producto", "catalogacion__linea_pedido__id_pedido"
        )
        if producto_id:
            qs = qs.filter(presentacion__producto_id=producto_id)
        pendientes = []
        for vinculo in qs.order_by(
            "catalogacion__linea_pedido__id_pedido__numero_pedido",
            "catalogacion__linea_pedido_id",
            "id_vinculo",
        ):
            linea = vinculo.catalogacion.linea_pedido
            pedido = linea.id_pedido
            pendientes.append({
                "id_vinculo": vinculo.pk,
                "producto_id": vinculo.presentacion.producto_id,
                "producto_nombre": vinculo.presentacion.producto.nombre,
                "presentacion_id": vinculo.presentacion_id,
                "presentacion_nombre": vinculo.presentacion.nombre,
                "cantidad_referencia_base": str(vinculo.cantidad_referencia_base) if vinculo.cantidad_referencia_base is not None else None,
                "id_linea": linea.pk,
                "descripcion_linea": linea.descripcion_nueva,
                "cantidad_pedido": str(linea.cantidad),
                "unidad_pedido": linea.unidad_texto,
                "id_pedido": pedido.pk,
                "numero_pedido": pedido.numero_pedido,
            })
        return pendientes

    def listar_pedidos(self, texto=None, marca=None):
        qs=ModeloPedido.objects.filter(
            estado="confirmado", lineas__es_detalle_excel=True
        ).select_related("contenedor").distinct()
        if marca=="por_catalogar": qs=qs.filter(contenedor__recepcion__estado="finalizada")
        if texto: qs=qs.filter(Q(numero_pedido__icontains=texto)|Q(nota_destino__icontains=texto)|Q(contenedor__codigo_contenedor__icontains=texto))
        if not marca:
            return [
                {
                    "id_pedido": pedido.pk,
                    "numero_pedido": pedido.numero_pedido,
                    "estado": pedido.estado,
                    "nota_destino": pedido.nota_destino,
                    "contenedor": getattr(
                        getattr(pedido, "contenedor", None),
                        "codigo_contenedor",
                        None,
                    ),
                    "total_detalles": pedido.total_detalles,
                }
                for pedido in qs.annotate(
                    total_detalles=Count(
                        "lineas",
                        filter=Q(lineas__es_detalle_excel=True),
                        distinct=True,
                    )
                ).order_by("-fecha_creacion")
            ]
        pedidos=[]
        for p in qs.order_by("-fecha_creacion"):
            lineas=p.lineas.filter(es_detalle_excel=True).select_related("id_proveedor","id_grupo_carton","catalogacion_producto")
            total=sum(1 for linea in lineas if not marca or self._linea(linea)["marca_catalogo"]==marca)
            if marca and not total: continue
            pedidos.append({"id_pedido":p.pk,"numero_pedido":p.numero_pedido,"estado":p.estado,"nota_destino":p.nota_destino,"contenedor":getattr(getattr(p,"contenedor",None),"codigo_contenedor",None),"total_detalles":total})
        return pedidos

    def detalle_pedido(self, pedido_id, marca=None):
        pedido=ModeloPedido.objects.filter(pk=pedido_id).first()
        if not pedido: return None
        if marca=="por_catalogar" and not ModeloRecepcionContenedor.objects.filter(id_contenedor__id_pedido_id=pedido_id,estado="finalizada").exists():
            return {"id_pedido":pedido.pk,"numero_pedido":pedido.numero_pedido,"estado":pedido.estado,"detalles":[]}
        lineas=pedido.lineas.filter(es_detalle_excel=True).select_related("id_proveedor","id_grupo_carton","catalogacion_producto").order_by("id_linea")
        detalles=[self._linea(l) for l in lineas]
        if marca: detalles=[detalle for detalle in detalles if detalle["marca_catalogo"]==marca]
        return {"id_pedido":pedido.pk,"numero_pedido":pedido.numero_pedido,"estado":pedido.estado,"detalles":detalles}

    def obtener_linea(self, linea_id, bloquear=False):
        qs=ModeloLineaPedido.objects.select_related("id_pedido","id_proveedor","id_grupo_carton")
        if bloquear: qs=qs.select_for_update()
        l=qs.filter(pk=linea_id).first()
        return self._linea(l, completa=True) if l else None

    def asegurar_catalogacion(self, linea_id, requiere_desglose, usuario_id):
        cat,creada=ModeloCatalogacionLinea.objects.get_or_create(linea_pedido_id=linea_id,defaults={"requiere_desglose":requiere_desglose})
        if creada: ModeloHistorialCatalogacion.objects.create(catalogacion=cat,accion="inicio",valores_nuevos={"requiere_desglose":requiere_desglose},usuario_id=usuario_id)
        return self.obtener_catalogacion(cat.pk)

    def obtener_catalogacion_linea(self,linea_id):
        cat=ModeloCatalogacionLinea.objects.filter(linea_pedido_id=linea_id).first(); return self.obtener_catalogacion(cat.pk) if cat else None

    def obtener_catalogacion(self,cat_id):
        cat=ModeloCatalogacionLinea.objects.select_related("linea_pedido").filter(pk=cat_id).first()
        if not cat:return None
        return {"id_catalogacion":cat.pk,"linea_pedido_id":cat.linea_pedido_id,"estado":cat.estado,"requiere_desglose":cat.requiere_desglose,"desglose_completo":cat.desglose_completo,"observacion":cat.observacion,"fecha_confirmacion":cat.fecha_confirmacion,"vinculos":[self._vinculo(v) for v in cat.vinculos.select_related("presentacion__producto").filter(estado="vigente")]}

    def agregar_vinculo(self,cat_id,presentacion_id,cantidad_base,contexto,usuario_id):
        cat=ModeloCatalogacionLinea.objects.get(pk=cat_id); v=ModeloVinculoCatalogoDetalle.objects.create(catalogacion=cat,presentacion_id=presentacion_id,cantidad_referencia_base=cantidad_base,contexto_conversion=contexto,creado_por_id=usuario_id)
        cat.estado="en_revision";cat.fecha_confirmacion=None;cat.responsable_confirmacion=None;cat.save(update_fields=["estado","fecha_confirmacion","responsable_confirmacion"])
        ModeloHistorialCatalogacion.objects.create(catalogacion=cat,vinculo=v,accion="vinculo_creado",valores_nuevos=self._vinculo(v),usuario_id=usuario_id)
        return self.obtener_catalogacion(cat_id)

    def obtener_vinculo(self,vinculo_id):
        v=ModeloVinculoCatalogoDetalle.objects.select_related("presentacion__producto","catalogacion").filter(pk=vinculo_id,estado="vigente").first()
        return self._vinculo(v) | {"catalogacion_id":v.catalogacion_id,"linea_pedido_id":v.catalogacion.linea_pedido_id} if v else None

    def bloquear_vinculo(self,vinculo_id):
        ModeloVinculoCatalogoDetalle.objects.select_for_update().get(pk=vinculo_id,estado="vigente")

    def bloquear_incidencia(self,incidencia_id):
        ModeloIncidenciaRecepcion.objects.select_for_update().get(pk=incidencia_id,estado_registro="vigente")

    def actualizar_vinculo(self,vinculo_id,presentacion_id,cantidad_base,contexto,motivo,usuario_id):
        v=ModeloVinculoCatalogoDetalle.objects.select_for_update().select_related("catalogacion","presentacion__producto").get(pk=vinculo_id,estado="vigente")
        anterior=self._vinculo(v)
        v.presentacion_id=presentacion_id;v.cantidad_referencia_base=cantidad_base;v.contexto_conversion=contexto;v.save()
        cat=v.catalogacion;cat.estado="en_revision";cat.fecha_confirmacion=None;cat.responsable_confirmacion=None;cat.save(update_fields=["estado","fecha_confirmacion","responsable_confirmacion"])
        ModeloHistorialCatalogacion.objects.create(catalogacion=cat,vinculo=v,accion="vinculo_corregido",valores_anteriores=anterior,valores_nuevos=self._vinculo(v),motivo=motivo,usuario_id=usuario_id)
        return self.obtener_catalogacion(cat.pk)

    def retirar_vinculo(self,vinculo_id,motivo,usuario_id):
        v=ModeloVinculoCatalogoDetalle.objects.select_for_update().select_related("catalogacion","presentacion__producto").get(pk=vinculo_id,estado="vigente")
        anterior=self._vinculo(v);v.estado="retirado";v.save(update_fields=["estado"])
        cat=v.catalogacion;cat.estado="en_revision";cat.fecha_confirmacion=None;cat.responsable_confirmacion=None;cat.save(update_fields=["estado","fecha_confirmacion","responsable_confirmacion"])
        ModeloHistorialCatalogacion.objects.create(catalogacion=cat,vinculo=v,accion="vinculo_retirado",valores_anteriores=anterior,motivo=motivo,usuario_id=usuario_id)
        return self.obtener_catalogacion(cat.pk)

    def confirmar(self,cat_id,desglose_completo,observacion,usuario_id):
        cat=ModeloCatalogacionLinea.objects.select_for_update().get(pk=cat_id); cat.estado="confirmada";cat.desglose_completo=desglose_completo;cat.observacion=observacion;cat.responsable_confirmacion_id=usuario_id;cat.fecha_confirmacion=self._reloj.ahora();cat.save()
        ModeloHistorialCatalogacion.objects.create(catalogacion=cat,accion="confirmacion",valores_nuevos={"desglose_completo":desglose_completo,"observacion":observacion},usuario_id=usuario_id)
        return self.obtener_catalogacion(cat_id)

    def recepcion_por_linea(self,linea_id,bloquear=False):
        linea=ModeloLineaPedido.objects.get(pk=linea_id); qs=ModeloRecepcionContenedor.objects.select_related("id_contenedor")
        if bloquear:qs=qs.select_for_update()
        r=qs.filter(id_contenedor__id_pedido_id=linea.id_pedido_id).first()
        if not r:return None
        inc=ModeloIncidenciaRecepcion.objects.filter(id_recepcion=r,estado_registro="vigente")
        return {"id_recepcion":r.pk,"estado":r.estado,"fecha_finalizacion":r.fecha_finalizacion.isoformat() if r.fecha_finalizacion else None,"incidencias_linea":[self._incidencia(i) for i in inc.filter(id_linea_id=linea_id)],"incidencias_sin_asignar":[self._incidencia(i) for i in inc.filter(id_linea__isnull=True)]}

    def crear_distribucion(self,vinculo_id,incidencia_id,presentacion_id,afectadas,recuperadas,factor,usuario_id):
        anterior=ModeloDistribucionIncidenciaCatalogo.objects.filter(vinculo_id=vinculo_id,incidencia_id=incidencia_id).values("presentacion_interpretada_id","cantidad_afectada_original","cantidad_recuperada_original","factor_aplicado").first()
        if anterior:
            anterior = {
                **anterior,
                "cantidad_afectada_original": str(anterior["cantidad_afectada_original"]),
                "cantidad_recuperada_original": str(anterior["cantidad_recuperada_original"]),
            }
        d,_=ModeloDistribucionIncidenciaCatalogo.objects.update_or_create(vinculo_id=vinculo_id,incidencia_id=incidencia_id,defaults={"presentacion_interpretada_id":presentacion_id,"cantidad_afectada_original":afectadas,"cantidad_recuperada_original":recuperadas,"factor_aplicado":factor,"afectadas_base":afectadas*factor,"recuperadas_base":recuperadas*factor,"responsable_id":usuario_id})
        cat=d.vinculo.catalogacion;cat.estado="en_revision";cat.fecha_confirmacion=None;cat.responsable_confirmacion=None;cat.save(update_fields=["estado","fecha_confirmacion","responsable_confirmacion"])
        ModeloHistorialCatalogacion.objects.create(catalogacion=cat,vinculo=d.vinculo,accion="incidencia_redistribuida" if anterior else "incidencia_distribuida",valores_anteriores=anterior,valores_nuevos={"incidencia_id":incidencia_id,"presentacion_interpretada_id":presentacion_id,"cantidad_afectada_original":str(afectadas),"cantidad_recuperada_original":str(recuperadas),"factor_aplicado":factor},usuario_id=usuario_id)
        return {"id_distribucion":d.pk,"afectadas_base":str(d.afectadas_base),"recuperadas_base":str(d.recuperadas_base)}

    def obtener_distribucion(self,vinculo_id,incidencia_id):
        return ModeloDistribucionIncidenciaCatalogo.objects.filter(vinculo_id=vinculo_id,incidencia_id=incidencia_id).values("cantidad_afectada_original","cantidad_recuperada_original").first()

    def obtener_incidencia(self,incidencia_id):
        i=ModeloIncidenciaRecepcion.objects.filter(pk=incidencia_id,estado_registro="vigente").first(); return None if not i else {**self._incidencia(i),"recepcion_id":i.id_recepcion_id,"linea_id":i.id_linea_id}

    def distribuciones(self,vinculo_id):
        return list(ModeloDistribucionIncidenciaCatalogo.objects.filter(vinculo_id=vinculo_id).values("incidencia_id","afectadas_base","recuperadas_base","presentacion_interpretada__producto_id"))

    def totales_distribuidos_incidencia(self,incidencia_id):
        filas=ModeloDistribucionIncidenciaCatalogo.objects.filter(incidencia_id=incidencia_id).values("cantidad_afectada_original","cantidad_recuperada_original")
        return (sum((f["cantidad_afectada_original"] for f in filas),Decimal("0")),sum((f["cantidad_recuperada_original"] for f in filas),Decimal("0")))

    def obtener_ingreso(self,vinculo_id,recepcion_id):
        i=ModeloIngresoCatalogo.objects.filter(vinculo_id=vinculo_id,recepcion_id=recepcion_id).first();return self._ingreso(i) if i else None

    def obtener_ingreso_por_clave(self,clave):
        if not clave:return None
        i=ModeloIngresoCatalogo.objects.filter(clave_idempotencia=clave).first()
        return self._ingreso(i) if i else None

    def crear_ingreso(self,vinculo_id,recepcion_id,cantidad,revision,huella,operacion_id,usuario_id,clave_idempotencia=None,huella_solicitud=None):
        i=ModeloIngresoCatalogo.objects.create(vinculo_id=vinculo_id,recepcion_id=recepcion_id,cantidad_utilizable_base=cantidad,revision_aplicada=revision,huella_revision=huella,operacion_inventario_id=operacion_id,responsable_id=usuario_id,clave_idempotencia=clave_idempotencia,huella_solicitud=huella_solicitud);return self._ingreso(i)

    def marcas_pedido(self,pedido_id):
        detalle=self.detalle_pedido(pedido_id); return {d["id_linea"]:d["marca_catalogo"] for d in detalle["detalles"]} if detalle else {}

    @classmethod
    def _linea(cls,l,completa=False):
        try: cat=l.catalogacion_producto
        except ModeloCatalogacionLinea.DoesNotExist: cat=None
        vinculos=[] if not cat else [cls._vinculo(v) for v in cat.vinculos.filter(estado="vigente")]
        vigentes=[] if not cat else list(cat.vinculos.filter(estado="vigente").prefetch_related("ingresos"))
        ingresos=[i for v in vigentes for i in v.ingresos.all()]
        if l.estado_cumplimiento in ("en_bodega","no_entregada"):marca="no_corresponde_ingreso"
        elif not cat or cat.estado!="confirmada":marca="por_catalogar"
        elif any(v["marca"]=="requiere_conciliacion" for v in vinculos):marca="requiere_conciliacion"
        elif vigentes and len(ingresos)==len(vigentes) and all(v["marca"] in ("stock_ingresado","sin_cantidad_utilizable") for v in vinculos):
            marca="stock_ingresado" if any(v["marca"]=="stock_ingresado" for v in vinculos) else "detalle_atendido"
        else:marca="pendiente_ingreso"
        data={"id_linea":l.pk,"pedido_id":l.id_pedido_id,"es_detalle_excel":l.es_detalle_excel,"descripcion":l.descripcion_nueva,"codigo_item_excel":l.codigo_item_excel,"proveedor":l.id_proveedor.nombre if l.id_proveedor_id else l.proveedor_texto,"cantidad":str(l.cantidad),"unidad_texto":l.unidad_texto,"estado_cumplimiento":l.estado_cumplimiento,"cartones":str(l.cartones) if l.cartones is not None else None,"grupo_carton_id":l.id_grupo_carton_id,"precio_fob_usd":str(l.precio_fob_usd) if l.precio_fob_usd is not None else None,"precio_rmb":str(l.precio_unitario_rmb) if l.precio_unitario_rmb is not None else None,"marca_catalogo":marca,"catalogacion":None if not cat else {"id_catalogacion":cat.pk,"estado":cat.estado,"vinculos":vinculos}}
        return data

    @staticmethod
    def _vinculo(v):
        ingreso=v.ingresos.order_by("-fecha_confirmacion").first()
        marca="pendiente_ingreso" if not ingreso else ("stock_ingresado" if ingreso.operacion_inventario_id else "sin_cantidad_utilizable")
        if ingreso:
            revision=revision_conciliacion_p3(ingreso.recepcion.fecha_finalizacion,v.catalogacion.fecha_confirmacion,v.pk,v.presentacion.producto_id,v.presentacion_id,v.cantidad_referencia_base)
            ultima=ingreso.conciliaciones_inventario.filter(estado="confirmada",revision_origen=revision).order_by("-fecha_confirmacion").first()
            cambio=(ingreso.recepcion.fecha_finalizacion and ingreso.recepcion.fecha_finalizacion>ingreso.fecha_confirmacion) or (v.catalogacion.fecha_confirmacion and v.catalogacion.fecha_confirmacion>ingreso.fecha_confirmacion)
            if cambio and not ultima:
                marca="requiere_conciliacion"
            elif ultima:
                corregida=ultima.resumen_aplicado.get("cantidad_corregida_base")
                marca="stock_ingresado" if corregida and int(corregida)>0 else "sin_cantidad_utilizable"
        return {"id_vinculo":v.pk,"producto_id":v.presentacion.producto_id,"producto_nombre":v.presentacion.producto.nombre,"presentacion_id":v.presentacion_id,"presentacion_nombre":v.presentacion.nombre,"cantidad_referencia_base":str(v.cantidad_referencia_base) if v.cantidad_referencia_base is not None else None,"contexto_conversion":v.contexto_conversion,"marca":marca,"tiene_ingreso":bool(ingreso)}
    @staticmethod
    def _incidencia(i): return {"id_incidencia":i.pk,"tipo":i.tipo,"piezas_afectadas":str(i.piezas_afectadas) if i.piezas_afectadas is not None else None,"piezas_recuperadas":str(i.piezas_recuperadas) if i.piezas_recuperadas is not None else None,"estado_resolucion":i.estado_resolucion}
    @staticmethod
    def _ingreso(i):
        filas=[]
        if i.operacion_inventario_id:
            filas=sorted([{"presentacion_id":m.presentacion_id,"cantidad":int(m.cantidad_presentacion)} for m in i.operacion_inventario.movimientos.all()],key=lambda x:(x["presentacion_id"],x["cantidad"]))
        return {"id_ingreso":i.pk,"vinculo_id":i.vinculo_id,"recepcion_id":i.recepcion_id,"cantidad_utilizable_base":str(i.cantidad_utilizable_base),"operacion_inventario_id":i.operacion_inventario_id,"clave_idempotencia":i.clave_idempotencia,"huella_solicitud":i.huella_solicitud,"filas":filas,"fecha_confirmacion":i.fecha_confirmacion}
