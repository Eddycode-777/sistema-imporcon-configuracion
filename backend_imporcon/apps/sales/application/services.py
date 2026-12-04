import hashlib
import json

from apps.sales.application.interfaces import NotificadorPedidosNulo
from apps.sales.domain.constants import ESTADOS_CON_RESERVA
from apps.sales.domain.exceptions import ConflictoPedido, PedidoNoEncontrado, ReglaPedido
from apps.sales.domain.validators import validar_cantidad, validar_fecha_entrega, validar_motivo


class PedidosService:
    def __init__(self, repo, integraciones, uow, reloj, notificador=None):
        self.repo = repo
        self.integraciones = integraciones
        self.uow = uow
        self.reloj = reloj
        self.notificador = notificador or NotificadorPedidosNulo()

    def listar(self, filtros):
        return self.repo.listar(filtros)

    def detalle(self, pedido_id):
        return self._enriquecer(self._pedido(pedido_id))

    def opciones(self):
        return self.integraciones.opciones()

    def crear(self, dto, usuario_id):
        datos = self._normalizar_borrador(dto)
        clave, huella = self._idempotencia_creacion(dto, datos, "crear_borrador")
        with self.uow.atomic():
            existente = self.repo.pedido_por_clave(clave)
            if existente:
                self._validar_reintento(existente, huella)
                return self._enriquecer(existente)
            datos.update({"clave_idempotencia": clave, "huella_solicitud": huella})
            pedido = self.repo.crear(datos, usuario_id, self.reloj.ahora())
        return self._enriquecer(pedido)

    def crear_confirmado(self, dto, usuario_id):
        datos = self._normalizar_borrador(dto)
        clave, huella = self._idempotencia_creacion(dto, datos, "crear_confirmado")
        with self.uow.atomic():
            existente = self.repo.pedido_por_clave(clave)
            if existente:
                self._validar_reintento(existente, huella)
                return self._enriquecer(existente)
            datos.update({"clave_idempotencia": clave, "huella_solicitud": huella})
            pedido = self.repo.crear(datos, usuario_id, self.reloj.ahora())
            return self.confirmar(pedido["id_pedido"], usuario_id)

    def actualizar(self, pedido_id, dto, usuario_id):
        raise ConflictoPedido("Los pedidos no pueden editarse después de su creación.")

    def confirmar(self, pedido_id, usuario_id):
        ahora = self.reloj.ahora()
        with self.uow.atomic():
            pedido = self._pedido(pedido_id, bloquear=True)
            if pedido["estado"] != "borrador":
                raise ConflictoPedido("El pedido ya no está en borrador.")
            if not pedido["cliente_id"]:
                raise ReglaPedido("Seleccione un cliente antes de confirmar.")
            cliente = self.integraciones.cliente(pedido["cliente_id"])
            if not cliente or not cliente["activo"]:
                raise ReglaPedido("El cliente seleccionado no está activo.")
            validar_fecha_entrega(pedido["fecha_hora_entrega"])
            if pedido["fecha_hora_entrega"] <= ahora:
                raise ReglaPedido("La fecha de entrega debe ser posterior al momento actual.")
            if not pedido["detalles"]:
                raise ReglaPedido("Agregue al menos un producto al pedido.")
            preparador_ids = [p["usuario_id"] for p in pedido["preparadores"]]
            self._validar_preparadores(preparador_ids, requeridos=True)
            producto_ids = sorted({d["producto_id"] for d in pedido["detalles"]})
            bloqueados = set(self.integraciones.bloquear_inventario(producto_ids))
            snapshots = {}
            requeridos = {}
            for detalle in pedido["detalles"]:
                contexto = self.integraciones.presentacion(detalle["producto_id"], detalle["presentacion_id"])
                if not contexto or not contexto["producto_activo"] or not contexto["presentacion_activa"]:
                    raise ReglaPedido(f"El producto o presentación de la línea #{detalle['id_detalle']} ya no está activo.")
                if contexto["precio_base"] is None:
                    raise ReglaPedido(f"{contexto['producto_nombre']} no tiene precio base configurado.")
                cantidad_base = detalle["cantidad_vigente"] * contexto["factor"]
                snapshots[detalle["id_detalle"]] = {"factor": contexto["factor"], "cantidad_base": cantidad_base, "precio_base": contexto["precio_base"]}
                requeridos[detalle["producto_id"]] = requeridos.get(detalle["producto_id"], 0) + cantidad_base
            for producto_id, solicitado in requeridos.items():
                saldo = self.integraciones.stock_fisico(producto_id)
                if producto_id not in bloqueados or saldo is None:
                    raise ReglaPedido(f"El producto #{producto_id} todavía no tiene apertura de inventario confirmada.")
                reservado = self.repo.reservado_producto(producto_id, excluir_pedido_id=pedido_id)
                disponible = saldo - reservado
                if solicitado > disponible:
                    raise ConflictoPedido(f"Stock disponible insuficiente para el producto #{producto_id}: solicitado {solicitado}, disponible {disponible}.")
            self.repo.confirmar(pedido_id, snapshots, usuario_id, ahora)
        return self.detalle(pedido_id)

    def cancelar(self, pedido_id, motivo, usuario_id):
        validar_motivo(motivo, "motivo de cancelación")
        with self.uow.atomic():
            pedido = self._pedido(pedido_id, bloquear=True)
            if pedido["estado"] == "cancelado":
                return self._enriquecer(pedido)
            if pedido["estado"] == "convertido_venta":
                raise ConflictoPedido("El pedido ya no puede cancelarse.")
            self.repo.cancelar(pedido_id, motivo.strip(), usuario_id, self.reloj.ahora())
        return self.detalle(pedido_id)

    def asignar(self, pedido_id, usuario_ids, usuario_id):
        raise ConflictoPedido("Los preparadores no pueden modificarse después de crear el pedido.")

    def escanear(self, dto):
        codigo = (dto.codigo or "").strip()
        if not codigo:
            raise ReglaPedido("Escanee o escriba un código de barras.")
        contexto = self.integraciones.codigo(codigo)
        if not contexto:
            raise ReglaPedido("El código no existe o fue retirado del catálogo.")
        return self._registrar(dto, contexto, "escaneo", codigo)

    def consultar_producto(self, codigo):
        valor = (codigo or "").strip()
        if not valor:
            raise ReglaPedido("Escanee o escriba un código.")
        producto = self.integraciones.consultar_codigo(valor)
        if not producto:
            raise PedidoNoEncontrado("Código no registrado en el sistema.")
        return producto

    def contar(self, dto):
        validar_cantidad(dto.cantidad)
        if not dto.producto_id or not dto.presentacion_id:
            raise ReglaPedido("Seleccione el producto y la presentación contada.")
        contexto = self.integraciones.presentacion(dto.producto_id, dto.presentacion_id)
        if not contexto or not contexto["producto_activo"] or not contexto["presentacion_activa"]:
            raise ReglaPedido("La presentación seleccionada no está disponible.")
        return self._registrar(dto, contexto, "conteo", "")

    def tomar_producto(self, pedido_id, producto_id, usuario_id):
        with self.uow.atomic():
            pedido = self._pedido(pedido_id, bloquear=True)
            self._validar_preparacion(pedido, usuario_id)
            objetivo = self._objetivo_producto(pedido, producto_id)
            if objetivo <= 0:
                raise ReglaPedido("El producto no pertenece al pedido.")
            if self.repo.progreso_producto(pedido_id, producto_id) >= objetivo:
                raise ConflictoPedido("El producto ya se encuentra completamente preparado.")
            self._asegurar_asignacion_producto(pedido, producto_id, usuario_id)
        return self.detalle(pedido_id)

    def liberar_producto(self, pedido_id, producto_id, usuario_id):
        with self.uow.atomic():
            pedido = self._pedido(pedido_id, bloquear=True)
            self._validar_preparacion(pedido, usuario_id)
            if self._objetivo_producto(pedido, producto_id) <= 0:
                raise ReglaPedido("El producto no pertenece al pedido.")
            if len(pedido["preparadores"]) <= 1:
                return self._enriquecer(pedido)
            asignacion = self.repo.asignacion_producto(pedido_id, producto_id)
            if not asignacion:
                return self._enriquecer(pedido)
            if asignacion["usuario_id"] != usuario_id:
                raise ConflictoPedido(f"{asignacion['nombre_completo']} estÃ¡ preparando este producto.")
            self.repo.liberar_producto(
                pedido_id, producto_id, usuario_id, self.reloj.ahora(), "manual",
            )
        return self.detalle(pedido_id)

    def _registrar(self, dto, contexto, tipo, codigo):
        clave = (dto.clave_idempotencia or "").strip()
        if not clave:
            raise ReglaPedido("La clave de idempotencia es obligatoria.")
        cantidad = dto.cantidad or 1
        validar_cantidad(cantidad)
        datos_huella = {"pedido": dto.pedido_id, "tipo": tipo, "codigo": codigo, "producto": contexto["producto_id"], "presentacion": contexto["presentacion_id"], "cantidad": cantidad}
        huella = self._huella(datos_huella)
        with self.uow.atomic():
            existente = self.repo.evento_por_clave(clave)
            if existente:
                if existente["huella_solicitud"] != huella:
                    raise ConflictoPedido("La clave de idempotencia ya fue usada con otra lectura.")
                return self.detalle(dto.pedido_id)
            pedido = self._pedido(dto.pedido_id, bloquear=True)
            self._validar_preparacion(pedido, dto.usuario_id)
            objetivo = sum((d["cantidad_base_reservada"] or 0) for d in pedido["detalles"] if d["producto_id"] == contexto["producto_id"])
            if objetivo <= 0:
                raise ReglaPedido("El producto escaneado no pertenece al pedido.")
            preparado = self.repo.progreso_producto(dto.pedido_id, contexto["producto_id"])
            delta = cantidad * contexto["factor"]
            if delta > objetivo - preparado:
                raise ConflictoPedido(f"La lectura agrega {delta} unidades base, pero solo faltan {max(objetivo - preparado, 0)}.")
            self._asegurar_asignacion_producto(pedido, contexto["producto_id"], dto.usuario_id)
            self.repo.registrar_evento({
                "pedido_id": dto.pedido_id, "producto_id": contexto["producto_id"],
                "presentacion_escaneada_id": contexto["presentacion_id"], "tipo": tipo,
                "codigo_leido": codigo, "cantidad_presentacion": cantidad,
                "factor_base_snapshot": contexto["factor"], "delta_cantidad_base": delta,
                "usuario_id": dto.usuario_id, "fecha_hora": self.reloj.ahora(),
                "observacion": "", "clave_idempotencia": clave, "huella_solicitud": huella,
            })
            if preparado + delta == objetivo and len(pedido["preparadores"]) > 1:
                self.repo.liberar_producto(
                    dto.pedido_id, contexto["producto_id"], dto.usuario_id,
                    self.reloj.ahora(), "completado",
                )
        return self.detalle(dto.pedido_id)

    def revertir(self, pedido_id, evento_id, motivo, clave, usuario_id):
        validar_motivo(motivo, "motivo de reversión")
        if not (clave or "").strip():
            raise ReglaPedido("La clave de idempotencia es obligatoria.")
        huella = self._huella({"pedido": pedido_id, "evento": evento_id, "motivo": motivo.strip()})
        with self.uow.atomic():
            existente = self.repo.evento_por_clave(clave)
            if existente:
                if existente["huella_solicitud"] != huella:
                    raise ConflictoPedido("La clave de idempotencia ya fue utilizada.")
                return self.detalle(pedido_id)
            pedido = self._pedido(pedido_id, bloquear=True)
            self._validar_preparacion(pedido, usuario_id)
            evento = self.repo.obtener_evento(evento_id, bloquear=True)
            if not evento or evento["pedido_id"] != pedido_id or evento["delta_cantidad_base"] <= 0:
                raise ReglaPedido("Seleccione un evento positivo del mismo pedido.")
            if evento["tiene_reversion"]:
                raise ConflictoPedido("La lectura ya fue revertida.")
            self.repo.registrar_evento({
                "pedido_id": pedido_id, "producto_id": evento["producto_id"],
                "presentacion_escaneada_id": evento["presentacion_id"], "tipo": "reversion",
                "codigo_leido": evento["codigo_leido"], "cantidad_presentacion": evento["cantidad_presentacion"],
                "factor_base_snapshot": evento["factor_base_snapshot"], "delta_cantidad_base": -evento["delta_cantidad_base"],
                "evento_revertido_id": evento_id, "usuario_id": usuario_id, "fecha_hora": self.reloj.ahora(),
                "observacion": motivo.strip(), "clave_idempotencia": clave, "huella_solicitud": huella,
            })
        return self.detalle(pedido_id)

    def reportar_faltante(self, dto):
        validar_cantidad(dto.cantidad_base_faltante, "cantidad faltante")
        validar_motivo(dto.descripcion, "detalle del faltante")
        with self.uow.atomic():
            pedido = self._pedido(dto.pedido_id, bloquear=True)
            self._validar_preparacion(pedido, dto.usuario_id)
            if not any(d["producto_id"] == dto.producto_id for d in pedido["detalles"]):
                raise ReglaPedido("El producto no pertenece al pedido.")
            if self.repo.incidencia_abierta(dto.pedido_id, dto.producto_id):
                raise ConflictoPedido("Ya existe un faltante abierto para este producto.")
            incidencia = self.repo.crear_incidencia({
                "pedido_id": dto.pedido_id, "producto_id": dto.producto_id,
                "cantidad_base_faltante": dto.cantidad_base_faltante,
                "descripcion": dto.descripcion.strip(), "reportado_por_id": dto.usuario_id,
                "fecha_reporte": self.reloj.ahora(),
            })
        return incidencia

    def resolver_faltante(self, dto):
        validar_motivo(dto.resolucion, "detalle de resolución")
        with self.uow.atomic():
            incidencia = self.repo.obtener_incidencia(dto.incidencia_id, bloquear=True)
            if not incidencia:
                raise PedidoNoEncontrado("Incidencia no encontrada.")
            if incidencia["estado"] != "abierta":
                raise ConflictoPedido("La incidencia ya fue resuelta.")
            pedido = self._pedido(incidencia["pedido_id"], bloquear=True)
            if pedido["estado"] not in ["pendiente_preparacion", "en_preparacion"]:
                raise ConflictoPedido("El pedido ya no admite ajustes por faltante.")
            if dto.detalle_id is not None:
                detalle = next((d for d in pedido["detalles"] if d["id_detalle"] == dto.detalle_id and d["producto_id"] == incidencia["producto_id"]), None)
                if not detalle:
                    raise ReglaPedido("El detalle no corresponde al producto con faltante.")
                nueva = dto.nueva_cantidad_vigente
                if nueva is None or isinstance(nueva, bool) or nueva < 0 or nueva >= detalle["cantidad_vigente"]:
                    raise ReglaPedido("La nueva cantidad debe ser un entero menor a la cantidad vigente.")
                factor = detalle["factor_base"] or 0
                otros = sum((d["cantidad_base_reservada"] or 0) for d in pedido["detalles"] if d["producto_id"] == incidencia["producto_id"] and d["id_detalle"] != detalle["id_detalle"])
                nuevo_objetivo = otros + nueva * factor
                preparado = self.repo.progreso_producto(pedido["id_pedido"], incidencia["producto_id"])
                if nuevo_objetivo < preparado:
                    raise ConflictoPedido(f"La cantidad ajustada no puede ser menor a las {preparado} unidades ya preparadas.")
                self.repo.ajustar_detalle(detalle["id_detalle"], nueva, nueva * factor, dto.usuario_id, self.reloj.ahora())
            self.repo.resolver_incidencia(dto.incidencia_id, dto.resolucion.strip(), dto.usuario_id, self.reloj.ahora())
        return self.detalle(incidencia["pedido_id"])

    def finalizar(self, pedido_id, usuario_id):
        with self.uow.atomic():
            pedido = self._pedido(pedido_id, bloquear=True)
            if pedido["estado"] == "preparado":
                return self._enriquecer(pedido)
            self._validar_preparacion(pedido, usuario_id)
            if any(i["estado"] == "abierta" for i in pedido.get("incidencias", [])):
                raise ConflictoPedido("Resuelva los faltantes antes de finalizar.")
            productos = {d["producto_id"] for d in pedido["detalles"]}
            for producto_id in productos:
                objetivo = sum((d["cantidad_base_reservada"] or 0) for d in pedido["detalles"] if d["producto_id"] == producto_id)
                preparado = self.repo.progreso_producto(pedido_id, producto_id)
                if preparado != objetivo:
                    raise ConflictoPedido(f"El producto #{producto_id} requiere {objetivo} unidades base y tiene {preparado} preparadas.")
            self.repo.marcar_preparado(pedido_id, usuario_id, self.reloj.ahora())
            self.notificador.pedido_preparado(pedido_id)
        return self.detalle(pedido_id)

    def _normalizar_borrador(self, dto):
        lineas = {}
        for linea in dto.lineas:
            validar_cantidad(linea.cantidad)
            contexto = self.integraciones.presentacion(linea.producto_id, linea.presentacion_id)
            if not contexto or not contexto["producto_activo"] or not contexto["presentacion_activa"]:
                raise ReglaPedido("Seleccione productos y presentaciones activos.")
            clave = (linea.producto_id, linea.presentacion_id)
            lineas[clave] = lineas.get(clave, 0) + linea.cantidad
        preparadores = list(dict.fromkeys(dto.preparador_ids))
        self._validar_preparadores(preparadores, requeridos=False)
        if dto.cliente_id is not None:
            cliente = self.integraciones.cliente(dto.cliente_id)
            if not cliente or not cliente["activo"]:
                raise ReglaPedido("Seleccione un cliente activo.")
        return {
            "cliente_id": dto.cliente_id, "fecha_hora_entrega": dto.fecha_hora_entrega,
            "observaciones": (dto.observaciones or "").strip(),
            "lineas": [{"producto_id": k[0], "presentacion_id": k[1], "cantidad": v} for k, v in lineas.items()],
            "preparador_ids": preparadores,
        }

    @staticmethod
    def _idempotencia_creacion(dto, datos, operacion):
        clave = (dto.clave_idempotencia or "").strip()
        if not clave:
            raise ReglaPedido("La clave de idempotencia es obligatoria.")
        huella = PedidosService._huella({"operacion": operacion, **datos})
        return clave, huella

    @staticmethod
    def _validar_reintento(pedido, huella):
        if pedido.get("huella_solicitud") != huella:
            raise ConflictoPedido(
                "La clave de idempotencia del pedido ya fue usada con datos diferentes."
            )

    def _validar_preparadores(self, ids, requeridos):
        if requeridos and not ids:
            raise ReglaPedido("Asigne al menos un preparador antes de confirmar.")
        if ids and len(self.integraciones.usuarios_activos(ids)) != len(set(ids)):
            raise ReglaPedido("Todos los preparadores deben ser usuarios activos.")

    def _validar_preparacion(self, pedido, usuario_id):
        if pedido["estado"] not in ["pendiente_preparacion", "en_preparacion"]:
            raise ConflictoPedido("El pedido no se encuentra en preparación.")
        if usuario_id not in {p["usuario_id"] for p in pedido["preparadores"]}:
            raise ReglaPedido("El usuario debe estar asignado para preparar este pedido.")
        if not self.integraciones.usuarios_activos([usuario_id]):
            raise ReglaPedido("El usuario asignado ya no se encuentra activo.")

    def _asegurar_asignacion_producto(self, pedido, producto_id, usuario_id):
        if len(pedido["preparadores"]) <= 1:
            return
        asignacion = self.repo.asignacion_producto(pedido["id_pedido"], producto_id)
        if asignacion and asignacion["usuario_id"] != usuario_id:
            raise ConflictoPedido(
                f"{asignacion['nombre_completo']} estÃ¡ preparando este producto. Selecciona otro producto.",
            )
        if not asignacion:
            self.repo.tomar_producto(
                pedido["id_pedido"], producto_id, usuario_id, self.reloj.ahora(),
            )

    @staticmethod
    def _objetivo_producto(pedido, producto_id):
        return sum(
            (detalle["cantidad_base_reservada"] or 0)
            for detalle in pedido["detalles"] if detalle["producto_id"] == producto_id
        )

    def _pedido(self, pedido_id, bloquear=False):
        pedido = self.repo.obtener(pedido_id, bloquear=bloquear)
        if not pedido:
            raise PedidoNoEncontrado("Pedido no encontrado.")
        return pedido

    def _enriquecer(self, pedido):
        if not pedido:
            return pedido
        resumen = {}
        for detalle in pedido["detalles"]:
            producto_id = detalle["producto_id"]
            item = resumen.setdefault(producto_id, {
                "producto_id": producto_id, "producto_nombre": detalle["producto_nombre"],
                "objetivo_base": 0, "preparado_base": detalle["cantidad_base_preparada"],
                "ubicaciones": detalle["ubicaciones"], "foto_url": detalle["foto_url"],
            })
            item["objetivo_base"] += detalle["cantidad_base_reservada"] or 0
        asignaciones = {
            asignacion["producto_id"]: asignacion
            for asignacion in pedido.get("asignaciones_productos", [])
        }
        for item in resumen.values():
            item["pendiente_base"] = max(item["objetivo_base"] - item["preparado_base"], 0)
            saldo = self.integraciones.stock_fisico(item["producto_id"])
            reservado = self.repo.reservado_producto(item["producto_id"], excluir_pedido_id=pedido["id_pedido"])
            item["stock_fisico"] = saldo
            item["stock_reservado_otros"] = reservado
            item["stock_disponible"] = None if saldo is None else saldo - reservado
            item["preparador_actual"] = asignaciones.get(item["producto_id"])
        pedido["resumen_productos"] = list(resumen.values())
        pedido["requiere_asignacion_productos"] = len(pedido["preparadores"]) > 1
        return pedido

    @staticmethod
    def _huella(datos):
        return hashlib.sha256(
            json.dumps(datos, sort_keys=True, separators=(",", ":"), default=str).encode()
        ).hexdigest()
