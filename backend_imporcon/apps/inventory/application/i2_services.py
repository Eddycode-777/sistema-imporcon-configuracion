import hashlib
import json
from contextlib import nullcontext

from apps.inventory.domain.exceptions import ConflictoInventario, ErrorInventario, NoEncontradoInventario
from apps.security.application.dtos.audit_dto import RegistrarEventoDTO
from apps.security.domain.constants import ResultadoEvento, SeveridadEvento, TipoEvento


class AjustesInventarioService:
    def __init__(self, repo, repo_catalogo, uow=None, auditoria=None):
        self.repo = repo
        self.catalogo = repo_catalogo
        self.uow = uow
        self.auditoria = auditoria

    def listar_casos(self, texto="", producto_id=None, motivo="", estado="", pagina=1, tamano=12, fecha_desde=None, fecha_hasta=None):
        if motivo not in ("", "faltante", "dano"):
            raise ErrorInventario("El motivo no es válido.")
        if estado not in ("", "pendiente", "confirmado", "cerrado_sin_perdida", "anulado"):
            raise ErrorInventario("El estado no es válido.")
        if fecha_desde and fecha_hasta and fecha_desde > fecha_hasta:
            raise ErrorInventario("La fecha inicial no puede ser posterior a la fecha final.")
        casos, total = self.repo.listar_casos_paginados(texto, producto_id, motivo, estado, fecha_desde, fecha_hasta, pagina, tamano)
        return {"resultados": casos, "total": total, "pagina": pagina, "tamano_pagina": tamano, "total_paginas": max(1, (total + tamano - 1) // tamano)}

    def listar_conciliaciones(self, estado=""):
        if estado not in ("", "pendiente", "conciliada"):
            raise ErrorInventario("El estado de conciliación no es válido.")
        return {"conciliaciones": self.repo.listar_conciliaciones(estado)}

    def detalle_conciliacion(self, ingreso_id):
        conciliacion = self.repo.obtener_conciliacion(ingreso_id)
        if not conciliacion:
            raise NoEncontradoInventario("Ingreso de Catálogo no encontrado.")
        return conciliacion

    def confirmar_conciliacion(self, ingreso_id, revision, explicacion, clave, usuario_id):
        self.detalle_conciliacion(ingreso_id)
        self._explicacion(explicacion)
        datos = {"tipo": "conciliacion_recepcion", "ingreso": ingreso_id, "revision": revision, "explicacion": explicacion.strip()}
        clave = self._clave(clave)
        with self._atomic():
            resultado = self.repo.confirmar_conciliacion(ingreso_id, revision, explicacion.strip(), clave, self._huella(datos), usuario_id)
            self._auditar(TipoEvento.INVENTARIO_CORRECCION, resultado, usuario_id, explicacion, clave)
            return resultado

    def detalle_caso(self, caso_id):
        caso = self.repo.obtener_caso(caso_id)
        if not caso:
            raise NoEncontradoInventario("Caso de inventario no encontrado.")
        return caso

    def crear_caso(self, dto):
        self._explicacion(dto.explicacion)
        if dto.motivo not in ("faltante", "dano"):
            raise ErrorInventario("Seleccione faltante o daño. Los errores de registro usan Correcciones.")
        if not self.catalogo.obtener_producto(dto.producto_id):
            raise NoEncontradoInventario("Producto no encontrado.")
        if (dto.presentacion_id is None) != (dto.cantidad is None):
            raise ErrorInventario("Presentación y cantidad deben completarse juntas o dejarse pendientes.")
        if dto.presentacion_id is not None:
            self._normalizar(dto.producto_id, dto.presentacion_id, dto.cantidad, exigir_activa=True)
        datos = {
            "tipo": "reporte_inventario", "producto": dto.producto_id,
            "motivo": dto.motivo, "presentacion": dto.presentacion_id,
            "cantidad": dto.cantidad, "explicacion": dto.explicacion.strip(),
            "fotografia": self._huella_archivo(dto.fotografia),
        }
        return self.repo.crear_caso(
            dto.producto_id, dto.motivo, dto.presentacion_id, dto.cantidad,
            dto.explicacion.strip(), dto.fotografia, self._clave(dto.clave_idempotencia),
            self._huella(datos), dto.usuario_id,
        )

    def actualizar_caso(self, caso_id, presentacion_id, cantidad, explicacion, fotografia, usuario_id):
        caso = self.detalle_caso(caso_id)
        if caso["estado"] != "pendiente":
            raise ConflictoInventario("Los datos originales de un caso confirmado no se sobrescriben.")
        self._explicacion(explicacion)
        if (presentacion_id is None) != (cantidad is None):
            raise ErrorInventario("Presentación y cantidad deben completarse juntas o dejarse pendientes.")
        if presentacion_id is not None:
            self._normalizar(caso["producto_id"], presentacion_id, cantidad, exigir_activa=True)
        return self.repo.actualizar_caso(caso_id, presentacion_id, cantidad, explicacion.strip(), fotografia, usuario_id)

    def confirmar_perdida(self, dto):
        caso = self.detalle_caso(dto.caso_id)
        self._explicacion(dto.explicacion)
        fila = self._normalizar(caso["producto_id"], dto.presentacion_id, dto.cantidad, exigir_activa=True)
        datos = {"tipo": "perdida", "caso": dto.caso_id, "fila": fila, "explicacion": dto.explicacion.strip()}
        clave = self._clave(dto.clave_idempotencia)
        with self._atomic():
            resultado = self.repo.confirmar_perdida(dto.caso_id, fila, dto.explicacion.strip(), dto.fotografia, clave, self._huella(datos), dto.usuario_id)
            self._auditar(TipoEvento.INVENTARIO_PERDIDA, resultado, dto.usuario_id, dto.explicacion, clave)
            return resultado

    def cerrar_sin_perdida(self, caso_id, explicacion, usuario_id):
        caso = self.detalle_caso(caso_id)
        self._explicacion(explicacion)
        if caso["estado"] != "pendiente":
            raise ConflictoInventario("Solo una observación pendiente puede cerrarse sin pérdida.")
        return self.repo.cambiar_estado(caso_id, "cerrado_sin_perdida", "cierre_sin_perdida", explicacion.strip(), usuario_id)

    def reabrir(self, caso_id, explicacion, usuario_id):
        caso = self.detalle_caso(caso_id)
        self._explicacion(explicacion)
        if caso["estado"] != "cerrado_sin_perdida":
            raise ConflictoInventario("Solo un caso cerrado sin pérdida puede reabrirse.")
        return self.repo.cambiar_estado(caso_id, "pendiente", "reapertura", explicacion.strip(), usuario_id)

    def recuperar(self, dto):
        caso = self.detalle_caso(dto.caso_id)
        self._explicacion(dto.explicacion)
        fila = self._normalizar(caso["producto_id"], dto.presentacion_id, dto.cantidad, exigir_activa=False)
        datos = {"tipo": "recuperacion", "caso": dto.caso_id, "fila": fila, "explicacion": dto.explicacion.strip()}
        clave = self._clave(dto.clave_idempotencia)
        with self._atomic():
            resultado = self.repo.registrar_accion_caso(dto.caso_id, "recuperacion", fila, "entrada", dto.explicacion.strip(), dto.fotografia, clave, self._huella(datos), dto.usuario_id)
            self._auditar(TipoEvento.INVENTARIO_RECUPERACION, resultado, dto.usuario_id, dto.explicacion, clave)
            return resultado

    def corregir_caso(self, dto):
        caso = self.detalle_caso(dto.caso_id)
        self._explicacion(dto.explicacion)
        if dto.direccion not in ("entrada", "salida"):
            raise ErrorInventario("Seleccione aumentar o disminuir.")
        if not dto.accion_corregida_id:
            raise ErrorInventario("Seleccione la acción que se está corrigiendo.")
        fila = self._normalizar(caso["producto_id"], dto.presentacion_id, dto.cantidad, exigir_activa=False)
        datos = {"tipo": "correccion_caso", "caso": dto.caso_id, "fila": fila, "direccion": dto.direccion, "accion": dto.accion_corregida_id, "explicacion": dto.explicacion.strip()}
        clave = self._clave(dto.clave_idempotencia)
        with self._atomic():
            resultado = self.repo.registrar_accion_caso(dto.caso_id, "correccion", fila, dto.direccion, dto.explicacion.strip(), dto.fotografia, clave, self._huella(datos), dto.usuario_id, dto.accion_corregida_id)
            self._auditar(TipoEvento.INVENTARIO_CORRECCION, resultado, dto.usuario_id, dto.explicacion, clave)
            return resultado

    def anular(self, caso_id, explicacion, clave, usuario_id):
        self.detalle_caso(caso_id)
        self._explicacion(explicacion)
        datos = {"tipo": "anulacion", "caso": caso_id, "explicacion": explicacion.strip()}
        return self.repo.anular_caso(caso_id, explicacion.strip(), self._clave(clave), self._huella(datos), usuario_id)

    def corregir_registro(self, dto):
        self._explicacion(dto.explicacion)
        origen = self.repo.obtener_operacion(dto.operacion_origen_id)
        if not origen:
            raise NoEncontradoInventario("Operación de origen no encontrada.")
        tipos_corregibles = {"apertura", "ingreso_recepcion", "salida_venta", "conciliacion_recepcion"}
        if origen["tipo"] not in tipos_corregibles:
            raise ConflictoInventario(
                "Este movimiento se corrige desde su proceso de origen. "
                "Las pérdidas, recuperaciones y correcciones conservan su propio historial."
            )
        if not dto.filas:
            raise ErrorInventario("Agregue al menos una diferencia.")
        filas = []
        for item in dto.filas:
            if item.direccion not in ("entrada", "salida"):
                raise ErrorInventario("La dirección debe ser aumentar o disminuir.")
            fila = self._normalizar(item.producto_id, item.presentacion_id, item.cantidad, exigir_activa=False)
            fila.update({"producto_id": item.producto_id, "direccion": item.direccion})
            filas.append(fila)
        productos_origen = set(origen.get("producto_ids", []))
        productos_correccion = {f["producto_id"] for f in filas}
        if productos_origen and not productos_correccion.issubset(productos_origen):
            raise ConflictoInventario("Cada producto corregido debe pertenecer a la operación original.")
        datos = {"tipo": "correccion", "origen": dto.operacion_origen_id, "filas": filas, "explicacion": dto.explicacion.strip()}
        clave = self._clave(dto.clave_idempotencia)
        with self._atomic():
            resultado = self.repo.registrar_correccion(dto.operacion_origen_id, filas, dto.explicacion.strip(), dto.fotografia, clave, self._huella(datos), dto.usuario_id)
            self._auditar(TipoEvento.INVENTARIO_CORRECCION, resultado, dto.usuario_id, dto.explicacion, clave)
            return resultado

    def registrar_aumento(self, dto):
        self._explicacion(dto.explicacion)
        if not self.catalogo.obtener_producto(dto.producto_id):
            raise NoEncontradoInventario("Producto no encontrado.")
        fila = self._normalizar(
            dto.producto_id, dto.presentacion_id, dto.cantidad, exigir_activa=True
        )
        datos = {
            "tipo": "ajuste_entrada",
            "producto": dto.producto_id,
            "fila": fila,
            "explicacion": dto.explicacion.strip(),
        }
        clave = self._clave(dto.clave_idempotencia)
        with self._atomic():
            resultado = self.repo.registrar_aumento(
                dto.producto_id, fila, dto.explicacion.strip(), clave,
                self._huella(datos), dto.usuario_id,
            )
            self._auditar(TipoEvento.INVENTARIO_AJUSTADO, resultado, dto.usuario_id, dto.explicacion, clave)
            return resultado

    def _atomic(self):
        return self.uow.atomic() if self.uow else nullcontext()

    def _auditar(self, tipo, accion, usuario_id, motivo, correlacion):
        if not self.auditoria:
            return
        self.auditoria.registrar(RegistrarEventoDTO(
            tipo_evento=tipo,
            severidad=SeveridadEvento.ALTA if tipo in {
                TipoEvento.INVENTARIO_PERDIDA, TipoEvento.INVENTARIO_CORRECCION,
            } else SeveridadEvento.MEDIA,
            resultado=ResultadoEvento.EXITO,
            ip_origen="",
            id_usuario=usuario_id,
            detalle=f"{tipo.value.replace('_', ' ').capitalize()} registrada.",
            modulo="INVENTARIO",
            tipo_objeto="ACCION_INVENTARIO",
            objeto_id=str(accion["id_accion"]),
            motivo=(motivo or "").strip() or None,
            contexto={
                "caso_id": accion.get("caso_id"),
                "operacion_inventario_id": accion.get("operacion_inventario_id"),
                "operacion_origen_id": accion.get("operacion_origen_id"),
            },
            id_correlacion=correlacion,
            exigir_persistencia=True,
        ))

    def _normalizar(self, producto_id, presentacion_id, cantidad, exigir_activa):
        if isinstance(cantidad, bool) or cantidad is None or cantidad <= 0 or int(cantidad) != cantidad:
            raise ErrorInventario("La cantidad debe ser un entero positivo.")
        presentaciones = self.catalogo.listar_presentaciones(producto_id)
        mapa = {p.id_presentacion: p for p in presentaciones}
        presentacion = mapa.get(presentacion_id)
        if not presentacion:
            raise ErrorInventario("La presentación no pertenece al producto.")
        if exigir_activa and not presentacion.activa:
            raise ErrorInventario("Seleccione una presentación activa.")
        factor = self._factor(presentacion, mapa)
        return {"presentacion_id": presentacion_id, "cantidad": int(cantidad), "factor": factor, "cantidad_base": int(cantidad) * factor}

    @staticmethod
    def _factor(presentacion, mapa):
        total, vistos = 1, set()
        while not presentacion.es_base:
            if presentacion.id_presentacion in vistos:
                raise ErrorInventario("La cadena de presentaciones no es válida.")
            vistos.add(presentacion.id_presentacion)
            total *= presentacion.cantidad_contenida
            presentacion = mapa.get(presentacion.presentacion_contenida_id)
            if not presentacion:
                raise ErrorInventario("La presentación no llega a la unidad base.")
        return total

    @staticmethod
    def _explicacion(valor):
        if not (valor or "").strip():
            raise ErrorInventario("La explicación es obligatoria.")

    @staticmethod
    def _clave(valor):
        if not (valor or "").strip():
            raise ErrorInventario("La clave de idempotencia es obligatoria.")
        return valor.strip()

    @staticmethod
    def _huella(datos):
        return hashlib.sha256(json.dumps(datos, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

    @staticmethod
    def _huella_archivo(archivo):
        if archivo is None:
            return ""
        digest = hashlib.sha256()
        for bloque in archivo.chunks():
            digest.update(bloque)
        archivo.seek(0)
        return digest.hexdigest()
