from dataclasses import asdict

from apps.clients.domain.constants import CREDITOS_ACTIVOS_ESTANDAR, LIMITE_CREDITO_ESTANDAR_BS, LIMITE_CREDITO_MAXIMO_BS, ClasificacionCliente, EstadoCredito
from apps.clients.domain.entities import ClienteEntidad
from apps.clients.domain.exceptions import ClienteNoEncontrado, ConflictoClientes, ReglaClientes
from apps.clients.domain.validators import normalizar_ci, validar_descuento, validar_referencia


class ClientesService:
    def __init__(self, repo, uow, auditoria):
        self.repo = repo
        self.uow = uow
        self.auditoria = auditoria

    def listar(self, filtros):
        clientes, total = self.repo.listar(filtros)
        return {
            "resultados": [self._cliente(c) for c in clientes],
            "total": total,
            "pagina": filtros.pagina,
            "tamano_pagina": filtros.tamano,
            "total_paginas": max(1, (total + filtros.tamano - 1) // filtros.tamano),
            "metricas": self.repo.metricas(),
        }

    def detalle(self, cliente_id):
        cliente = self._obtener(cliente_id)
        resultado = self._cliente(cliente)
        resultado["integraciones"] = {
            "compras": {"estado": "no_disponible", "mensaje": "Información no disponible"},
            "creditos_y_abonos": {"estado": "no_disponible", "mensaje": "Información no disponible"},
            "saldo": {"estado": "no_disponible", "mensaje": "Información no disponible"},
        }
        return resultado

    def crear(self, dto, usuario_id, ip_origen=""):
        nombre = dto.nombre_completo.strip()
        if not nombre:
            raise ReglaClientes("El nombre completo es obligatorio.")
        validar_referencia(dto.referencia_nombre, dto.referencia_telefono)
        ci_normalizada = normalizar_ci(dto.ci)
        if ci_normalizada and self.repo.existe_ci(ci_normalizada):
            raise ConflictoClientes("Ya existe un cliente con la misma cédula completa.")
        entidad = ClienteEntidad(
            id_cliente=None,
            nombre_completo=nombre,
            nombre_negocio=dto.nombre_negocio.strip(),
            ci=dto.ci.strip(),
            ci_normalizada=ci_normalizada,
            telefono=dto.telefono.strip(),
            correo=dto.correo.strip().lower(),
            referencia_nombre=dto.referencia_nombre.strip(),
            referencia_telefono=dto.referencia_telefono.strip(),
            referencia_relacion=dto.referencia_relacion.strip(),
            clasificacion=dto.clasificacion,
            estado_credito=EstadoCredito.SUSPENDIDO.value,
            limite_creditos_activos=CREDITOS_ACTIVOS_ESTANDAR,
            limite_credito_bs=LIMITE_CREDITO_ESTANDAR_BS,
            observaciones=dto.observaciones.strip(),
            creado_por_id=usuario_id,
            actualizado_por_id=usuario_id,
        )
        with self.uow.atomic():
            creado = self.repo.crear(entidad)
            self.auditoria.registrar(
                "CREACION_CLIENTE", usuario_id, ip_origen,
                f"Cliente #{creado.id_cliente} creado; clasificación={creado.clasificacion}; crédito={creado.estado_credito}.",
            )
        return self._cliente(creado)

    def actualizar(self, cliente_id, dto, usuario_id, ip_origen=""):
        actual = self._obtener(cliente_id)
        solicitados = {k: v for k, v in asdict(dto).items() if v is not None}
        if "nombre_completo" in solicitados:
            solicitados["nombre_completo"] = solicitados["nombre_completo"].strip()
            if not solicitados["nombre_completo"]:
                raise ReglaClientes("El nombre completo es obligatorio.")
        nombre_ref = solicitados.get("referencia_nombre", actual.referencia_nombre)
        telefono_ref = solicitados.get("referencia_telefono", actual.referencia_telefono)
        validar_referencia(nombre_ref, telefono_ref)
        if "ci" in solicitados:
            solicitados["ci"] = solicitados["ci"].strip()
            solicitados["ci_normalizada"] = normalizar_ci(solicitados["ci"])
            if solicitados["ci_normalizada"] and self.repo.existe_ci(solicitados["ci_normalizada"], cliente_id):
                raise ConflictoClientes("Ya existe otro cliente con la misma cédula completa.")
        for campo in ("nombre_negocio", "telefono", "correo", "referencia_nombre", "referencia_telefono", "referencia_relacion", "observaciones"):
            if campo in solicitados:
                solicitados[campo] = solicitados[campo].strip()
        if "correo" in solicitados:
            solicitados["correo"] = solicitados["correo"].lower()
        cambiados = [k for k, v in solicitados.items() if getattr(actual, k) != v]
        if not cambiados:
            return self._cliente(actual)
        detalle_cambios = self._detalle_cambios(actual, solicitados, cambiados)
        with self.uow.atomic():
            actualizado = self.repo.actualizar(cliente_id, solicitados, usuario_id)
            self.auditoria.registrar(
                "ACTUALIZACION_CLIENTE", usuario_id, ip_origen,
                f"Cliente #{cliente_id} actualizado; {detalle_cambios}.",
            )
        return self._cliente(actualizado)

    def actualizar_limites_credito(self, cliente_id, limite_activos, limite_monto, motivo, usuario_id, ip_origen=""):
        actual = self._obtener(cliente_id)
        if isinstance(limite_activos, bool) or limite_activos < 1 or limite_activos > 100:
            raise ReglaClientes("El máximo de créditos activos debe estar entre 1 y 100.")
        if limite_monto <= 0 or limite_monto > LIMITE_CREDITO_MAXIMO_BS:
            raise ReglaClientes("El límite total de deuda debe estar entre Bs 0,01 y Bs 10.000.")
        motivo = motivo.strip()
        if len(motivo) < 3:
            raise ReglaClientes("Explique el motivo de la modificación de límites.")
        if actual.limite_creditos_activos == limite_activos and actual.limite_credito_bs == limite_monto:
            return self._cliente(actual)
        anterior_activos = actual.limite_creditos_activos
        anterior_monto = actual.limite_credito_bs
        with self.uow.atomic():
            actualizado = self.repo.actualizar(cliente_id, {
                "limite_creditos_activos": limite_activos,
                "limite_credito_bs": limite_monto,
            }, usuario_id)
            self.auditoria.registrar(
                "CREDITO_CLIENTE", usuario_id, ip_origen,
                f"Cliente #{cliente_id}; límites {anterior_activos} créditos/Bs {anterior_monto} -> "
                f"{limite_activos} créditos/Bs {limite_monto}; motivo={motivo}.",
            )
        return self._cliente(actualizado)

    def cambiar_credito(self, cliente_id, estado, motivo, usuario_id, ip_origen=""):
        actual = self._obtener(cliente_id)
        if estado not in {e.value for e in EstadoCredito}:
            raise ReglaClientes("El estado de crédito no es válido.")
        if len(motivo.strip()) < 3:
            raise ReglaClientes("Explique el motivo del cambio de crédito.")
        if actual.estado_credito == estado:
            return self._cliente(actual)
        anterior = actual.estado_credito
        with self.uow.atomic():
            actualizado = self.repo.actualizar(cliente_id, {"estado_credito": estado}, usuario_id)
            self.auditoria.registrar(
                "CREDITO_CLIENTE", usuario_id, ip_origen,
                f"Cliente #{cliente_id}; crédito {anterior} -> {estado}; motivo={motivo.strip()}.",
            )
        return self._cliente(actualizado)

    def cambiar_estado(self, cliente_id, activo, motivo, usuario_id, ip_origen=""):
        actual = self._obtener(cliente_id)
        if len(motivo.strip()) < 3:
            raise ReglaClientes("Explique el motivo del cambio de estado.")
        if actual.activo == activo:
            return self._cliente(actual)
        with self.uow.atomic():
            actualizado = self.repo.actualizar(cliente_id, {"activo": activo}, usuario_id)
            self.auditoria.registrar(
                "ESTADO_CLIENTE", usuario_id, ip_origen,
                f"Cliente #{cliente_id}; activo {actual.activo} -> {activo}; motivo={motivo.strip()}.",
            )
        return self._cliente(actualizado)

    def coincidencias(self, texto):
        texto = texto.strip()
        if len(texto) < 2:
            return {"coincidencias": []}
        return {"coincidencias": [self._cliente(c) for c in self.repo.coincidencias(texto)]}

    def descuentos(self):
        items, version = self.repo.obtener_descuentos()
        return {
            "nuevo": str(items[ClasificacionCliente.NUEVO.value].porcentaje),
            "fijo": str(items[ClasificacionCliente.FIJO.value].porcentaje),
            "maximo": "50.00",
            "version": version,
        }

    def actualizar_descuentos(self, dto, usuario_id, ip_origen=""):
        validar_descuento(dto.nuevo)
        validar_descuento(dto.fijo)
        with self.uow.atomic():
            try:
                self.repo.actualizar_descuentos(dto.nuevo, dto.fijo, dto.version, usuario_id)
            except ValueError as exc:
                raise ConflictoClientes(str(exc)) from exc
            self.auditoria.registrar(
                "DESCUENTO_CLIENTE", usuario_id, ip_origen,
                f"Descuentos actualizados; nuevo={dto.nuevo}%; fijo={dto.fijo}%.",
            )
        return self.descuentos()

    def _obtener(self, cliente_id):
        cliente = self.repo.obtener(cliente_id)
        if not cliente:
            raise ClienteNoEncontrado()
        return cliente

    @staticmethod
    def _cliente(c):
        return {
            "id_cliente": c.id_cliente,
            "nombre_completo": c.nombre_completo,
            "nombre_negocio": c.nombre_negocio,
            "ci": c.ci,
            "telefono": c.telefono,
            "correo": c.correo,
            "referencia_nombre": c.referencia_nombre,
            "referencia_telefono": c.referencia_telefono,
            "referencia_relacion": c.referencia_relacion,
            "clasificacion": c.clasificacion,
            "estado_credito": c.estado_credito,
            "limite_creditos_activos": c.limite_creditos_activos,
            "limite_credito_bs": str(c.limite_credito_bs),
            "observaciones": c.observaciones,
            "activo": c.activo,
            "fecha_creacion": c.fecha_creacion,
            "fecha_actualizacion": c.fecha_actualizacion,
        }

    @staticmethod
    def _detalle_cambios(actual, solicitados, cambiados):
        """Registra el cambio sin copiar datos personales completos a la bitácora."""
        sensibles = {
            "nombre_completo", "nombre_negocio", "ci", "ci_normalizada", "telefono", "correo",
            "referencia_nombre", "referencia_telefono", "referencia_relacion",
            "observaciones",
        }
        partes = []
        for campo in sorted(cambiados):
            if campo in sensibles:
                partes.append(f"{campo}=modificado")
            else:
                partes.append(
                    f"{campo}={getattr(actual, campo)!r}->{solicitados[campo]!r}"
                )
        return "; ".join(partes)
