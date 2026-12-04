import hashlib
import json
from apps.inventory.domain.exceptions import ConflictoInventario, ErrorInventario, NoEncontradoInventario


class InventarioService:
    def __init__(self, repo, repo_catalogo): self.repo = repo; self.catalogo = repo_catalogo

    def resumen(self, producto_id):
        if not self.catalogo.obtener_producto(producto_id): raise NoEncontradoInventario("Producto no encontrado.")
        return self.repo.resumen_producto(producto_id)

    def listar(self,texto=None,ubicacion_id=None,apertura=None,bajo_minimo=False,incluir_inactivos=False,pagina=1,tamano=12,con_ingresos_pendientes=False):
        if apertura not in (None,"","pendiente","iniciada"):raise ErrorInventario("Filtro de apertura no válido.")
        filas,total=self.repo.listar_existencias_paginadas(texto,ubicacion_id,apertura or None,bajo_minimo,incluir_inactivos,con_ingresos_pendientes,pagina,tamano)
        return {"resultados":filas,"total":total,"pagina":pagina,"tamano_pagina":tamano,"total_paginas":max(1,(total+tamano-1)//tamano)}

    def detalle(self,producto_id):
        if not self.catalogo.obtener_producto(producto_id):raise NoEncontradoInventario("Producto no encontrado.")
        return self.repo.detalle_producto(producto_id)

    def compras(self,producto_id):
        if not self.catalogo.obtener_producto(producto_id):raise NoEncontradoInventario("Producto no encontrado.")
        return {"compras":self.repo.listar_compras_producto(producto_id)}

    def configurar(self,producto_id,stock_minimo_base,ubicacion_ids):
        if not self.catalogo.obtener_producto(producto_id):raise NoEncontradoInventario("Producto no encontrado.")
        if stock_minimo_base is not None and (isinstance(stock_minimo_base,bool) or int(stock_minimo_base)!=stock_minimo_base or stock_minimo_base<0):raise ErrorInventario("El stock mínimo debe ser un entero mayor o igual a cero.")
        ids=list(dict.fromkeys(ubicacion_ids));ubicaciones=[]
        for ubicacion_id in ids:
            u=self.repo.obtener_ubicacion(ubicacion_id)
            if not u or not u["activa"]:raise ErrorInventario("Seleccione ubicaciones activas.")
            if u["tipo"]=="zona":raise ErrorInventario("Asigne una estructura o posición, no una zona completa.")
            ubicaciones.append(u)
        seleccion=set(ids)
        if any(u["padre_id"] in seleccion for u in ubicaciones):raise ErrorInventario("Seleccione la estructura completa o una de sus posiciones, no ambas. Si conoce la posición exacta, deje seleccionada solo la posición.")
        return self.repo.configurar_producto(producto_id,stock_minimo_base,ids)

    def listar_ubicaciones(self,incluir_inactivas=False):return self.repo.listar_ubicaciones(incluir_inactivas)

    def crear_ubicacion(self,dto):
        tipo=(dto.tipo or "").strip().lower();numero=dto.numero;padre=None
        if tipo not in ("zona","estructura","posicion"):raise ErrorInventario("Tipo de ubicación no válido.")
        if not isinstance(numero,int) or isinstance(numero,bool) or numero<1 or numero>999:raise ErrorInventario("El número de la ubicación debe estar entre 1 y 999.")
        if tipo=="zona" and dto.padre_id is not None:raise ErrorInventario("Una zona no tiene ubicación padre.")
        if tipo!="zona":
            padre=self.repo.obtener_ubicacion(dto.padre_id)
            esperado="zona" if tipo=="estructura" else "estructura"
            if not padre or not padre["activa"] or padre["tipo"]!=esperado:raise ErrorInventario(f"Una {tipo} debe depender de una {esperado} activa.")
        padre_id=padre["id_ubicacion"] if padre else None
        prefijo,nombre_base={"zona":("Z","Almacén"),"estructura":("E","Estante"),"posicion":("P","Nivel")}[tipo]
        codigo=f"{prefijo}{numero:02d}";nombre=f"{nombre_base} {numero}"
        if self.repo.existe_codigo_ubicacion(codigo,padre_id):raise ConflictoInventario("Ya existe ese código dentro de la ubicación padre.")
        return self.repo.crear_ubicacion({"tipo":tipo,"codigo":codigo,"nombre":nombre,"descripcion":(dto.referencia or "").strip(),"padre_id":padre_id})

    def actualizar_ubicacion(self,ubicacion_id,referencia):
        ubicacion=self.repo.obtener_ubicacion(ubicacion_id)
        if not ubicacion:raise NoEncontradoInventario("Ubicación no encontrada.")
        return self.repo.actualizar_ubicacion(ubicacion_id,ubicacion["nombre"],(referencia or "").strip())

    def desactivar_ubicacion(self,ubicacion_id):
        u=self.repo.obtener_ubicacion(ubicacion_id)
        if not u:raise NoEncontradoInventario("Ubicación no encontrada.")
        if not u["activa"]:return u
        if self.repo.ubicacion_tiene_dependencias(ubicacion_id):raise ConflictoInventario("Retire productos y desactive primero las ubicaciones hijas activas.")
        return self.repo.desactivar_ubicacion(ubicacion_id)

    def confirmar_apertura(self, dto):
        if dto.filas:
            presentaciones = self.catalogo.listar_presentaciones(dto.producto_id)
            base = next((p for p in presentaciones if p.es_base), None)
            if not base:
                raise ErrorInventario("El producto no tiene una presentación base válida.")
            if len(dto.filas) != 1 or dto.filas[0].presentacion_id != base.id_presentacion:
                raise ErrorInventario("La cantidad inicial solo puede registrarse en la presentación base.")
        filas = self._normalizar(dto.producto_id, dto.filas)
        if not filas and not dto.confirma_cero: raise ErrorInventario("Confirme expresamente la apertura en cero o registre cantidades.")
        return self._idempotente(dto.clave_idempotencia, {"tipo":"apertura","producto":dto.producto_id,"filas":filas}, lambda h: self.repo.confirmar_apertura(dto.producto_id, filas, dto.clave_idempotencia, h, dto.usuario_id))

    def registrar_ingreso(self, dto):
        filas = self._normalizar(dto.producto_id, dto.filas)
        if not filas: raise ErrorInventario("El ingreso requiere cantidades positivas.")
        return self._idempotente(dto.clave_idempotencia, {"tipo":"ingreso","producto":dto.producto_id,"filas":filas,"referencia":dto.referencia_origen}, lambda h: self.repo.registrar_ingreso(dto.producto_id, filas, dto.referencia_origen, dto.clave_idempotencia, h, dto.usuario_id))

    def registrar_salida_venta(self,dto):
        if not dto.filas:raise ErrorInventario("La salida requiere al menos una cantidad.")
        filas=[]
        for fila in dto.filas:
            normalizada=self._normalizar(fila.producto_id,[fila])[0];normalizada["producto_id"]=fila.producto_id;filas.append(normalizada)
        datos={"tipo":"salida_venta","filas":filas,"referencia":dto.referencia_origen}
        huella=self._huella(datos);existente=self.repo.obtener_operacion_por_origen("ventas",dto.referencia_origen)
        if existente:
            if existente["huella_solicitud"]!=huella:raise ConflictoInventario("La referencia de venta ya fue aplicada con datos diferentes.")
            return existente
        return self._idempotente(dto.clave_idempotencia,datos,lambda h:self.repo.registrar_salida(filas,dto.referencia_origen,dto.clave_idempotencia,h,dto.usuario_id))

    def _normalizar(self, producto_id, filas):
        presentaciones = self.catalogo.listar_presentaciones(producto_id); mapa={p.id_presentacion:p for p in presentaciones}; salida=[]
        for fila in filas:
            if isinstance(fila.cantidad, bool) or fila.cantidad <= 0 or int(fila.cantidad)!=fila.cantidad: raise ErrorInventario("Las cantidades deben ser enteros positivos.")
            p=mapa.get(fila.presentacion_id)
            if not p: raise ErrorInventario("La presentación no pertenece al producto.")
            if not p.activa: raise ErrorInventario("La presentación está desactivada.")
            factor=self._factor(p,mapa)
            salida.append({"presentacion_id":p.id_presentacion,"cantidad":int(fila.cantidad),"factor":factor})
        return salida

    @staticmethod
    def _factor(p,mapa):
        total=1; vistos=set()
        while not p.es_base:
            if p.id_presentacion in vistos: raise ErrorInventario("La cadena de presentaciones no es válida.")
            vistos.add(p.id_presentacion); total*=p.cantidad_contenida; p=mapa.get(p.presentacion_contenida_id)
            if not p: raise ErrorInventario("La presentación no llega a la unidad base.")
        return total

    def _idempotente(self, clave, datos, crear):
        if not (clave or "").strip(): raise ErrorInventario("La clave de idempotencia es obligatoria.")
        huella=self._huella(datos); existente=self.repo.obtener_operacion_por_clave(clave)
        if existente:
            if existente["huella_solicitud"] != huella: raise ConflictoInventario("La clave de idempotencia ya fue usada con datos diferentes.")
            return existente
        return crear(huella)

    @staticmethod
    def _huella(datos):return hashlib.sha256(json.dumps(datos,sort_keys=True,separators=(",",":")).encode()).hexdigest()
