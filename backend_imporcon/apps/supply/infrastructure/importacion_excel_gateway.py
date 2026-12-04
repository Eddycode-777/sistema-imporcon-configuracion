"""Casos de uso para preparar, conciliar y confirmar el Excel de cierre."""

import hashlib
import json
import uuid
from collections import defaultdict

from django.db import models, transaction

from apps.supply.domain.constants import EstadoPedido
from apps.supply.domain.exceptions import SesionImportacionNoEncontradaError
from apps.supply.application.interfaces import IImportacionExcelGateway, IReloj
from apps.supply.infrastructure.excel_parser import analizar_excel, extraer_filas
from apps.supply.infrastructure.models import (
    ModeloContenedor,
    ModeloGrupoCarton,
    ModeloImportacionExcelStaging,
    ModeloLineaPedido,
    ModeloOrigenLineaExcel,
    ModeloPedido,
    ModeloRecepcionContenedor,
    ModeloSesionImportacionExcel,
)


def _huella(pedido):
    datos = list(
        pedido.lineas.filter(es_detalle_excel=False)
        .order_by("id_linea")
        .values("id_linea", "cantidad", "precio_unitario_rmb", "estado_linea")
    )
    return hashlib.sha256(json.dumps(datos, default=str, sort_keys=True).encode()).hexdigest()


class ImportacionExcelGateway(IImportacionExcelGateway):
    CAMPOS_ENCABEZADO = {
        "codigo_contenedor",
        "numero_sello",
        "buque",
        "puerto_origen",
        "puerto_destino",
    }

    def __init__(self, reloj: IReloj):
        self._reloj = reloj

    def analizar(self, archivo):
        return analizar_excel(archivo)

    def preparar(self, pedido_id, archivo, decisiones, encabezado):
        pedido = ModeloPedido.objects.get(pk=pedido_id)
        if pedido.estado != EstadoPedido.EN_GESTION_CON_AGENTE.value:
            raise ValueError("Solo se puede importar en un pedido en gestión con agente.")
        faltantes = self.CAMPOS_ENCABEZADO - {
            clave for clave, valor in encabezado.items() if valor not in (None, "")
        }
        if faltantes:
            raise ValueError("Faltan datos del contenedor: " + ", ".join(sorted(faltantes)))

        filas = extraer_filas(archivo, decisiones)
        if not filas:
            raise ValueError("No se encontraron filas válidas en las pestañas incluidas.")
        self._asignar_detalles_temporales(filas)

        with transaction.atomic():
            sesion = ModeloSesionImportacionExcel.objects.create(
                sesion_importacion_id=uuid.uuid4(),
                id_pedido=pedido,
                encabezado=encabezado,
                mapeo_pestanas=decisiones,
                huella_pedido=_huella(pedido),
            )
            for fila in filas:
                motivo = fila.pop("motivo_revision")
                ModeloImportacionExcelStaging.objects.create(
                    sesion=sesion,
                    id_pedido=pedido,
                    motivo_revision=motivo
                    or "Revise el detalle con la lista formal impresa.",
                    **fila,
                )
        return self.obtener(str(sesion.pk))

    @staticmethod
    def _texto(valor):
        return str(valor or "").strip().lower()

    @classmethod
    def _firma_detalle(cls, fila):
        return (
            cls._texto(fila.get("codigo_item_excel")),
            fila.get("cantidad"),
            cls._texto(fila.get("unidad_texto")),
        )

    @classmethod
    def _asignar_detalles_temporales(cls, filas):
        """Une fuentes complementarias sin mezclar destinos de mercadería."""
        por_firma = defaultdict(list)
        for fila in filas:
            por_firma[cls._firma_detalle(fila)].append(fila)

        consecutivo = 0

        def nuevo_grupo(fuentes):
            nonlocal consecutivo
            consecutivo += 1
            clave = f"detalle-{consecutivo}"
            for fuente in fuentes:
                fuente["detalle_conciliado_id_temporal"] = clave
            return fuentes

        for fuentes in por_firma.values():
            packing = [f for f in fuentes if f["tipo_fuente"] == "packing_list"]
            invoices = [f for f in fuentes if f["tipo_fuente"] == "invoice"]
            internas = [
                f for f in fuentes if f["tipo_fuente"] == "cotizacion_interna"
            ]
            estados = [f for f in fuentes if f["tipo_fuente"] == "estado"]

            # Un estado representa otro destino y nunca se mezcla con embarcado.
            grupos_estado = [nuevo_grupo([estado]) for estado in estados]

            embarcados = [nuevo_grupo([fila]) for fila in packing]
            if packing and len(packing) == len(invoices):
                for grupo, invoice in zip(embarcados, invoices):
                    grupo.append(invoice)
                    invoice["detalle_conciliado_id_temporal"] = grupo[0][
                        "detalle_conciliado_id_temporal"
                    ]
            else:
                embarcados.extend(nuevo_grupo([invoice]) for invoice in invoices)

            # La cotización interna aporta RMB/proveedor. Solo se acopla cuando la
            # correspondencia con los detalles embarcados es uno a uno.
            if embarcados and len(internas) == len(embarcados):
                for grupo, interna in zip(embarcados, internas):
                    grupo.append(interna)
                    interna["detalle_conciliado_id_temporal"] = grupo[0][
                        "detalle_conciliado_id_temporal"
                    ]
            elif not embarcados and len(grupos_estado) == 1 and len(internas) == 1:
                grupos_estado[0].append(internas[0])
                internas[0]["detalle_conciliado_id_temporal"] = grupos_estado[0][0][
                    "detalle_conciliado_id_temporal"
                ]
            else:
                for interna in internas:
                    nuevo_grupo([interna])

    def obtener(self, sesion_id):
        try:
            sesion = ModeloSesionImportacionExcel.objects.get(pk=sesion_id)
        except ModeloSesionImportacionExcel.DoesNotExist as exc:
            raise SesionImportacionNoEncontradaError() from exc
        return {
            "sesion_importacion_id": str(sesion.pk),
            "pedido_id": sesion.id_pedido_id,
            "encabezado": sesion.encabezado,
            "fecha_confirmacion": sesion.fecha_confirmacion,
            "resultado_confirmacion": sesion.resultado_confirmacion,
            "filas": [
                self._fila_json(fila)
                for fila in sesion.filas.order_by(
                    "pestana_origen", "numero_fila_origen"
                )
            ],
        }

    @staticmethod
    def _fila_json(fila):
        return {
            "id_staging": fila.pk,
            "pestana_origen": fila.pestana_origen,
            "numero_fila_origen": fila.numero_fila_origen,
            "tipo_fuente": fila.tipo_fuente,
            "codigo_item_excel": fila.codigo_item_excel,
            "descripcion": fila.descripcion,
            "cantidad": str(fila.cantidad) if fila.cantidad is not None else None,
            "unidad_texto": fila.unidad_texto,
            "cartones": str(fila.cartones) if fila.cartones is not None else None,
            "cbm_total": str(fila.cbm_total) if fila.cbm_total is not None else None,
            "precio_fob_usd": (
                str(fila.precio_fob_usd)
                if fila.precio_fob_usd is not None
                else None
            ),
            "precio_unitario_rmb": (
                str(fila.precio_unitario_rmb)
                if fila.precio_unitario_rmb is not None
                else None
            ),
            "proveedor_texto": fila.proveedor_texto,
            "estado_cumplimiento": fila.estado_cumplimiento_detectado,
            "grupo_temporal": fila.grupo_carton_id_temporal,
            "detalle_temporal": fila.detalle_conciliado_id_temporal,
            "decision": fila.decision_conciliacion,
            "incluir": fila.incluir_en_importacion,
            "motivo_revision": fila.motivo_revision,
        }

    def conciliar(self, sesion_id, decisiones):
        try:
            sesion = ModeloSesionImportacionExcel.objects.get(pk=sesion_id)
        except ModeloSesionImportacionExcel.DoesNotExist as exc:
            raise SesionImportacionNoEncontradaError() from exc
        if sesion.resultado_confirmacion:
            raise ValueError("La importación ya fue confirmada y no admite cambios.")
        with transaction.atomic():
            por_detalle = {}
            filas_vistas = set()
            for dato in decisiones:
                fila = sesion.filas.select_for_update().get(pk=dato["id_staging"])
                if fila.pk in filas_vistas:
                    raise ValueError("Una fila no puede conciliarse dos veces.")
                filas_vistas.add(fila.pk)
                decision = dato.get("decision")
                if decision not in {"conciliada", "no_conciliada"}:
                    raise ValueError("Cada fila incluida necesita una decisión explícita.")
                detalle = (
                    dato.get("detalle_temporal")
                    or fila.detalle_conciliado_id_temporal
                    or f"fila-{fila.pk}"
                )
                if (
                    fila.detalle_conciliado_id_temporal
                    and detalle != fila.detalle_conciliado_id_temporal
                ):
                    raise ValueError(
                        "No se puede cambiar la agrupación detectada durante la conciliación."
                    )
                firma_decision = (decision, dato.get("incluir", True))
                if detalle in por_detalle and por_detalle[detalle] != firma_decision:
                    raise ValueError(
                        "Todas las fuentes de un mismo detalle deben tener la misma conciliación."
                    )
                por_detalle[detalle] = firma_decision

                fila.decision_conciliacion = decision
                fila.detalle_conciliado_id_temporal = detalle
                fila.incluir_en_importacion = dato.get("incluir", True)
                fila.motivo_revision = None
                fila.save()
        return self.obtener(sesion_id)

    def confirmar(self, sesion_id):
        with transaction.atomic():
            try:
                sesion = (
                    ModeloSesionImportacionExcel.objects.select_for_update()
                    .select_related("id_pedido")
                    .get(pk=sesion_id)
                )
            except ModeloSesionImportacionExcel.DoesNotExist as exc:
                raise SesionImportacionNoEncontradaError() from exc
            if sesion.resultado_confirmacion:
                return sesion.resultado_confirmacion
            pedido = ModeloPedido.objects.select_for_update().get(
                pk=sesion.id_pedido_id
            )
            if (
                pedido.estado != EstadoPedido.EN_GESTION_CON_AGENTE.value
                or pedido.fecha_excel_confirmado
            ):
                raise ValueError("El pedido ya no admite esta confirmación.")
            if _huella(pedido) != sesion.huella_pedido:
                raise ValueError(
                    "El pedido cambió desde el análisis. Vuelva a importar el archivo."
                )

            filas = list(sesion.filas.filter(incluir_en_importacion=True))
            if not filas or any(
                fila.decision_conciliacion == "pendiente"
                or not fila.detalle_conciliado_id_temporal
                for fila in filas
            ):
                raise ValueError("Aún existen filas sin conciliar.")
            if any(fila.motivo_revision for fila in filas):
                raise ValueError("Resuelva las revisiones pendientes antes de confirmar.")
            self._validar_detalles(filas)

            encabezado = sesion.encabezado
            contenedor = ModeloContenedor.objects.create(id_pedido=pedido, **encabezado)
            ModeloRecepcionContenedor.objects.create(id_contenedor=contenedor)
            grupos = {}
            for clave, agrupadas in self._agrupar(
                filas, "grupo_carton_id_temporal"
            ).items():
                if clave:
                    primera = agrupadas[0]
                    grupos[clave] = ModeloGrupoCarton.objects.create(
                        id_pedido=pedido,
                        cartones=primera.cartones,
                        cbm_total=primera.cbm_total,
                        pestana_origen=primera.pestana_origen,
                    )

            for fuentes in self._agrupar(
                filas, "detalle_conciliado_id_temporal"
            ).values():
                base = fuentes[0]

                def valor(campo, prioridad):
                    for tipo in prioridad:
                        encontrado = next(
                            (
                                getattr(fuente, campo)
                                for fuente in fuentes
                                if fuente.tipo_fuente == tipo
                                and getattr(fuente, campo) not in (None, "")
                            ),
                            None,
                        )
                        if encontrado is not None:
                            return encontrado
                    return None

                datos_producto = ("cotizacion_interna", "estado", "packing_list", "invoice")
                datos_logisticos = ("packing_list", "estado", "cotizacion_interna", "invoice")
                datos_estado = ("estado", "packing_list", "invoice", "cotizacion_interna")

                linea = ModeloLineaPedido.objects.create(
                    id_pedido=pedido,
                    descripcion_nueva=valor("descripcion", datos_producto) or base.codigo_item_excel,
                    cantidad=valor("cantidad", datos_estado) or 0,
                    cantidad_pedida=None,
                    precio_unitario_rmb=valor("precio_unitario_rmb", datos_producto),
                    precio_fob_usd=valor("precio_fob_usd", ("invoice",)),
                    codigo_item_excel=valor("codigo_item_excel", datos_producto),
                    id_proveedor=None,
                    proveedor_texto=valor("proveedor_texto", datos_producto),
                    estado_cumplimiento=valor("estado_cumplimiento_detectado", datos_estado),
                    unidad_texto=valor("unidad_texto", datos_estado),
                    id_grupo_carton=grupos.get(valor("grupo_carton_id_temporal", datos_logisticos)),
                    cartones=valor("cartones", datos_logisticos),
                    cbm_total=valor("cbm_total", datos_logisticos),
                    es_detalle_excel=True,
                    estado_conciliacion=base.decision_conciliacion,
                    requiere_revision=(
                        base.decision_conciliacion == "no_conciliada"
                    ),
                    motivo_revision=(
                        "Detalle no conciliado con la lista formal."
                        if base.decision_conciliacion == "no_conciliada"
                        else None
                    ),
                )
                for fuente in fuentes:
                    ModeloOrigenLineaExcel.objects.create(
                        id_linea=linea,
                        sesion_importacion_id=sesion.pk,
                        pestana_origen=fuente.pestana_origen,
                        numero_fila_origen=fuente.numero_fila_origen,
                        tipo_fuente=fuente.tipo_fuente,
                        codigo_item_excel=fuente.codigo_item_excel,
                    )

            pedido.lineas.filter(
                es_detalle_excel=False, cantidad_pedida__isnull=True
            ).update(cantidad_pedida=models.F("cantidad"))
            pedido.estado = EstadoPedido.CONFIRMADO.value
            ahora = self._reloj.ahora()
            pedido.fecha_excel_confirmado = ahora
            pedido.save(update_fields=["estado", "fecha_excel_confirmado"])
            resultado = {
                "pedido_id": pedido.pk,
                "estado": pedido.estado,
                "contenedor_id": contenedor.pk,
            }
            sesion.fecha_confirmacion = ahora
            sesion.resultado_confirmacion = resultado
            sesion.save(update_fields=["fecha_confirmacion", "resultado_confirmacion"])
            return resultado

    @classmethod
    def _validar_detalles(cls, filas):
        for fuentes in cls._agrupar(
            filas, "detalle_conciliado_id_temporal"
        ).values():
            decisiones = {fila.decision_conciliacion for fila in fuentes}
            codigos = {cls._texto(fila.codigo_item_excel) for fila in fuentes}
            cantidades = {
                fila.cantidad for fila in fuentes if fila.cantidad is not None
            }
            destinos = {
                fila.estado_cumplimiento_detectado
                for fila in fuentes
                if fila.estado_cumplimiento_detectado
            }
            if len(decisiones) != 1:
                raise ValueError(
                    "Las fuentes de un detalle tienen conciliaciones diferentes."
                )
            if len(codigos) != 1 or len(cantidades) > 1:
                raise ValueError(
                    "Las fuentes agrupadas no corresponden al mismo producto y cantidad."
                )
            if len(destinos) > 1:
                raise ValueError(
                    "Un detalle no puede mezclar mercadería embarcada, en bodega y no entregada."
                )

    @staticmethod
    def _agrupar(filas, atributo):
        resultado = defaultdict(list)
        for fila in filas:
            resultado[getattr(fila, atributo)].append(fila)
        return resultado

    @staticmethod
    def _agrupar_diccionarios(filas, campo):
        resultado = defaultdict(list)
        for fila in filas:
            resultado[fila.get(campo)].append(fila)
        return resultado
