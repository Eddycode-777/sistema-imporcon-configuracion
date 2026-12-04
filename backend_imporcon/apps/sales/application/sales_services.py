import hashlib
import json
import calendar
from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP


from apps.inventory.application.dtos import FilaSalidaDTO, SalidaVentaDTO
from apps.sales.application.sales_dtos import CrearPlanPagoDTO
from apps.sales.domain.exceptions import ConflictoVenta, ReglaVenta, VentaNoEncontrada
from apps.security.application.dtos.audit_dto import RegistrarEventoDTO
from apps.security.domain.constants import ResultadoEvento, SeveridadEvento, TipoEvento


CENTAVO = Decimal("0.01")


def _dinero(valor):
    return Decimal(str(valor)).quantize(CENTAVO, rounding=ROUND_HALF_UP)


def _huella(datos):
    return hashlib.sha256(json.dumps(datos, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


class VentasService:
    def __init__(self, repo, integraciones, inventario, uow, reloj, documentos=None, auditoria=None):
        self.repo = repo
        self.integraciones = integraciones
        self.inventario = inventario
        self.uow = uow
        self.reloj = reloj
        self.documentos = documentos
        self.auditoria = auditoria

    def opciones(self):
        datos = self.integraciones.opciones()
        cliente_ids = [cliente["id_cliente"] for cliente in datos["clientes"]]
        exposiciones = self.repo.exposiciones_crediticias(cliente_ids)
        descuentos = self.repo.descuentos_habituales()
        for cliente in datos["clientes"]:
            ficha = cliente
            exposicion = exposiciones.get(
                cliente["id_cliente"],
                {"creditos_activos": 0, "deuda_total": Decimal("0.00")},
            )
            deuda_total = _dinero(exposicion["deuda_total"])
            limite_monto = _dinero(ficha["limite_credito_bs"])
            limite_cantidad = ficha["limite_creditos_activos"]
            cliente.update({
                "estado_credito": ficha["estado_credito"],
                "correo": ficha["correo"],
                "descuento_habitual": str(descuentos.get(ficha["clasificacion"], Decimal("0.00"))),
                "deuda_total": str(deuda_total),
                "creditos_activos": exposicion["creditos_activos"],
                "limite_creditos_activos": limite_cantidad,
                "limite_credito_bs": str(limite_monto),
                "creditos_disponibles": max(0, limite_cantidad - exposicion["creditos_activos"]),
                "cupo_credito_disponible_bs": str(max(Decimal("0.00"), limite_monto - deuda_total)),
                "puede_nuevo_credito": (
                    ficha["estado_credito"] == "habilitado"
                    and exposicion["creditos_activos"] < limite_cantidad
                    and deuda_total < limite_monto
                ),
            })
        return datos

    def listar(self, filtros):
        return self.repo.listar_ventas(filtros)

    def detalle(self, venta_id):
        venta = self.repo.obtener_venta(venta_id)
        if not venta:
            raise VentaNoEncontrada("Venta no encontrada.")
        return venta

    def listar_pagos(self, cliente_id=None):
        return {"resultados": self.repo.listar_pagos(cliente_id)}

    def detalle_pago(self, pago_id):
        pago = self.repo.obtener_pago(pago_id)
        if not pago:
            raise VentaNoEncontrada("Pago no encontrado.")
        return pago

    def documento_venta(self, venta_id):
        return self.documentos.ticket_venta(self.detalle(venta_id))

    def documento_pago(self, pago_id):
        return self.documentos.recibo_pago(self.detalle_pago(pago_id))

    def enviar_documento(self, tipo, objeto_id, destinatario, usuario_id):
        ahora = self.reloj.ahora()
        if tipo == "venta":
            objeto = self.detalle(objeto_id)
            contenido = self.documentos.ticket_venta(objeto)
            nombre = f"{objeto['codigo']}.pdf"
            asunto = f"Nota/Ticket de venta {objeto['codigo']}"
            envio = self.repo.crear_envio(
                tipo_documento="ticket_venta", venta_id=objeto_id,
                destinatario=destinatario, solicitado_por_id=usuario_id,
                fecha_solicitud=ahora,
            )
        elif tipo == "pago":
            objeto = self.detalle_pago(objeto_id)
            contenido = self.documentos.recibo_pago(objeto)
            nombre = f"{objeto['codigo']}.pdf"
            asunto = f"Recibo de pago {objeto['codigo']}"
            envio = self.repo.crear_envio(
                tipo_documento="recibo_pago", pago_id=objeto_id,
                destinatario=destinatario, solicitado_por_id=usuario_id,
                fecha_solicitud=ahora,
            )
        else:
            raise ReglaVenta("Tipo de documento no válido.")
        try:
            self.documentos.enviar(
                destinatario, asunto,
                "Adjuntamos su documento comercial de IMPORCON S.R.L.",
                nombre, contenido,
            )
            self.repo.finalizar_envio(envio.pk, "enviado", referencia=nombre)
        except Exception as exc:
            self.repo.finalizar_envio(envio.pk, "fallido", error=str(exc))
        envio.refresh_from_db()
        return {"id_envio": envio.pk, "estado": envio.estado, "error": envio.error_resumido}

    def deuda_cliente(self, cliente_id):
        cliente = self._cliente(cliente_id)
        ventas = self.repo.saldos_cliente(cliente_id)
        return {
            "cliente": cliente,
            "ventas": ventas,
            "deuda_total": str(sum((_dinero(v["saldo"]) for v in ventas), Decimal("0.00"))),
        }

    def confirmar_rapida(self, dto, usuario_id):
        if not dto.lineas:
            raise ReglaVenta("Agregue al menos un producto a la venta.")
        huella = _huella(self._datos_huella_venta(dto))
        with self.uow.atomic():
            existente = self.repo.venta_por_clave(dto.clave_idempotencia)
            if existente:
                if existente["huella_solicitud"] != huella:
                    raise ConflictoVenta("La clave de idempotencia ya fue usada con datos diferentes.")
                return existente
            cliente = self._validar_cliente_venta(dto)
            descuento = self.repo.descuento_habitual(cliente["clasificacion"])
            lineas = self._lineas_rapidas(dto.lineas, descuento)
            producto_ids = [l["producto_id"] for l in lineas]
            self.integraciones.bloquear_inventario(producto_ids)
            for linea in lineas:
                fisico = self.integraciones.stock_fisico(linea["producto_id"])
                reservado = self.repo.reservado_producto(linea["producto_id"])
                if fisico is None or linea["cantidad_base"] > fisico - reservado:
                    raise ConflictoVenta(f"Stock disponible insuficiente para {linea['descripcion_snapshot']}.")
            return self._crear_confirmada(dto, cliente, lineas, usuario_id, huella)

    def convertir_pedido(self, dto, usuario_id):
        if not dto.pedido_id:
            raise ReglaVenta("Indique el pedido preparado que se convertirá en venta.")
        huella = _huella(self._datos_huella_venta(dto))
        with self.uow.atomic():
            existente = self.repo.venta_por_clave(dto.clave_idempotencia)
            if existente:
                if existente["huella_solicitud"] != huella:
                    raise ConflictoVenta("La clave de idempotencia ya fue usada con datos diferentes.")
                return existente
            pedido = self.repo.pedido(dto.pedido_id, bloquear=True)
            if not pedido:
                raise VentaNoEncontrada("Pedido no encontrado.")
            if pedido["estado"] != "preparado":
                raise ReglaVenta("Solo un pedido completamente preparado puede convertirse en venta.")
            if pedido["incidencias_abiertas"] or any(d["preparado"] != d["cantidad_base"] for d in pedido["detalles"]):
                raise ReglaVenta("El pedido debe tener cantidades exactas y ninguna incidencia abierta.")
            dto.cliente_id = pedido["cliente_id"]
            cliente = self._validar_cliente_venta(dto)
            descuento = self.repo.descuento_habitual(cliente["clasificacion"])
            lineas = self._calcular_lineas(pedido["detalles"], descuento)
            return self._crear_confirmada(dto, cliente, lineas, usuario_id, huella)

    def registrar_pago(self, dto, usuario_id):
        huella = _huella({
            "cliente_id": dto.cliente_id, "tipo": dto.tipo,
            "medios": [vars(m) for m in dto.medios], "aplicaciones": [vars(a) for a in dto.aplicaciones],
            "fecha_pago": dto.fecha_pago, "observacion": dto.observacion,
        })
        with self.uow.atomic():
            existente = self.repo.pago_por_clave(dto.clave_idempotencia)
            if existente:
                if existente["huella_solicitud"] != huella:
                    raise ConflictoVenta("La clave de idempotencia del pago ya fue usada con datos diferentes.")
                return existente
            cliente = self._cliente(dto.cliente_id)
            total, medios = self._validar_medios(dto.medios)
            deuda_anterior = sum((_dinero(v["saldo"]) for v in self.repo.saldos_cliente(dto.cliente_id, bloquear=True)), Decimal("0.00"))
            ahora = dto.fecha_pago or self.reloj.ahora()
            if dto.tipo not in {"pago_venta", "abono"}:
                raise ReglaVenta("El tipo de pago no es válido.")
            aplicaciones = self._aplicaciones(dto.cliente_id, total, dto.aplicaciones)
            if not aplicaciones:
                raise ReglaVenta("El pago debe aplicarse a una o más ventas con saldo.")
            datos = {
                "cliente_id": dto.cliente_id,
                "tipo": dto.tipo, "monto_total_aplicado": total, "deuda_anterior": deuda_anterior,
                "deuda_nueva": deuda_anterior - total,
                "fecha_pago": ahora, "registrado_por_id": usuario_id, "observacion": dto.observacion.strip(),
                "clave_idempotencia": dto.clave_idempotencia, "huella_solicitud": huella,
            }
            aplicaciones_venta = [{"venta_id": a["venta_id"], "monto_aplicado": a["monto_aplicado"]} for a in aplicaciones]
            pago = self.repo.crear_pago(datos, medios, aplicaciones_venta)
            self.repo.aplicar_pago_cuotas(pago["id_pago"], aplicaciones)
            resultado = self.repo.obtener_pago(pago["id_pago"])
            self._auditar_cobro(
                TipoEvento.COBRO_REGISTRADO, resultado, usuario_id,
                dto.observacion, dto.clave_idempotencia,
            )
            return resultado

    def anular_pago(self, pago_id, motivo, usuario_id, reemplazo=None):
        motivo = (motivo or "").strip()
        if len(motivo) < 3:
            raise ReglaVenta("Explique el motivo de la anulación.")
        with self.uow.atomic():
            pago = self.repo.obtener_pago(pago_id, bloquear=True)
            if not pago:
                raise VentaNoEncontrada("Pago no encontrado.")
            if pago["estado"] == "anulado":
                return pago
            afectadas = pago["aplicaciones"]
            contado_descubierto = []
            for aplicacion in afectadas:
                venta = self.repo.obtener_venta(aplicacion["venta_id"], bloquear=True)
                restante = _dinero(venta["pagado"]) - _dinero(aplicacion["monto_aplicado"])
                if venta["condicion_pago"] == "contado" and restante < _dinero(venta["total_efectivo"]):
                    contado_descubierto.append(venta)
            if contado_descubierto:
                if not reemplazo:
                    raise ReglaVenta("Una venta al contado debe conservar pago completo. Registre un pago sustituto en la misma corrección.")
                self.registrar_pago(reemplazo, usuario_id)
            self.repo.anular_pago(pago_id, motivo, usuario_id, self.reloj.ahora())
            resultado = self.repo.obtener_pago(pago_id)
            self._auditar_cobro(
                TipoEvento.COBRO_ANULADO, resultado, usuario_id,
                motivo, f"anulacion-pago:{pago_id}",
                cambios={"antes": {"estado": pago["estado"]}, "despues": {"estado": "anulado"}},
            )
            return resultado

    def crear_plan_pago(self, dto, usuario_id):
        if dto.frecuencia not in {"semanal", "quincenal", "mensual"}:
            raise ReglaVenta("Seleccione una frecuencia semanal, quincenal o mensual.")
        if isinstance(dto.numero_cuotas, bool) or dto.numero_cuotas < 1 or dto.numero_cuotas > 120:
            raise ReglaVenta("La cantidad de cuotas debe estar entre 1 y 120.")
        tasa = _dinero(dto.tasa_interes_mensual)
        if tasa < 0 or tasa > 100:
            raise ReglaVenta("El interés mensual debe estar entre 0 % y 100 %.")
        hoy = self.reloj.hoy() if hasattr(self.reloj, "hoy") else self.reloj.ahora().date()
        if dto.fecha_primera_cuota <= hoy:
            raise ReglaVenta("La primera cuota debe vencer en una fecha futura.")
        with self.uow.atomic():
            venta = self.repo.obtener_venta(dto.venta_id, bloquear=True)
            if not venta:
                raise VentaNoEncontrada("Venta no encontrada.")
            if venta["condicion_pago"] != "credito":
                raise ReglaVenta("Solo las ventas a crédito pueden tener un plan de pagos.")
            existente = self.repo.obtener_plan(venta_id=dto.venta_id, bloquear=True)
            if existente:
                mismos_datos = (
                    existente["frecuencia"] == dto.frecuencia
                    and existente["numero_cuotas"] == dto.numero_cuotas
                    and existente["fecha_primera_cuota"] == dto.fecha_primera_cuota
                    and _dinero(existente["tasa_interes_mensual"]) == tasa
                )
                if mismos_datos:
                    return existente
                raise ConflictoVenta("La venta ya tiene un plan de pagos diferente.")
            capital = _dinero(venta["saldo"])
            if capital <= 0:
                raise ReglaVenta("La venta no tiene saldo pendiente para financiar.")
            pagado_previo = _dinero(venta["pagado"])
            meses = {
                "semanal": Decimal(dto.numero_cuotas * 7) / Decimal("30"),
                "quincenal": Decimal(dto.numero_cuotas * 15) / Decimal("30"),
                "mensual": Decimal(dto.numero_cuotas),
            }[dto.frecuencia]
            interes = _dinero(capital * tasa / Decimal("100") * meses)
            total = capital + interes
            if dto.numero_cuotas > int(total * 100):
                raise ReglaVenta("La cantidad de cuotas no puede generar cuotas menores a un centavo.")
            capitales = self._distribuir(capital, dto.numero_cuotas)
            intereses = self._distribuir(interes, dto.numero_cuotas)
            cuotas = [{
                "numero": indice + 1,
                "fecha_vencimiento": self._fecha_cuota(dto.fecha_primera_cuota, dto.frecuencia, indice),
                "monto_capital": capitales[indice], "monto_interes": intereses[indice],
                "monto_total": capitales[indice] + intereses[indice],
            } for indice in range(dto.numero_cuotas)]
            return self.repo.crear_plan_pago({
                "venta_id": dto.venta_id, "frecuencia": dto.frecuencia,
                "numero_cuotas": dto.numero_cuotas, "fecha_primera_cuota": dto.fecha_primera_cuota,
                "tasa_interes_mensual": tasa, "capital_financiado": capital,
                "pagado_previo": pagado_previo, "interes_total": interes,
                "total_plan": total, "creado_por_id": usuario_id,
            }, cuotas)

    def obtener_plan_pago(self, venta_id):
        plan = self.repo.obtener_plan(venta_id=venta_id)
        if not plan:
            raise VentaNoEncontrada("Plan de pagos no encontrado.")
        return plan

    def _crear_confirmada(self, dto, cliente, lineas, usuario_id, huella):
        habitual = self.repo.descuento_habitual(cliente["clasificacion"])
        aplicado = habitual
        subtotal = sum((l["subtotal_bruto"] for l in lineas), Decimal("0.00"))
        descuento = sum((l["monto_descuento"] for l in lineas), Decimal("0.00"))
        total = sum((l["subtotal_neto"] for l in lineas), Decimal("0.00"))
        total_medios, medios = self._validar_medios(dto.medios, permitir_vacio=True)
        cubierto = total_medios
        if cubierto > total:
            raise ReglaVenta("Los pagos no pueden superar el total de la venta.")
        if dto.condicion_pago == "contado" and cubierto != total:
            raise ReglaVenta("Una venta al contado debe quedar pagada completamente.")
        if dto.condicion_pago == "contado" and dto.plan_pago:
            raise ReglaVenta("Una venta al contado no debe tener plan de pagos.")
        if dto.condicion_pago == "credito" and cliente["estado_credito"] != "habilitado":
            raise ReglaVenta("El cliente no tiene el crédito habilitado.")
        if dto.condicion_pago == "credito" and not (cliente.get("ci") or "").strip():
            raise ReglaVenta("Registre la cédula del cliente antes de confirmar una venta a crédito.")
        if dto.condicion_pago == "credito" and not dto.plan_pago:
            raise ReglaVenta("Toda venta a crédito debe incluir un plan de pagos.")
        if dto.condicion_pago == "credito" and cubierto >= total:
            raise ReglaVenta("Si el pago cubre el total de la venta, seleccione la condición contado.")
        if dto.condicion_pago == "credito":
            self._validar_limites_credito(
                cliente, self._obligacion_nuevo_credito(total - cubierto, dto.plan_pago)
            )
        ahora = self.reloj.ahora()
        datos = {
            "pedido_id": dto.pedido_id, "cliente_id": cliente["id_cliente"], "condicion_pago": dto.condicion_pago,
            "descuento_habitual_snapshot": habitual, "descuento_aplicado": aplicado,
            "motivo_descuento": "", "subtotal_bruto": subtotal,
            "monto_descuento": descuento, "total_neto": total,
            "identidad_verificada": True,
            "verificada_por_id": usuario_id, "fecha_verificacion": ahora,
            "numero_nota_fisica": (dto.numero_nota_fisica or "").strip() or None,
            "confirmada_por_id": usuario_id, "fecha_confirmacion": ahora,
            "clave_idempotencia": dto.clave_idempotencia, "huella_solicitud": huella,
        }
        venta = self.repo.crear_venta(datos, lineas)
        operacion = self.inventario.registrar_salida_venta(SalidaVentaDTO(
            filas=[FilaSalidaDTO(l["producto_id"], l["presentacion_id"], l["cantidad_presentacion"]) for l in lineas],
            referencia_origen=venta["codigo"], clave_idempotencia=f"inventario:{dto.clave_idempotencia}", usuario_id=usuario_id,
        ))
        self.repo.asociar_inventario(venta["id_venta"], operacion["id_operacion"])
        if dto.pedido_id:
            self.repo.convertir_pedido(dto.pedido_id, usuario_id, ahora)
        if total_medios > 0:
            pago_datos = {
                "cliente_id": cliente["id_cliente"], "tipo": "pago_venta",
                "monto_total_aplicado": total_medios, "deuda_anterior": total,
                "deuda_nueva": total - total_medios, "fecha_pago": ahora,
                "registrado_por_id": usuario_id, "observacion": "Pago registrado al confirmar la venta.",
                "clave_idempotencia": f"pago:{dto.clave_idempotencia}",
                "huella_solicitud": _huella({"venta": venta["id_venta"], "medios": medios}),
            }
            pago = self.repo.crear_pago(pago_datos, medios, [{"venta_id": venta["id_venta"], "monto_aplicado": total_medios}])
            self._auditar_cobro(
                TipoEvento.COBRO_REGISTRADO,
                self.repo.obtener_pago(pago["id_pago"]),
                usuario_id,
                pago_datos["observacion"],
                pago_datos["clave_idempotencia"],
            )
        if dto.condicion_pago == "credito":
            plan = dto.plan_pago
            self.crear_plan_pago(CrearPlanPagoDTO(
                venta_id=venta["id_venta"], frecuencia=plan.frecuencia,
                numero_cuotas=plan.numero_cuotas, fecha_primera_cuota=plan.fecha_primera_cuota,
                tasa_interes_mensual=plan.tasa_interes_mensual,
            ), usuario_id)
        resultado = self.repo.obtener_venta(venta["id_venta"])
        self._auditar_venta(resultado, usuario_id, dto.clave_idempotencia)
        return resultado

    def _auditar_venta(self, venta, usuario_id, correlacion):
        if not self.auditoria:
            return
        self.auditoria.registrar(RegistrarEventoDTO(
            tipo_evento=TipoEvento.VENTA_CONFIRMADA,
            severidad=SeveridadEvento.MEDIA,
            resultado=ResultadoEvento.EXITO,
            ip_origen="",
            id_usuario=usuario_id,
            detalle=f"Venta {venta['codigo']} confirmada.",
            modulo="VENTAS",
            tipo_objeto="VENTA",
            objeto_id=str(venta["id_venta"]),
            cambios={"despues": {
                "estado": venta.get("estado"),
                "cliente_id": venta.get("cliente_id"),
                "condicion_pago": venta.get("condicion_pago"),
                "total_neto": venta.get("total_neto"),
            }},
            contexto={
                "codigo": venta.get("codigo"),
                "pedido_id": venta.get("pedido_id"),
                "operacion_inventario_id": venta.get("operacion_inventario_id"),
            },
            id_correlacion=correlacion,
            exigir_persistencia=True,
        ))

    def _auditar_cobro(self, tipo, pago, usuario_id, motivo, correlacion, cambios=None):
        if not self.auditoria:
            return
        self.auditoria.registrar(RegistrarEventoDTO(
            tipo_evento=tipo,
            severidad=SeveridadEvento.ALTA if tipo == TipoEvento.COBRO_ANULADO else SeveridadEvento.MEDIA,
            resultado=ResultadoEvento.EXITO,
            ip_origen="",
            id_usuario=usuario_id,
            detalle=f"Cobro {pago['codigo']} {'anulado' if tipo == TipoEvento.COBRO_ANULADO else 'registrado'}.",
            modulo="COBROS",
            tipo_objeto="PAGO",
            objeto_id=str(pago["id_pago"]),
            motivo=(motivo or "").strip() or None,
            cambios=cambios or {"despues": {
                "estado": pago.get("estado"),
                "cliente_id": pago.get("cliente_id"),
                "monto_total_aplicado": pago.get("monto_total_aplicado"),
            }},
            contexto={"codigo": pago.get("codigo")},
            id_correlacion=correlacion,
            exigir_persistencia=True,
        ))

    def _validar_cliente_venta(self, dto):
        cliente = self._cliente(dto.cliente_id, bloquear=dto.condicion_pago == "credito")
        if not dto.identidad_verificada:
            raise ReglaVenta("Confirme que verificó físicamente el documento del cliente.")
        if dto.condicion_pago not in {"contado", "credito"}:
            raise ReglaVenta("La condición de pago no es válida.")
        return cliente

    def _cliente(self, cliente_id, bloquear=False):
        cliente = self.repo.cliente(cliente_id, bloquear=bloquear)
        if not cliente or not cliente["activo"]:
            raise ReglaVenta("Seleccione un cliente activo.")
        return cliente

    def _validar_limites_credito(self, cliente, nueva_deuda):
        exposicion = self.repo.exposicion_crediticia(cliente["id_cliente"])
        activos = exposicion["creditos_activos"]
        limite_activos = cliente["limite_creditos_activos"]
        if activos >= limite_activos:
            raise ReglaVenta(
                f"El cliente ya alcanzo su limite de {limite_activos} creditos activos. "
                "Debe cancelar uno antes de obtener otro."
            )
        deuda_actual = _dinero(exposicion["deuda_total"])
        limite_monto = _dinero(cliente["limite_credito_bs"])
        deuda_proyectada = deuda_actual + _dinero(nueva_deuda)
        if deuda_proyectada > limite_monto:
            disponible = max(Decimal("0.00"), limite_monto - deuda_actual)
            raise ReglaVenta(
                f"La nueva deuda supera el limite de credito de Bs {limite_monto:.2f}. "
                f"Cupo disponible: Bs {disponible:.2f}."
            )

    @staticmethod
    def _obligacion_nuevo_credito(capital, plan):
        capital = _dinero(capital)
        if not plan or plan.frecuencia not in {"semanal", "quincenal", "mensual"}:
            return capital
        if isinstance(plan.numero_cuotas, bool) or plan.numero_cuotas < 1:
            return capital
        tasa = _dinero(plan.tasa_interes_mensual)
        if tasa < 0 or tasa > 100:
            return capital
        meses = {
            "semanal": Decimal(plan.numero_cuotas * 7) / Decimal("30"),
            "quincenal": Decimal(plan.numero_cuotas) / Decimal("2"),
            "mensual": Decimal(plan.numero_cuotas),
        }[plan.frecuencia]
        return capital + _dinero(capital * tasa / Decimal("100") * meses)

    def _lineas_rapidas(self, entradas, descuento):
        consolidadas = {}
        for entrada in entradas:
            clave = (entrada.producto_id, entrada.presentacion_id)
            if isinstance(entrada.cantidad, bool) or entrada.cantidad <= 0:
                raise ReglaVenta("Las cantidades deben ser enteros positivos.")
            consolidadas[clave] = consolidadas.get(clave, 0) + int(entrada.cantidad)
        datos = []
        for (producto_id, presentacion_id), cantidad in consolidadas.items():
            p = self.integraciones.presentacion(producto_id, presentacion_id)
            if not p or not p["producto_activo"] or not p["presentacion_activa"] or p["precio_base"] is None:
                raise ReglaVenta("El producto, presentación o precio seleccionado ya no está disponible.")
            datos.append({
                "producto_id": producto_id, "presentacion_id": presentacion_id,
                "codigo_snapshot": p["codigo"], "descripcion_snapshot": p["producto_nombre"],
                "presentacion_snapshot": p["presentacion_nombre"], "factor_snapshot": p["factor"],
                "precio_base_snapshot": _dinero(p["precio_base"]), "cantidad_presentacion": cantidad,
                "cantidad_base": cantidad * p["factor"], "precio_base": _dinero(p["precio_base"]),
            })
        return self._calcular_lineas(datos, descuento)

    def _calcular_lineas(self, lineas, descuento):
        porcentaje = _dinero(descuento)
        salida = []
        for linea in lineas:
            precio_base = _dinero(linea.get("precio_base_snapshot", linea.get("precio_base")))
            factor = int(linea.get("factor_snapshot", linea.get("factor_base")))
            cantidad = int(linea.get("cantidad_presentacion", linea.get("cantidad_vigente")))
            bruto = _dinero(precio_base * factor * cantidad)
            monto_descuento = _dinero(bruto * porcentaje / Decimal("100"))
            salida.append({
                "producto_id": linea["producto_id"], "presentacion_id": linea["presentacion_id"],
                "codigo_snapshot": linea.get("codigo_snapshot", linea.get("codigo", "")),
                "descripcion_snapshot": linea.get("descripcion_snapshot", linea.get("producto_nombre", "")),
                "presentacion_snapshot": linea.get("presentacion_snapshot", linea.get("presentacion_nombre", "")),
                "factor_snapshot": factor, "precio_base_snapshot": precio_base,
                "cantidad_presentacion": cantidad, "cantidad_base": factor * cantidad,
                "precio_presentacion": _dinero(precio_base * factor), "subtotal_bruto": bruto,
                "monto_descuento": monto_descuento, "subtotal_neto": bruto - monto_descuento,
            })
        return salida

    def _validar_medios(self, entradas, permitir_vacio=False):
        if not entradas and permitir_vacio:
            return Decimal("0.00"), []
        if not entradas:
            raise ReglaVenta("Registre al menos un medio de pago.")
        if len(entradas) > 1:
            raise ReglaVenta("Seleccione un solo medio de pago.")
        salida, total = [], Decimal("0.00")
        for medio in entradas:
            aplicado, recibido = _dinero(medio.monto_aplicado), _dinero(medio.monto_recibido)
            if medio.medio not in {"efectivo", "transferencia", "qr", "otro"} or aplicado <= 0:
                raise ReglaVenta("El medio y monto del pago no son válidos.")
            if medio.medio == "efectivo":
                if recibido < aplicado:
                    raise ReglaVenta("El efectivo recibido no puede ser menor al monto aplicado.")
                cambio = recibido - aplicado
            else:
                if recibido != aplicado:
                    raise ReglaVenta("En pagos no efectivos, el monto recibido debe ser igual al aplicado.")
                cambio = Decimal("0.00")
            salida.append({"medio": medio.medio, "monto_aplicado": aplicado, "monto_recibido": recibido, "cambio": cambio, "referencia": (medio.referencia or "").strip()})
            total += aplicado
        return _dinero(total), salida

    def _aplicaciones(self, cliente_id, total, solicitadas):
        saldos = self.repo.saldos_cliente(cliente_id, bloquear=True)
        mapa = {v["id_venta"]: _dinero(v["saldo"]) for v in saldos}
        if solicitadas:
            aplicaciones = [{"venta_id": a.venta_id, "monto_aplicado": _dinero(a.monto_aplicado), "cuota_id": a.cuota_id} for a in solicitadas]
        else:
            pendiente, aplicaciones = total, []
            for venta in saldos:
                if pendiente <= 0:
                    break
                monto = min(pendiente, _dinero(venta["saldo"]))
                if monto > 0:
                    aplicaciones.append({"venta_id": venta["id_venta"], "monto_aplicado": monto})
                    pendiente -= monto
        if len({a["venta_id"] for a in aplicaciones}) != len(aplicaciones):
            raise ReglaVenta("No duplique una venta en la distribución del pago.")
        if any(a["venta_id"] not in mapa or a["monto_aplicado"] <= 0 or a["monto_aplicado"] > mapa.get(a["venta_id"], 0) for a in aplicaciones):
            raise ReglaVenta("La distribución contiene otra cuenta o excede el saldo de una venta.")
        ventas = {v["id_venta"]: v for v in saldos}
        for aplicacion in aplicaciones:
            if not aplicacion.get("cuota_id"):
                continue
            plan = ventas[aplicacion["venta_id"]].get("plan_pago")
            cuota = next((c for c in (plan or {}).get("cuotas", []) if c["id_cuota"] == aplicacion["cuota_id"]), None)
            if not cuota:
                raise ReglaVenta("La cuota seleccionada no pertenece al plan de la venta.")
            if aplicacion["monto_aplicado"] > _dinero(cuota["saldo"]):
                raise ReglaVenta("El monto a pagar no puede superar el saldo de la cuota seleccionada.")
        if sum((a["monto_aplicado"] for a in aplicaciones), Decimal("0.00")) != total:
            raise ReglaVenta("La suma de aplicaciones debe ser igual al monto del pago.")
        return aplicaciones

    @staticmethod
    def _datos_huella_venta(dto):
        return {
            "cliente_id": 0 if dto.pedido_id else dto.cliente_id, "pedido_id": dto.pedido_id, "condicion_pago": dto.condicion_pago,
            "numero_nota_fisica": dto.numero_nota_fisica,
            "lineas": [vars(l) for l in dto.lineas], "medios": [vars(m) for m in dto.medios],
            "plan_pago": vars(dto.plan_pago) if dto.plan_pago else None,
        }

    @staticmethod
    def _distribuir(total, partes):
        centavos = int((_dinero(total) * 100).to_integral_value())
        base, resto = divmod(centavos, partes)
        return [Decimal(base + (1 if indice < resto else 0)) / Decimal("100") for indice in range(partes)]

    @staticmethod
    def _fecha_cuota(inicial, frecuencia, indice):
        if frecuencia == "semanal":
            return inicial + timedelta(days=7 * indice)
        if frecuencia == "quincenal":
            return inicial + timedelta(days=15 * indice)
        total_meses = inicial.month - 1 + indice
        anio = inicial.year + total_meses // 12
        mes = total_meses % 12 + 1
        dia = min(inicial.day, calendar.monthrange(anio, mes)[1])
        return inicial.replace(year=anio, month=mes, day=dia)
