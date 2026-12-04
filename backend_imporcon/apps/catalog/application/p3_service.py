import hashlib
import json
from decimal import Decimal

from apps.catalog.domain.exceptions import ConflictoCatalogoError, NoEncontradoError, ReglaCatalogoError


class CatalogacionP3Service:
    def __init__(self,repo,repo_catalogo,inventario,uow): self.repo=repo;self.catalogo=repo_catalogo;self.inventario=inventario;self.uow=uow

    def listar_ingresos_pendientes(self, producto_id=None):
        if producto_id is not None and producto_id < 1:
            raise ReglaCatalogoError("El producto no es válido.")
        return self.repo.listar_ingresos_pendientes(producto_id)

    def listar_pedidos(self,texto=None,marca=None): return self.repo.listar_pedidos(texto,marca)
    def detalle_pedido(self,pedido_id,marca=None):
        d=self.repo.detalle_pedido(pedido_id,marca)
        if not d: raise NoEncontradoError("Pedido no encontrado.")
        return d
    def detalle_linea(self,linea_id):
        l=self.repo.obtener_linea(linea_id)
        if not l or not l.get("es_detalle_excel"): raise NoEncontradoError("Detalle importado no encontrado.")
        l["recepcion"]=self.repo.recepcion_por_linea(linea_id); return l

    def iniciar(self,linea_id,requiere_desglose,usuario_id):
        l=self._linea_ingresable(linea_id)
        return self.repo.asegurar_catalogacion(linea_id,requiere_desglose,usuario_id)

    def identificar_producto_pcs(self, linea_id, producto_id, observacion, usuario_id):
        """Vincula una linea PCS con la presentacion base y confirma P3."""
        linea = self._linea_ingresable(linea_id)
        if (linea.get("unidad_texto") or "").strip().upper() != "PCS":
            raise ReglaCatalogoError(
                "La identificacion automatica solo corresponde a detalles expresados en PCS."
            )
        producto, base = self._producto_y_base_activos(producto_id)
        cantidad_base = self._cantidad_pcs(linea)
        catalogacion = self.repo.obtener_catalogacion_linea(linea_id)
        if catalogacion and catalogacion["vinculos"]:
            raise ConflictoCatalogoError(
                "El detalle ya tiene un producto identificado. Use Editar identificacion."
            )
        with self.uow.atomic():
            catalogacion = catalogacion or self.repo.asegurar_catalogacion(
                linea_id, False, usuario_id
            )
            self.repo.agregar_vinculo(
                catalogacion["id_catalogacion"],
                base.id_presentacion,
                cantidad_base,
                {
                    "origen": "pcs_presentacion_base",
                    "unidad_original": "PCS",
                    "presentacion_base": base.nombre,
                    "factor": 1,
                },
                usuario_id,
            )
            return self.confirmar(
                linea_id, True, (observacion or "").strip(), usuario_id
            )

    def corregir_identificacion_pcs(
        self, vinculo_id, producto_id, motivo, observacion, usuario_id
    ):
        if not (motivo or "").strip():
            raise ReglaCatalogoError("La correccion requiere un motivo.")
        actual = self._buscar_vinculo(vinculo_id)
        linea = self._linea_ingresable(actual["linea_pedido_id"])
        if (linea.get("unidad_texto") or "").strip().upper() != "PCS":
            raise ReglaCatalogoError(
                "La identificacion automatica solo corresponde a detalles expresados en PCS."
            )
        producto, base = self._producto_y_base_activos(producto_id)
        cantidad_base = self._cantidad_pcs(linea)
        with self.uow.atomic():
            self.repo.bloquear_vinculo(vinculo_id)
            actual = self._buscar_vinculo(vinculo_id)
            self._validar_vinculo_editable(
                vinculo_id, actual, permitir_ingresado=True
            )
            self.repo.actualizar_vinculo(
                vinculo_id,
                base.id_presentacion,
                cantidad_base,
                {
                    "origen": "pcs_presentacion_base",
                    "unidad_original": "PCS",
                    "presentacion_base": base.nombre,
                    "factor": 1,
                },
                motivo.strip(),
                usuario_id,
            )
            return self.confirmar(
                linea["id_linea"], True, (observacion or "").strip(), usuario_id
            )

    def agregar_vinculo(self,linea_id,producto_id,presentacion_id,cantidad_base,contexto,usuario_id):
        self._linea_ingresable(linea_id); producto=self.catalogo.obtener_producto(producto_id); p=self.catalogo.obtener_presentacion(presentacion_id)
        if not producto or not p or p.producto_id!=producto_id: raise ReglaCatalogoError("Producto y presentación no corresponden.")
        if cantidad_base is not None and Decimal(str(cantidad_base)) < 0: raise ReglaCatalogoError("La cantidad atribuida no puede ser negativa.")
        cat=self.repo.obtener_catalogacion_linea(linea_id) or self.repo.asegurar_catalogacion(linea_id,False,usuario_id)
        if any(v["id_vinculo"] for v in cat["vinculos"] if self.repo.obtener_ingreso(v["id_vinculo"],(self.repo.recepcion_por_linea(linea_id) or {}).get("id_recepcion"))): raise ConflictoCatalogoError("La catalogación ya tiene un ingreso; su corrección corresponde a I2.")
        return self.repo.agregar_vinculo(cat["id_catalogacion"],presentacion_id,cantidad_base,contexto or {},usuario_id)

    def confirmar(self,linea_id,desglose_completo,observacion,usuario_id):
        self._linea_ingresable(linea_id)
        cat=self.repo.obtener_catalogacion_linea(linea_id)
        if not cat or not cat["vinculos"]: raise ReglaCatalogoError("Agregue al menos un producto antes de confirmar.")
        if cat["requiere_desglose"] and not desglose_completo: raise ReglaCatalogoError("Confirme que la identificación del desglose está completa.")
        if any(v["cantidad_referencia_base"] is None for v in cat["vinculos"]): raise ReglaCatalogoError("Confirme la cantidad base atribuida a cada producto.")
        if len(cat["vinculos"])>1 and not (observacion or "").strip(): raise ReglaCatalogoError("Documente la verificación manual del desglose.")
        with self.uow.atomic():
            # Caso normal: un detalle PCS corresponde a un solo producto y a
            # una unidad de su presentación base. Las incidencias ya medidas
            # por Recepción no necesitan otra conversión manual.
            if len(cat["vinculos"]) == 1:
                vinculo = cat["vinculos"][0]
                recepcion = self.repo.recepcion_por_linea(linea_id)
                for incidencia in (recepcion or {}).get("incidencias_linea", []):
                    if (
                        incidencia["piezas_afectadas"] is None
                        or incidencia["piezas_recuperadas"] is None
                    ):
                        raise ReglaCatalogoError(
                            "Recepción debe determinar las cantidades afectadas y recuperadas antes de catalogar."
                        )
                    self.distribuir_incidencia(
                        vinculo["id_vinculo"],
                        incidencia["id_incidencia"],
                        vinculo["presentacion_id"],
                        incidencia["piezas_afectadas"],
                        incidencia["piezas_recuperadas"],
                        usuario_id,
                    )
            return self.repo.confirmar(
                cat["id_catalogacion"], desglose_completo, observacion, usuario_id
            )

    def actualizar_vinculo(self,vinculo_id,producto_id,presentacion_id,cantidad_base,contexto,motivo,usuario_id):
        if not (motivo or "").strip(): raise ReglaCatalogoError("La corrección del vínculo requiere un motivo.")
        producto=self.catalogo.obtener_producto(producto_id);p=self.catalogo.obtener_presentacion(presentacion_id)
        if not producto or not p or p.producto_id!=producto_id: raise ReglaCatalogoError("Producto y presentación no corresponden.")
        if cantidad_base is not None and Decimal(str(cantidad_base))<0: raise ReglaCatalogoError("La cantidad atribuida no puede ser negativa.")
        with self.uow.atomic():
            self.repo.bloquear_vinculo(vinculo_id)
            actual=self._buscar_vinculo(vinculo_id)
            self._validar_vinculo_editable(vinculo_id,actual,permitir_ingresado=True)
            return self.repo.actualizar_vinculo(vinculo_id,presentacion_id,cantidad_base,contexto or {},motivo.strip(),usuario_id)

    def retirar_vinculo(self,vinculo_id,motivo,usuario_id):
        actual=self._buscar_vinculo(vinculo_id);self._validar_vinculo_editable(vinculo_id,actual)
        with self.uow.atomic(): return self.repo.retirar_vinculo(vinculo_id,motivo,usuario_id)

    def distribuir_incidencia(self,vinculo_id,incidencia_id,presentacion_id,afectadas,recuperadas,usuario_id):
        with self.uow.atomic():
            self.repo.bloquear_vinculo(vinculo_id)
            self.repo.bloquear_incidencia(incidencia_id)
            vinculo=self._buscar_vinculo(vinculo_id); inc=self.repo.obtener_incidencia(incidencia_id); p=self.catalogo.obtener_presentacion(presentacion_id)
            if not inc: raise NoEncontradoError("Incidencia vigente no encontrada.")
            cat=self._cat_de_vinculo(vinculo_id);rec=self.repo.recepcion_por_linea(cat["linea_pedido_id"])
            if not rec or inc["recepcion_id"]!=rec["id_recepcion"] or inc["linea_id"] not in (None,cat["linea_pedido_id"]): raise ReglaCatalogoError("La incidencia no corresponde a este detalle y recepción.")
            if not p or p.producto_id!=vinculo["producto_id"]: raise ReglaCatalogoError("La presentación interpretada debe pertenecer al producto.")
            a=Decimal(str(afectadas));r=Decimal(str(recuperadas))
            if a<0 or r<0 or r>a: raise ReglaCatalogoError("Las cantidades de incidencia no son válidas.")
            ta,tr=self.repo.totales_distribuidos_incidencia(incidencia_id)
            previa=self.repo.obtener_distribucion(vinculo_id,incidencia_id)
            if previa: ta-=previa["cantidad_afectada_original"];tr-=previa["cantidad_recuperada_original"]
            if inc["piezas_afectadas"] is not None and ta+a>Decimal(inc["piezas_afectadas"]): raise ReglaCatalogoError("La distribución duplica la cantidad afectada de la incidencia.")
            if inc["piezas_recuperadas"] is not None and tr+r>Decimal(inc["piezas_recuperadas"]): raise ReglaCatalogoError("La distribución duplica la cantidad recuperada de la incidencia.")
            factor=self._factor(p.id_presentacion,vinculo["producto_id"])
            return self.repo.crear_distribucion(vinculo_id,incidencia_id,presentacion_id,a,r,factor,usuario_id)

    def revisar_ingreso(self,vinculo_id,justificacion_incidencias="",bloquear_recepcion=False):
        v=self._buscar_vinculo(vinculo_id); cat=self._cat_de_vinculo(vinculo_id); linea=self._linea(cat["linea_pedido_id"]); rec=self.repo.recepcion_por_linea(linea["id_linea"],bloquear=bloquear_recepcion)
        if cat["estado"]!="confirmada": raise ReglaCatalogoError("La catalogación debe estar confirmada.")
        if linea["estado_cumplimiento"]!="embarcada": raise ReglaCatalogoError("No corresponde ingreso para mercadería que no viene en este contenedor.")
        if not rec or rec["estado"]!="finalizada": raise ReglaCatalogoError("La recepción debe estar finalizada.")
        if v["cantidad_referencia_base"] is None: raise ReglaCatalogoError("Falta la cantidad base de referencia.")
        distrib={d["incidencia_id"]:d for d in self.repo.distribuciones(vinculo_id)}
        for inc in rec["incidencias_linea"]:
            if inc["piezas_afectadas"] is None or inc["piezas_recuperadas"] is None: raise ReglaCatalogoError("Existe una incidencia con cantidades pendientes.")
            if inc["id_incidencia"] not in distrib: raise ReglaCatalogoError("Confirme la conversión de todas las incidencias de la línea.")
            if distrib[inc["id_incidencia"]]["presentacion_interpretada__producto_id"]!=v["producto_id"]: raise ReglaCatalogoError("Revise la conversión de incidencias después de cambiar el producto vinculado.")
            ta,tr=self.repo.totales_distribuidos_incidencia(inc["id_incidencia"])
            if ta!=Decimal(inc["piezas_afectadas"]) or tr!=Decimal(inc["piezas_recuperadas"]): raise ReglaCatalogoError("Redistribuya la incidencia porque sus cantidades cambiaron en Recepción.")
        if rec["incidencias_sin_asignar"] and not (justificacion_incidencias or "").strip(): raise ReglaCatalogoError("Documente por qué las incidencias sin asignar no afectan este producto.")
        perdida=sum((Decimal(str(d["afectadas_base"]))-Decimal(str(d["recuperadas_base"])) for d in distrib.values()),Decimal("0")); util=Decimal(v["cantidad_referencia_base"])-perdida
        if util<0: raise ReglaCatalogoError("Las pérdidas superan la cantidad atribuida.")
        resumen=self.inventario.resumen(v["producto_id"])
        saldo_actual=Decimal(str(resumen["saldo_base"])) if resumen["apertura_confirmada"] else None
        saldo_resultante=saldo_actual+util if saldo_actual is not None else None
        return {"vinculo":v,"recepcion":rec,"cantidad_referencia_base":v["cantidad_referencia_base"],"perdida_neta_base":str(perdida),"cantidad_utilizable_base":str(util),"saldo_actual_base":str(saldo_actual) if saldo_actual is not None else None,"saldo_resultante_base":str(saldo_resultante) if saldo_resultante is not None else None,"apertura_confirmada":resumen["apertura_confirmada"],"justificacion_incidencias":justificacion_incidencias}

    def confirmar_ingreso(self,vinculo_id,filas,justificacion,clave,usuario_id):
        filas_normalizadas=[]
        for fila in filas:
            cantidad=Decimal(str(fila["cantidad"]))
            if not cantidad.is_finite() or cantidad<=0 or cantidad!=cantidad.to_integral_value():
                raise ReglaCatalogoError(
                    "Cada cantidad de ingreso debe representar un numero entero positivo de presentaciones."
                )
            presentacion_id=fila.get("presentacion_id")
            if isinstance(presentacion_id,bool) or not isinstance(presentacion_id,int) or presentacion_id<1:
                raise ReglaCatalogoError("La presentacion de ingreso no es valida.")
            filas_normalizadas.append({
                "presentacion_id":presentacion_id,
                "cantidad":int(cantidad),
            })
        with self.uow.atomic():
            self.repo.bloquear_vinculo(vinculo_id)
            v=self._buscar_vinculo(vinculo_id);cat=self._cat_de_vinculo(vinculo_id);rec=self.repo.recepcion_por_linea(cat["linea_pedido_id"],bloquear=True)
            if not rec:raise ReglaCatalogoError("No existe una recepción para este detalle.")
            solicitud={"vinculo_id":vinculo_id,"recepcion_id":rec["id_recepcion"],"filas":sorted(filas_normalizadas,key=lambda x:(x["presentacion_id"],x["cantidad"])),"justificacion":(justificacion or "").strip()}
            huella_solicitud=hashlib.sha256(json.dumps(solicitud,sort_keys=True,separators=(",",":")).encode()).hexdigest()
            por_clave=self.repo.obtener_ingreso_por_clave(clave)
            if por_clave and (por_clave["vinculo_id"]!=vinculo_id or por_clave["recepcion_id"]!=rec["id_recepcion"] or por_clave.get("huella_solicitud")!=huella_solicitud):
                raise ConflictoCatalogoError("La clave de idempotencia ya fue utilizada con datos diferentes.")
            existente=self.repo.obtener_ingreso(vinculo_id,rec["id_recepcion"])
            if existente:
                guardada=existente.get("huella_solicitud")
                if guardada and guardada!=huella_solicitud:raise ConflictoCatalogoError("El ingreso ya fue confirmado con datos diferentes.")
                if not guardada and existente.get("filas",[])!=solicitud["filas"]:raise ConflictoCatalogoError("El ingreso existente no coincide con las cantidades solicitadas.")
                return existente
            revision=self.revisar_ingreso(vinculo_id,justificacion,bloquear_recepcion=True); v=revision["vinculo"]; rec=revision["recepcion"]
            util=Decimal(revision["cantidad_utilizable_base"]); total=sum((Decimal(f["cantidad"])*self._factor(f["presentacion_id"],v["producto_id"]) for f in filas_normalizadas),Decimal("0"))
            if total!=util: raise ReglaCatalogoError("Las filas de ingreso no coinciden con la cantidad utilizable revisada.")
            huella=hashlib.sha256(json.dumps(revision,sort_keys=True,default=str).encode()).hexdigest(); op=None
            if util>0:
                if not revision["apertura_confirmada"]: raise ReglaCatalogoError("Confirme primero el stock inicial del producto.")
                op=self.inventario.registrar_ingreso(
                    v["producto_id"],
                    [
                        {
                            "presentacion_id": int(f["presentacion_id"]),
                            "cantidad": int(f["cantidad"]),
                        }
                        for f in filas_normalizadas
                    ],
                    f"vinculo:{vinculo_id}:recepcion:{rec['id_recepcion']}",
                    clave,
                    usuario_id,
                )
            return self.repo.crear_ingreso(vinculo_id,rec["id_recepcion"],util,revision,huella,op["id_operacion"] if op else None,usuario_id,clave,huella_solicitud)

    def marcas_pedido(self,pedido_id): return self.repo.marcas_pedido(pedido_id)
    def _linea(self,id):
        l=self.repo.obtener_linea(id)
        if not l or not l.get("es_detalle_excel"): raise NoEncontradoError("El registro no es un detalle definitivo del Excel.")
        return l
    def _linea_ingresable(self,id):
        l=self._linea(id)
        if l.get("estado_cumplimiento") != "embarcada":
            raise ReglaCatalogoError(
                "No corresponde catalogar ni ingresar una mercaderia que no fue embarcada."
            )
        rec=self.repo.recepcion_por_linea(id)
        if not rec or rec["estado"]!="finalizada":
            raise ReglaCatalogoError(
                "Finalice la recepción antes de catalogar productos del pedido."
            )
        return l
    def _cat_de_vinculo(self,id):
        v=self.repo.obtener_vinculo(id)
        if v:return self.repo.obtener_catalogacion(v["catalogacion_id"])
        raise NoEncontradoError("Vínculo no encontrado.")
    def _buscar_vinculo(self,id):
        v=self.repo.obtener_vinculo(id)
        if not v:raise NoEncontradoError("Vínculo no encontrado.")
        return v
    def _validar_vinculo_editable(self,id,v,permitir_ingresado=False):
        rec=self.repo.recepcion_por_linea(v["linea_pedido_id"],bloquear=permitir_ingresado)
        ingreso=rec and self.repo.obtener_ingreso(id,rec["id_recepcion"])
        if ingreso and not permitir_ingresado: raise ConflictoCatalogoError("El vínculo ya tiene ingreso; no puede retirarse y debe corregirse mediante conciliación.")
        if ingreso and rec["estado"]!="finalizada": raise ConflictoCatalogoError("Finalice nuevamente la recepción antes de corregir la vinculación ingresada.")
    def _producto_y_base_activos(self, producto_id):
        producto = self.catalogo.obtener_producto(producto_id)
        if not producto or not producto.activo:
            raise ReglaCatalogoError("Seleccione un producto activo.")
        bases = [
            presentacion
            for presentacion in self.catalogo.listar_presentaciones(producto_id)
            if presentacion.es_base
        ]
        if len(bases) != 1 or not bases[0].activa:
            raise ReglaCatalogoError(
                "El producto debe tener una única presentación base activa."
            )
        return producto, bases[0]
    @staticmethod
    def _cantidad_pcs(linea):
        cantidad = Decimal(str(linea["cantidad"]))
        if cantidad <= 0 or cantidad != cantidad.to_integral_value():
            raise ReglaCatalogoError(
                "La cantidad PCS debe ser un entero positivo para ingresar a Inventario."
            )
        return cantidad
    def _factor(self,pid,producto):
        ps=self.catalogo.listar_presentaciones(producto);mapa={p.id_presentacion:p for p in ps};p=mapa.get(pid);total=1
        if not p:raise ReglaCatalogoError("Presentación no válida.")
        while not p.es_base:total*=p.cantidad_contenida;p=mapa.get(p.presentacion_contenida_id)
        return total
