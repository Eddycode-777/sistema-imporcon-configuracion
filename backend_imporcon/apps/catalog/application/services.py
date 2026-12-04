"""Casos de uso de P1. No depende de Django ni de modelos ORM."""

from dataclasses import replace
from decimal import Decimal

from apps.catalog.application.dtos import (
    ActualizarCategoriaDTO,
    ActualizarPresentacionDTO,
    ActualizarProductoDTO,
    CategoriaDTO,
    CrearFotoProductoDTO,
    PresentacionDTO,
    ProductoDTO,
)
from apps.catalog.domain.entities import CategoriaEntidad
from apps.catalog.domain.exceptions import (
    ConflictoCatalogoError,
    NoEncontradoError,
    ReglaCatalogoError,
)
from apps.catalog.domain.validators import (
    validar_categoria_padre,
    validar_factor_empaque,
    validar_foto,
    validar_jerarquia_empaque,
    validar_nombre,
    validar_precio,
    validar_tipo_empaque,
    validar_unidad_base,
)
from apps.security.application.dtos.audit_dto import RegistrarEventoDTO
from apps.security.domain.constants import ResultadoEvento, SeveridadEvento, TipoEvento


class CatalogoService:
    def __init__(self, repo, uow, almacen_fotos=None, inventario=None, familias_predictivas=None, auditoria=None):
        self.repo = repo
        self.uow = uow
        self.almacen_fotos = almacen_fotos
        self.inventario = inventario
        self.familias_predictivas = familias_predictivas
        self.auditoria = auditoria

    def listar_categorias(self, incluir_inactivas=False):
        categorias = self.repo.listar_categorias(
            activas=None if incluir_inactivas else True
        )
        return [self._categoria_json(c) for c in categorias]

    def crear_categoria(self, dto: CategoriaDTO):
        nombre = self._nombre(dto.nombre, "la categoría")
        padre = self._validar_padre_categoria(dto.categoria_padre_id)
        self._validar_nombre_categoria_unico(nombre, dto.categoria_padre_id)
        categoria = CategoriaEntidad(
            id_categoria=None,
            nombre=nombre,
            categoria_padre_id=padre.id_categoria if padre else None,
            activa=dto.activa,
        )
        return self._categoria_json(self.repo.guardar_categoria(categoria))

    def actualizar_categoria(self, categoria_id, dto: ActualizarCategoriaDTO):
        categoria = self._categoria(categoria_id)
        nombre = categoria.nombre if dto.nombre is None else self._nombre(
            dto.nombre, "la categoría"
        )
        padre_id = (
            dto.categoria_padre_id if dto.cambiar_padre
            else categoria.categoria_padre_id
        )
        validar_categoria_padre(categoria_id, padre_id)
        padre = self._validar_padre_categoria(padre_id)
        if padre and any(
            c.categoria_padre_id == categoria_id
            for c in self.repo.listar_categorias(activas=None)
        ):
            raise ReglaCatalogoError(
                "Una categoría con subcategorías no puede convertirse en subcategoría."
            )
        self._validar_nombre_categoria_unico(nombre, padre_id, categoria_id)
        actualizada = replace(
            categoria,
            nombre=nombre,
            categoria_padre_id=padre_id,
            activa=categoria.activa if dto.activa is None else dto.activa,
        )
        return self._categoria_json(self.repo.guardar_categoria(actualizada))

    def desactivar_categoria(self, categoria_id):
        categoria = self._categoria(categoria_id)
        if not categoria.activa:
            return self._categoria_json(categoria)
        activas_hijas = [
            c for c in self.repo.listar_categorias(activas=True)
            if c.categoria_padre_id == categoria_id
        ]
        if activas_hijas:
            raise ConflictoCatalogoError(
                "Desactive primero las subcategorías activas."
            )
        return self._categoria_json(self.repo.desactivar_categoria(categoria_id))

    def listar_productos(self, texto=None, categoria_id=None, activos=True):
        return [
            self._producto_json(p, resumen=True)
            for p in self.repo.listar_productos(texto, categoria_id, activos)
        ]

    def detalle_producto(self, producto_id):
        return self._producto_json(self._producto(producto_id), resumen=False)

    def crear_producto(self, dto: ProductoDTO):
        nombre = self._nombre(dto.nombre, "el producto")
        base = validar_unidad_base(dto.presentacion_base)
        validar_precio(dto.precio_base_bs)
        categoria = self._categoria_activa(dto.categoria_id)
        familia_id = self._validar_familia_predictiva(dto.familia_predictiva_id)
        self._validar_nombre_producto_unico(nombre, categoria.id_categoria)
        etiquetas = self._limpiar_etiquetas(dto.etiquetas or [])
        if dto.cantidad_actual is not None:
            if (
                isinstance(dto.cantidad_actual, bool)
                or dto.cantidad_actual < 0
                or int(dto.cantidad_actual) != dto.cantidad_actual
            ):
                raise ReglaCatalogoError("La cantidad actual debe ser un entero mayor o igual a cero.")
            if not self.inventario or not dto.usuario_id:
                raise ReglaCatalogoError("No fue posible iniciar el inventario del producto.")
        if (dto.foto_principal_archivo or dto.fotos_galeria_archivos) and not self.almacen_fotos:
            raise ReglaCatalogoError("El almacenamiento de fotografías no está disponible.")
        referencias_guardadas = []
        try:
            with self.uow.atomic():
                producto = self.repo.crear_producto(
                    nombre,
                    categoria.id_categoria,
                    (dto.descripcion or "").strip(),
                    dto.activo,
                    familia_id,
                )
                presentacion_base = self.repo.crear_presentacion(
                    producto.id_producto,
                    base,
                    None,
                    1,
                    dto.precio_base_bs,
                    True,
                )
                self.repo.reemplazar_etiquetas_producto(
                    producto.id_producto, etiquetas
                )
                principal = (dto.foto_principal_url or "").strip()
                if dto.foto_principal_archivo:
                    principal = self.almacen_fotos.guardar(dto.foto_principal_archivo)
                    referencias_guardadas.append(principal)
                if principal:
                    validar_foto(principal)
                    self.repo.crear_foto(producto.id_producto, principal, True, 0)
                galeria = list(dto.fotos_galeria or [])
                for archivo in dto.fotos_galeria_archivos or []:
                    referencia = self.almacen_fotos.guardar(archivo)
                    referencias_guardadas.append(referencia)
                    galeria.append(referencia)
                for orden, foto in enumerate(galeria, start=1):
                    validar_foto(foto)
                    if foto.strip() != principal:
                        self.repo.crear_foto(producto.id_producto, foto.strip(), False, orden)
                if dto.cantidad_actual is not None:
                    cantidad = int(dto.cantidad_actual)
                    filas = ([{
                        "presentacion_id": presentacion_base.id_presentacion,
                        "cantidad": cantidad,
                    }] if cantidad > 0 else [])
                    self.inventario.confirmar_apertura(
                        producto.id_producto,
                        filas,
                        cantidad == 0,
                        f"producto-nuevo:{producto.id_producto}",
                        dto.usuario_id,
                    )
                self._auditar_producto(
                    TipoEvento.PRODUCTO_CREADO,
                    dto.usuario_id,
                    producto.id_producto,
                    "Producto creado en el catálogo.",
                    cambios={
                        "despues": {
                            "nombre": nombre,
                            "categoria_id": categoria.id_categoria,
                            "descripcion": (dto.descripcion or "").strip(),
                            "activo": dto.activo,
                            "familia_predictiva_id": familia_id,
                        }
                    },
                )
        except Exception:
            if self.almacen_fotos:
                for referencia in referencias_guardadas:
                    self.almacen_fotos.eliminar(referencia)
            raise
        return self.detalle_producto(producto.id_producto)

    def actualizar_producto(self, producto_id, dto: ActualizarProductoDTO):
        producto = self._producto(producto_id)
        if dto.foto_principal_archivo and not self.almacen_fotos:
            raise ReglaCatalogoError("El almacenamiento de fotografías no está disponible.")
        campos = {}
        if dto.nombre is not None:
            campos["nombre"] = self._nombre(dto.nombre, "el producto")
        if dto.categoria_id is not None:
            campos["categoria_id"] = self._categoria_activa(
                dto.categoria_id
            ).id_categoria
        if dto.descripcion is not None:
            campos["descripcion"] = dto.descripcion.strip()
        if dto.activo is not None:
            campos["activo"] = dto.activo
        if dto.cambiar_familia_predictiva:
            campos["familia_predictiva_id"] = self._validar_familia_predictiva(
                dto.familia_predictiva_id
            )
        nombre_resultante = campos.get("nombre", producto.nombre)
        categoria_resultante = campos.get("categoria_id", producto.categoria_id)
        self._validar_nombre_producto_unico(
            nombre_resultante,
            categoria_resultante,
            producto_id,
        )
        nueva_foto = None
        try:
            if dto.foto_principal_archivo:
                nueva_foto = self.almacen_fotos.guardar(dto.foto_principal_archivo)
            with self.uow.atomic():
                if campos:
                    self.repo.actualizar_producto(producto_id, **campos)
                if dto.etiquetas is not None:
                    self.repo.reemplazar_etiquetas_producto(
                        producto_id, self._limpiar_etiquetas(dto.etiquetas)
                    )
                if nueva_foto:
                    self.repo.crear_foto(producto_id, nueva_foto, True, 0)
                actualizado = self.repo.obtener_producto(producto_id)
                self._auditar_producto(
                    TipoEvento.PRODUCTO_MODIFICADO,
                    dto.usuario_id,
                    producto_id,
                    "Producto modificado en el catálogo.",
                    cambios={
                        "antes": self._campos_auditables_producto(producto),
                        "despues": self._campos_auditables_producto(actualizado),
                    },
                )
        except Exception:
            if nueva_foto:
                self.almacen_fotos.eliminar(nueva_foto)
            raise
        return self.detalle_producto(producto_id)

    def desactivar_producto(self, producto_id, usuario_id=None):
        producto = self._producto(producto_id)
        if not producto.activo:
            return self._producto_json(producto, resumen=False)
        with self.uow.atomic():
            desactivado = self.repo.desactivar_producto(producto_id)
            self._auditar_producto(
                TipoEvento.PRODUCTO_DESACTIVADO,
                usuario_id,
                producto_id,
                "Producto desactivado en el catálogo.",
                cambios={"antes": {"activo": True}, "despues": {"activo": False}},
            )
        return self._producto_json(desactivado, resumen=False)

    def crear_presentacion(self, producto_id, dto: PresentacionDTO):
        self._producto(producto_id)
        nombre = validar_tipo_empaque(dto.nombre)
        validar_factor_empaque(dto.cantidad_contenida)
        if dto.precio_lista_bs is not None:
            raise ReglaCatalogoError(
                "El precio de un empaque se calcula automáticamente desde la presentación base."
            )
        contenida = self._presentacion(dto.presentacion_contenida_id)
        if contenida.producto_id != producto_id:
            raise ReglaCatalogoError(
                "La presentación contenida debe pertenecer al mismo producto."
            )
        if not contenida.activa:
            raise ReglaCatalogoError(
                "Seleccione una presentación contenida activa."
            )
        validar_jerarquia_empaque(nombre, contenida)
        self._validar_nombre_presentacion(producto_id, nombre)
        self.repo.crear_presentacion(
            producto_id,
            nombre,
            contenida.id_presentacion,
            dto.cantidad_contenida,
            None,
            dto.activa,
        )
        return self.detalle_producto(producto_id)

    def actualizar_presentacion(self, presentacion_id, dto: ActualizarPresentacionDTO):
        actual = self._presentacion(presentacion_id)
        campos = {}
        cambia_estructura = False
        if dto.nombre is not None:
            nombre = (
                self._nombre(dto.nombre, "la presentación")
                if actual.es_base else validar_tipo_empaque(dto.nombre)
            )
            self._validar_nombre_presentacion(
                actual.producto_id, nombre, presentacion_id
            )
            campos["nombre"] = nombre
        if dto.cambiar_precio:
            if not actual.es_base:
                raise ReglaCatalogoError(
                    "Solo se puede editar el precio de la presentación base."
                )
            validar_precio(dto.precio_lista_bs)
            campos["precio_lista_bs"] = dto.precio_lista_bs
        if dto.activa is not None:
            campos["activa"] = dto.activa
        if actual.es_base:
            if dto.cambiar_contenida or dto.cantidad_contenida not in (None, 1):
                raise ReglaCatalogoError(
                    "La presentación base siempre equivale a una unidad y no contiene otra."
                )
        else:
            contenida_id = (
                dto.presentacion_contenida_id if dto.cambiar_contenida
                else actual.presentacion_contenida_id
            )
            cantidad = (
                dto.cantidad_contenida
                if dto.cantidad_contenida is not None
                else actual.cantidad_contenida
            )
            validar_factor_empaque(cantidad)
            contenida = self._presentacion(contenida_id)
            if contenida.producto_id != actual.producto_id:
                raise ReglaCatalogoError(
                    "La presentación contenida debe pertenecer al mismo producto."
                )
            if (
                contenida.id_presentacion != actual.presentacion_contenida_id
                and not contenida.activa
            ):
                raise ReglaCatalogoError(
                    "Seleccione una presentación contenida activa."
                )
            if self._crearia_ciclo(presentacion_id, contenida.id_presentacion):
                raise ReglaCatalogoError(
                    "La relación entre presentaciones formaría un ciclo."
                )
            validar_jerarquia_empaque(campos.get("nombre", actual.nombre), contenida)
            cambia_estructura = (
                contenida_id != actual.presentacion_contenida_id
                or cantidad != actual.cantidad_contenida
            )
            campos.update(
                presentacion_contenida_id=contenida_id,
                cantidad_contenida=cantidad,
            )
        if cambia_estructura and self.repo.presentacion_esta_comprometida(
            presentacion_id
        ):
            raise ConflictoCatalogoError(
                "El contenido de una presentación utilizada o emitida no puede cambiarse."
            )
        self.repo.actualizar_presentacion(presentacion_id, **campos)
        return self.detalle_producto(actual.producto_id)

    def desactivar_presentacion(self, presentacion_id):
        presentacion = self._presentacion(presentacion_id)
        if presentacion.es_base:
            raise ConflictoCatalogoError(
                "La presentación base no se desactiva por separado; desactive el producto."
            )
        self.repo.desactivar_presentacion(presentacion_id)
        return self.detalle_producto(presentacion.producto_id)

    def agregar_foto(self, producto_id, dto: CrearFotoProductoDTO):
        self._producto(producto_id)
        validar_foto(dto.archivo_url)
        if dto.orden < 0:
            raise ReglaCatalogoError("El orden de la fotografía no puede ser negativo.")
        with self.uow.atomic():
            self.repo.crear_foto(
                producto_id,
                dto.archivo_url.strip(),
                dto.es_principal,
                dto.orden,
            )
        return self.detalle_producto(producto_id)

    def eliminar_foto(self, producto_id, foto_id):
        producto = self._producto(producto_id)
        foto = next((item for item in producto.fotos if item.id_foto == foto_id), None)
        if not foto:
            raise NoEncontradoError("Fotografía no encontrada en este producto.")
        with self.uow.atomic():
            if not self.repo.eliminar_foto(producto_id, foto_id):
                raise NoEncontradoError("Fotografía no encontrada en este producto.")
        if self.almacen_fotos:
            self.almacen_fotos.eliminar(foto.archivo_url)
        return self.detalle_producto(producto_id)

    def marcar_foto_principal(self, producto_id, foto_id):
        self._producto(producto_id)
        with self.uow.atomic():
            if not self.repo.marcar_foto_principal(producto_id, foto_id):
                raise NoEncontradoError("Fotografía no encontrada en este producto.")
        return self.detalle_producto(producto_id)

    def listar_etiquetas(self):
        return self.repo.listar_etiquetas()

    def _auditar_producto(self, tipo, usuario_id, producto_id, detalle, cambios):
        if not self.auditoria:
            return
        self.auditoria.registrar(RegistrarEventoDTO(
            tipo_evento=tipo,
            severidad=SeveridadEvento.MEDIA,
            resultado=ResultadoEvento.EXITO,
            ip_origen="",
            id_usuario=usuario_id,
            detalle=detalle,
            modulo="PRODUCTOS",
            tipo_objeto="PRODUCTO",
            objeto_id=str(producto_id),
            cambios=cambios,
            exigir_persistencia=True,
        ))

    @staticmethod
    def _campos_auditables_producto(producto):
        return {
            "nombre": producto.nombre,
            "categoria_id": producto.categoria_id,
            "descripcion": producto.descripcion,
            "activo": producto.activo,
            "familia_predictiva_id": producto.familia_predictiva_id,
        }

    def _categoria(self, categoria_id):
        categoria = self.repo.obtener_categoria(categoria_id)
        if not categoria:
            raise NoEncontradoError("Categoría no encontrada.")
        return categoria

    def _categoria_activa(self, categoria_id):
        categoria = self._categoria(categoria_id)
        if not categoria.activa:
            raise ReglaCatalogoError(
                "Seleccione una categoría activa para el producto."
            )
        return categoria

    def _validar_padre_categoria(self, padre_id):
        if padre_id is None:
            return None
        padre = self._categoria(padre_id)
        if padre.categoria_padre_id:
            raise ReglaCatalogoError(
                "La jerarquía se limita a categoría y subcategoría."
            )
        if not padre.activa:
            raise ReglaCatalogoError("La categoría principal está desactivada.")
        return padre

    def _validar_nombre_categoria_unico(self, nombre, padre_id, excluir_id=None):
        if self.repo.existe_categoria_nombre(nombre, padre_id, excluir_id):
            raise ConflictoCatalogoError(
                "Ya existe una categoría con ese nombre en el mismo nivel."
            )

    def _producto(self, producto_id):
        producto = self.repo.obtener_producto(producto_id)
        if not producto:
            raise NoEncontradoError("Producto no encontrado.")
        return producto

    def _validar_familia_predictiva(self, familia_id):
        if familia_id is None:
            return None
        if not self.familias_predictivas:
            raise ReglaCatalogoError("La clasificación predictiva no está disponible.")
        familia = self.familias_predictivas.obtener(familia_id)
        if not familia:
            raise NoEncontradoError("Familia predictiva no encontrada.")
        if not familia.activa:
            raise ReglaCatalogoError("Seleccione una familia predictiva activa.")
        return familia.id_familia_predictiva

    def _presentacion(self, presentacion_id):
        if presentacion_id is None:
            raise ReglaCatalogoError("Seleccione la presentación contenida.")
        presentacion = self.repo.obtener_presentacion(presentacion_id)
        if not presentacion:
            raise NoEncontradoError("Presentación no encontrada.")
        return presentacion

    def _validar_nombre_presentacion(self, producto_id, nombre, excluir_id=None):
        for presentacion in self.repo.listar_presentaciones(producto_id):
            if (
                presentacion.id_presentacion != excluir_id
                and presentacion.nombre.casefold() == nombre.casefold()
            ):
                raise ConflictoCatalogoError(
                    "El producto ya tiene una presentación con ese nombre."
                )

    def _validar_nombre_producto_unico(self, nombre, categoria_id, excluir_id=None):
        if self.repo.existe_producto_nombre(nombre, categoria_id, excluir_id):
            raise ConflictoCatalogoError(
                "Ya existe un producto con ese nombre en la categoría seleccionada."
            )

    def _crearia_ciclo(self, presentacion_id, contenida_id):
        actual = contenida_id
        visitados = set()
        while actual is not None:
            if actual == presentacion_id:
                return True
            if actual in visitados:
                return True
            visitados.add(actual)
            presentacion = self.repo.obtener_presentacion(actual)
            actual = presentacion.presentacion_contenida_id if presentacion else None
        return False

    @staticmethod
    def _nombre(valor, etiqueta):
        validar_nombre(valor, etiqueta)
        return valor.strip()

    @staticmethod
    def _limpiar_etiquetas(etiquetas):
        resultado, vistas = [], set()
        for etiqueta in etiquetas:
            nombre = (etiqueta or "").strip()
            clave = nombre.casefold()
            if nombre and clave not in vistas:
                resultado.append(nombre)
                vistas.add(clave)
        return resultado

    def _equivalencia_base(self, presentacion, mapa):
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
    def _categoria_json(categoria):
        return {
            "id_categoria": categoria.id_categoria,
            "nombre": categoria.nombre,
            "categoria_padre_id": categoria.categoria_padre_id,
            "categoria_padre_nombre": categoria.categoria_padre_nombre,
            "activa": categoria.activa,
            "fecha_creacion": categoria.fecha_creacion,
        }

    def _presentacion_json(self, presentacion, mapa):
        codigo = presentacion.codigo_vigente
        equivalencia = self._equivalencia_base(presentacion, mapa)
        base = next((item for item in mapa.values() if item.es_base), None)
        precio = presentacion.precio_lista_bs if presentacion.es_base else (
            base.precio_lista_bs * equivalencia
            if base and base.precio_lista_bs is not None and equivalencia is not None
            else None
        )
        return {
            "id_presentacion": presentacion.id_presentacion,
            "producto_id": presentacion.producto_id,
            "nombre": presentacion.nombre,
            "presentacion_contenida_id": presentacion.presentacion_contenida_id,
            "presentacion_contenida_nombre": presentacion.presentacion_contenida_nombre,
            "cantidad_contenida": presentacion.cantidad_contenida,
            "equivalencia_base": equivalencia,
            "precio_lista_bs": (
                str(precio) if precio is not None else None
            ),
            "activa": presentacion.activa,
            "es_base": presentacion.es_base,
            "codigo_estado": codigo.estado if codigo else "pendiente",
            "codigo_vigente": (
                {
                    "id_codigo": codigo.id_codigo,
                    "valor": codigo.valor,
                    "simbologia": codigo.simbologia,
                    "origen": codigo.origen,
                    "estado": codigo.estado,
                    "emitido": codigo.emitido,
                    "fecha_primera_emision": codigo.fecha_primera_emision,
                }
                if codigo else None
            ),
            "fecha_creacion": presentacion.fecha_creacion,
            "fecha_actualizacion": presentacion.fecha_actualizacion,
        }

    def _producto_json(self, producto, resumen):
        mapa = {p.id_presentacion: p for p in producto.presentaciones}
        presentaciones = [self._presentacion_json(p, mapa) for p in producto.presentaciones]
        base = next((p for p in presentaciones if p["es_base"]), None)
        fotos = [
            {
                "id_foto": f.id_foto,
                "archivo_url": f.archivo_url,
                "es_principal": f.es_principal,
                "orden": f.orden,
            }
            for f in producto.fotos
        ]
        principal = next((f["archivo_url"] for f in fotos if f["es_principal"]), "")
        data = {
            "id_producto": producto.id_producto,
            "codigo_interno": producto.codigo_interno,
            "nombre": producto.nombre,
            "categoria_id": producto.categoria_id,
            "categoria_nombre": producto.categoria_nombre,
            "categoria_padre_id": producto.categoria_padre_id,
            "categoria_padre_nombre": producto.categoria_padre_nombre,
            "familia_predictiva_id": producto.familia_predictiva_id,
            "familia_predictiva_codigo": producto.familia_predictiva_codigo,
            "familia_predictiva_nombre": producto.familia_predictiva_nombre,
            "descripcion": producto.descripcion,
            "foto_principal_url": principal,
            "activo": producto.activo,
            "fecha_creacion": producto.fecha_creacion,
            "fecha_actualizacion": producto.fecha_actualizacion,
            "presentacion_base": base,
            "presentaciones": presentaciones,
            "total_presentaciones": len(presentaciones),
            "etiquetas": producto.etiquetas,
        }
        if not resumen:
            data.update(fotos=fotos)
        return data
