"""Casos de uso de identificación y etiquetado de presentaciones (P2)."""

from apps.catalog.domain.constants import (
    AccionEmision,
    EstadoCodigo,
    EstadoGtin,
    FormatoEmision,
    SimbologiaCodigo,
)
from apps.catalog.domain.exceptions import (
    ConflictoCatalogoError,
    NoEncontradoError,
    ReglaCatalogoError,
)
from apps.catalog.domain.validators import validar_copias, validar_ean13


class CodigoEtiquetaService:
    def __init__(self, repo_catalogo, repo_codigos, generador, uow):
        self.repo_catalogo = repo_catalogo
        self.repo_codigos = repo_codigos
        self.generador = generador
        self.uow = uow

    def asignar_ean13(self, dto):
        presentacion = self._presentacion(dto.presentacion_id)
        existente = self.repo_codigos.obtener_vigente_por_presentacion(
            presentacion.id_presentacion
        )
        gtin = self.repo_codigos.obtener_gtin(dto.gtin_id)
        if not gtin:
            raise NoEncontradoError("GTIN autorizado no encontrado.")
        if existente:
            if existente.valor == gtin.valor:
                return self._codigo_json(existente)
            raise ConflictoCatalogoError(
                "La presentación ya tiene un código vigente. Use la corrección con motivo."
            )
        self._validar_presentacion_asignable(presentacion)
        if not presentacion.es_base:
            raise ReglaCatalogoError(
                "El EAN-13 de GS1 solo puede asignarse a la presentación base comercial."
            )
        if gtin.estado != EstadoGtin.DISPONIBLE.value:
            raise ConflictoCatalogoError("El GTIN seleccionado ya fue utilizado.")
        with self.uow.atomic():
            codigo = self.repo_codigos.asignar_gtin(
                gtin.id_gtin, presentacion.id_presentacion, dto.usuario_id
            )
        return self._codigo_json(codigo)

    def registrar_gtins(self, dto):
        referencia = (dto.referencia or "").strip()
        valores = []
        for valor in dto.valores:
            normalizado = validar_ean13(valor)
            if normalizado in valores:
                raise ReglaCatalogoError(
                    f"El GTIN {normalizado} está repetido en la carga."
                )
            valores.append(normalizado)
        with self.uow.atomic():
            registrados = [
                self.repo_codigos.registrar_gtin(valor, referencia, dto.usuario_id)
                for valor in valores
            ]
        return [self._gtin_json(item) for item in registrados]

    def listar_gtins(self, estado=None):
        if estado and estado not in {item.value for item in EstadoGtin}:
            raise ReglaCatalogoError("Estado de GTIN no válido.")
        return [self._gtin_json(item) for item in self.repo_codigos.listar_gtins(estado)]

    def generar_code128(self, presentacion_id, usuario_id):
        presentacion = self._presentacion(presentacion_id)
        existente = self.repo_codigos.obtener_vigente_por_presentacion(presentacion_id)
        if existente:
            return self._codigo_json(existente)
        self._validar_presentacion_asignable(presentacion)
        if presentacion.es_base:
            raise ReglaCatalogoError(
                "El Code 128 interno solo puede asignarse a una presentación no base de contenido fijo."
            )
        if not presentacion.activa:
            raise ReglaCatalogoError(
                "No se puede generar un código para una presentación desactivada."
            )
        with self.uow.atomic():
            codigo = self.repo_codigos.crear_code128(
                presentacion_id, usuario_id
            )
        return self._codigo_json(codigo)

    def corregir_codigo(self, dto):
        codigo = self._codigo(dto.codigo_id)
        if codigo.estado != EstadoCodigo.VIGENTE.value:
            raise ConflictoCatalogoError("El código ya fue retirado.")
        if codigo.emitido:
            raise ConflictoCatalogoError(
                "Un código con etiqueta emitida no puede sustituirse. Cree otra presentación."
            )
        motivo = (dto.motivo or "").strip()
        if not motivo:
            raise ReglaCatalogoError("El motivo de corrección es obligatorio.")
        presentacion = self._presentacion(codigo.presentacion_id)
        if codigo.simbologia == SimbologiaCodigo.EAN13.value:
            if not dto.gtin_id:
                raise ReglaCatalogoError("Seleccione un GTIN disponible para reemplazar el EAN-13.")
            gtin = self.repo_codigos.obtener_gtin(dto.gtin_id)
            if not gtin:
                raise NoEncontradoError("GTIN autorizado no encontrado.")
            if gtin.estado != EstadoGtin.DISPONIBLE.value:
                raise ConflictoCatalogoError("El GTIN seleccionado ya fue utilizado.")
        elif codigo.simbologia == SimbologiaCodigo.CODE128.value:
            if presentacion.es_base:
                raise ReglaCatalogoError(
                    "El Code 128 interno solo corresponde a una presentación no base."
                )
            gtin = None
        else:
            raise ReglaCatalogoError("Simbología actual no válida.")
        with self.uow.atomic():
            self.repo_codigos.retirar_codigo(
                codigo.id_codigo, motivo, dto.usuario_id
            )
            if gtin:
                nuevo = self.repo_codigos.asignar_gtin(
                    gtin.id_gtin, codigo.presentacion_id, dto.usuario_id
                )
            else:
                nuevo = self.repo_codigos.crear_code128(
                    codigo.presentacion_id, dto.usuario_id
                )
        return self._codigo_json(nuevo)

    def listar_identificaciones(self, texto=None, simbologia=None,
                                 solo_pendientes=False, incluir_inactivos=False):
        if simbologia and simbologia not in {item.value for item in SimbologiaCodigo}:
            raise ReglaCatalogoError("Filtro de simbología no válido.")
        equivalencias = {}
        resultado = []
        for item in self.repo_codigos.listar_identificaciones(
            texto, simbologia, solo_pendientes, incluir_inactivos
        ):
            presentacion = item.presentacion
            if item.producto_id not in equivalencias:
                lista = self.repo_catalogo.listar_presentaciones(item.producto_id)
                mapa = {p.id_presentacion: p for p in lista}
                equivalencias[item.producto_id] = {
                    p.id_presentacion: self._equivalencia(p, mapa) for p in lista
                }
            codigo = presentacion.codigo_vigente
            resultado.append({
                "producto_id": item.producto_id,
                "producto_codigo_interno": item.producto_codigo_interno,
                "producto_nombre": item.producto_nombre,
                "producto_activo": item.producto_activo,
                "categoria_nombre": item.categoria_nombre,
                "presentacion_id": presentacion.id_presentacion,
                "presentacion_nombre": presentacion.nombre,
                "presentacion_activa": presentacion.activa,
                "es_base": presentacion.es_base,
                "contenido": self._contenido(
                    presentacion,
                    equivalencias[item.producto_id][presentacion.id_presentacion],
                ),
                "codigo": self._codigo_json(codigo) if codigo else None,
                "codigo_estado": codigo.estado if codigo else "pendiente",
            })
        return resultado

    def escanear(self, valor):
        buscado = (valor or "").strip()
        codigo = self.repo_codigos.obtener_por_valor(buscado)
        if not codigo:
            producto = self.repo_catalogo.obtener_producto_por_codigo_interno(buscado)
            if producto:
                return self._codigo_producto_json(producto)
            raise NoEncontradoError("Código no registrado en el sistema.")
        data = self._codigo_json(codigo)
        data["tipo_identificacion"] = "codigo_presentacion"
        data["advertencia"] = self._advertencia(codigo)
        return data

    @staticmethod
    def _codigo_producto_json(producto):
        base = next((p for p in producto.presentaciones if p.es_base), None)
        if not base:
            raise NoEncontradoError("El producto no tiene una presentación base válida.")
        return {
            "id_codigo": None,
            "presentacion_id": base.id_presentacion,
            "producto_id": producto.id_producto,
            "producto_codigo_interno": producto.codigo_interno,
            "producto_nombre": producto.nombre,
            "producto_activo": producto.activo,
            "presentacion_nombre": base.nombre,
            "presentacion_activa": base.activa,
            "valor": producto.codigo_interno,
            "simbologia": "interno",
            "origen": "codigo_empresa",
            "estado": "vigente",
            "emitido": False,
            "tipo_identificacion": "codigo_producto",
            "advertencia": "" if producto.activo else "El producto está desactivado.",
        }

    def vista_previa_svg(self, codigo_id):
        return self.generador.generar_svg(self._codigo(codigo_id))

    def emitir(self, dto):
        if not dto.items:
            raise ReglaCatalogoError("Seleccione al menos una presentación.")
        if dto.accion not in {item.value for item in AccionEmision}:
            raise ReglaCatalogoError("Acción de emisión no válida.")
        if dto.formato not in {item.value for item in FormatoEmision}:
            raise ReglaCatalogoError("Formato de emisión no válido.")
        if dto.formato == FormatoEmision.SVG.value and len(dto.items) != 1:
            raise ReglaCatalogoError("El SVG se descarga de un código a la vez.")
        acumulados = {}
        for item in dto.items:
            validar_copias(item.copias)
            acumulados[item.codigo_id] = acumulados.get(item.codigo_id, 0) + item.copias
        etiquetas = []
        codigos = []
        for codigo_id, copias in acumulados.items():
            codigo = self._codigo(codigo_id)
            if codigo.estado != EstadoCodigo.VIGENTE.value:
                raise ConflictoCatalogoError(
                    "No se puede emitir una etiqueta para un código retirado."
                )
            if codigo.simbologia != SimbologiaCodigo.CODE128.value:
                raise ReglaCatalogoError(
                    "Solo los códigos internos Code 128 se imprimen como etiquetas de IMPORCON. El EAN-13 de la unidad base se consulta como referencia."
                )
            presentacion = self._presentacion(codigo.presentacion_id)
            lista = self.repo_catalogo.listar_presentaciones(presentacion.producto_id)
            mapa = {p.id_presentacion: p for p in lista}
            etiquetas.append({
                "codigo": codigo,
                "copias": 1 if dto.formato == FormatoEmision.SVG.value else copias,
                "producto": codigo.producto_nombre,
                "presentacion": codigo.presentacion_nombre,
                "contenido": self._contenido(
                    presentacion, self._equivalencia(presentacion, mapa)
                ),
            })
            codigos.append((codigo, copias))
        contenido = (
            self.generador.generar_svg(etiquetas[0]["codigo"])
            if dto.formato == FormatoEmision.SVG.value
            else self.generador.generar_pdf(etiquetas)
        )
        with self.uow.atomic():
            for codigo, copias in codigos:
                self.repo_codigos.registrar_emision(
                    codigo.id_codigo,
                    dto.accion,
                    dto.formato,
                    1 if dto.formato == FormatoEmision.SVG.value else copias,
                    dto.usuario_id,
                )
        return contenido

    def listar_emisiones(self, codigo_id):
        self._codigo(codigo_id)
        return [
            {
                "id_emision": item.id_emision,
                "accion": item.accion,
                "formato": item.formato,
                "copias": item.copias,
                "usuario_id": item.usuario_id,
                "fecha": item.fecha,
            }
            for item in self.repo_codigos.listar_emisiones(codigo_id)
        ]

    def _codigo(self, codigo_id):
        codigo = self.repo_codigos.obtener_codigo(codigo_id)
        if not codigo:
            raise NoEncontradoError("Código no encontrado.")
        return codigo

    def _presentacion(self, presentacion_id):
        presentacion = self.repo_catalogo.obtener_presentacion(presentacion_id)
        if not presentacion:
            raise NoEncontradoError("Presentación no encontrada.")
        return presentacion

    def _validar_valor_disponible(self, valor):
        if self.repo_codigos.obtener_por_valor(valor):
            raise ConflictoCatalogoError(
                "El código ya fue utilizado y no puede asignarse ni reutilizarse."
            )

    def _validar_presentacion_asignable(self, presentacion):
        producto = self.repo_catalogo.obtener_producto(presentacion.producto_id)
        if not presentacion.activa or not producto or not producto.activo:
            raise ReglaCatalogoError(
                "No se puede asignar un código a un producto o presentación desactivados."
            )

    @staticmethod
    def _equivalencia(presentacion, mapa):
        total = 1
        actual = presentacion
        visitadas = set()
        while not actual.es_base:
            if actual.id_presentacion in visitadas:
                return None
            visitadas.add(actual.id_presentacion)
            total *= actual.cantidad_contenida
            actual = mapa.get(actual.presentacion_contenida_id)
            if actual is None:
                return None
        return total

    @staticmethod
    def _contenido(presentacion, equivalencia):
        if presentacion.es_base:
            return "Unidad base"
        return (
            f"{presentacion.cantidad_contenida} × "
            f"{presentacion.presentacion_contenida_nombre}; "
            f"equivale a {equivalencia} unidad(es) base"
        )

    @staticmethod
    def _advertencia(codigo):
        mensajes = []
        if codigo.estado == EstadoCodigo.RETIRADO.value:
            mensajes.append("Código retirado; se conserva únicamente como referencia histórica.")
        if not codigo.producto_activo:
            mensajes.append("El producto está desactivado.")
        if not codigo.presentacion_activa:
            mensajes.append("La presentación está desactivada.")
        return " ".join(mensajes)

    @staticmethod
    def _codigo_json(codigo):
        if not codigo:
            return None
        return {
            "id_codigo": codigo.id_codigo,
            "presentacion_id": codigo.presentacion_id,
            "producto_id": codigo.producto_id,
            "producto_codigo_interno": codigo.producto_codigo_interno,
            "producto_nombre": codigo.producto_nombre,
            "producto_activo": codigo.producto_activo,
            "presentacion_nombre": codigo.presentacion_nombre,
            "presentacion_activa": codigo.presentacion_activa,
            "valor": codigo.valor,
            "simbologia": codigo.simbologia,
            "origen": codigo.origen,
            "estado": codigo.estado,
            "emitido": codigo.emitido,
            "fecha_creacion": codigo.fecha_creacion,
            "fecha_primera_emision": codigo.fecha_primera_emision,
            "fecha_retiro": codigo.fecha_retiro,
            "motivo_retiro": codigo.motivo_retiro,
        }

    @staticmethod
    def _gtin_json(gtin):
        return {
            "id_gtin": gtin.id_gtin,
            "valor": gtin.valor,
            "estado": gtin.estado,
            "procedencia": gtin.procedencia,
            "referencia": gtin.referencia,
            "codigo_asignado_id": gtin.codigo_asignado_id,
            "presentacion_id": gtin.presentacion_id,
            "producto_nombre": gtin.producto_nombre,
            "presentacion_nombre": gtin.presentacion_nombre,
            "fecha_registro": gtin.fecha_registro,
            "fecha_asignacion": gtin.fecha_asignacion,
        }
