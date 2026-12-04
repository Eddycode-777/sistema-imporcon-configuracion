from datetime import date
from decimal import Decimal, InvalidOperation

from apps.supply.domain.recepcion_exceptions import (
    DatoRecepcionInvalidoError, RecepcionNoEditableError, RecepcionNoEncontradaError,
)
from apps.security.application.dtos.audit_dto import RegistrarEventoDTO
from apps.security.domain.constants import ResultadoEvento, SeveridadEvento, TipoEvento


class RecepcionService:
    def __init__(self, repo, reloj, uow, auditoria=None):
        self.repo, self.reloj, self.uow = repo, reloj, uow
        self.auditoria = auditoria

    def obtener(self, id_recepcion):
        detalle = self.repo.obtener(id_recepcion)
        if not detalle:
            raise RecepcionNoEncontradaError()
        detalle["indicador_llegada"] = self._indicador(detalle["contenedor"]["fecha_estimada_llegada"])
        return detalle

    def obtener_por_pedido(self, id_pedido):
        id_recepcion = self.repo.id_por_pedido(id_pedido)
        if not id_recepcion: raise RecepcionNoEncontradaError()
        return self.obtener(id_recepcion)

    def registrar_conteo(self, id_recepcion, cajas, usuario_id, motivo=None):
        detalle = self.obtener(id_recepcion)
        if detalle["estado"] == "finalizada": raise RecepcionNoEditableError()
        if cajas is None or isinstance(cajas, bool) or int(cajas) != cajas or cajas < 0:
            raise DatoRecepcionInvalidoError("Las cajas contadas deben ser un entero mayor o igual a cero.")
        with self.uow.atomic(): self.repo.registrar_conteo(id_recepcion, int(cajas), usuario_id, motivo, self.reloj.ahora())
        return self.obtener(id_recepcion)

    def crear_incidencia(self, id_recepcion, datos, usuario_id):
        with self.uow.atomic():
            self.repo.bloquear(id_recepcion)
            detalle = self.obtener(id_recepcion)
            if detalle["estado"] == "finalizada":
                raise RecepcionNoEditableError()
            limpios = self._validar_incidencia(detalle, datos)
            identificador = self.repo.crear_incidencia(
                id_recepcion, limpios, usuario_id, self.reloj.ahora()
            )
        return next(i for i in self.obtener(id_recepcion)["incidencias"] if i["id_incidencia"] == identificador)

    def actualizar_incidencia(self, id_recepcion, id_incidencia, datos, usuario_id, motivo=None):
        with self.uow.atomic():
            self.repo.bloquear(id_recepcion)
            detalle = self.obtener(id_recepcion)
            actual = next((i for i in detalle["incidencias"] if i["id_incidencia"] == id_incidencia), None)
            if not actual: raise RecepcionNoEncontradaError("La incidencia no pertenece a esta recepción.")
            if actual["estado_registro"] == "anulada": raise RecepcionNoEditableError("Una incidencia anulada no se modifica.")
            if detalle["estado"] == "finalizada": raise RecepcionNoEditableError()
            mezcla = {"tipo": actual["tipo"], "id_linea_id": actual["linea_pedido_id"],
                "cajas_afectadas": actual["cajas_afectadas"], "piezas_afectadas": actual["piezas_afectadas"],
                "piezas_recuperadas": actual["piezas_recuperadas"], "nota": actual["nota"],
                "estado_resolucion": actual["estado_resolucion"]}
            mezcla.update(datos)
            limpios = self._validar_incidencia(detalle, mezcla, id_incidencia)
            limpios = {k: v for k, v in limpios.items() if k in datos or (k == "piezas_recuperadas" and datos.get("tipo") == "faltante")}
            self.repo.actualizar_incidencia(
                id_incidencia, limpios, usuario_id, motivo, self.reloj.ahora()
            )
            self._auditar_correccion(
                id_recepcion, id_incidencia, usuario_id,
                "Incidencia de recepción actualizada.", motivo,
                {"antes": self._incidencia_auditable(actual), "despues": limpios},
            )
        return self.obtener(id_recepcion)

    def rectificar_incidencia_finalizada(self, id_recepcion, id_incidencia, datos, usuario_id, motivo):
        detalle = self.obtener(id_recepcion)
        if detalle["estado"] != "finalizada":
            raise RecepcionNoEditableError("La rectificacion administrativa solo corresponde a una recepcion finalizada.")
        actual = next((i for i in detalle["incidencias"] if i["id_incidencia"] == id_incidencia), None)
        if not actual:
            raise RecepcionNoEncontradaError("La incidencia no pertenece a esta recepcion.")
        if actual["estado_registro"] == "anulada":
            raise RecepcionNoEditableError("Una incidencia anulada no puede rectificarse.")
        if not (motivo or "").strip():
            raise DatoRecepcionInvalidoError("La rectificacion requiere un motivo.")
        if self.repo.linea_tiene_ingreso(actual["linea_pedido_id"]):
            raise RecepcionNoEditableError(
                "El producto ya ingreso al inventario. Realice una correccion de inventario vinculada al movimiento original."
            )
        permitidos = {"piezas_afectadas", "piezas_recuperadas", "nota"}
        cambios = {k: v for k, v in datos.items() if k in permitidos}
        mezcla = {
            "tipo": actual["tipo"], "id_linea_id": actual["linea_pedido_id"],
            "cajas_afectadas": actual["cajas_afectadas"],
            "piezas_afectadas": actual["piezas_afectadas"],
            "piezas_recuperadas": actual["piezas_recuperadas"],
            "nota": actual["nota"], "estado_resolucion": actual["estado_resolucion"],
        }
        mezcla.update(cambios)
        validados = self._validar_incidencia(detalle, mezcla, id_incidencia)
        limpios = {k: validados[k] for k in cambios}
        with self.uow.atomic():
            self.repo.rectificar_incidencia_finalizada(
                id_incidencia, limpios, usuario_id, motivo.strip(), self.reloj.ahora()
            )
            self._auditar_correccion(
                id_recepcion, id_incidencia, usuario_id,
                "Incidencia de una recepción finalizada rectificada.", motivo.strip(),
                {"antes": self._incidencia_auditable(actual), "despues": limpios},
            )
        return self.obtener(id_recepcion)

    def anular_incidencia(self, id_recepcion, id_incidencia, motivo, usuario_id):
        detalle=self.obtener(id_recepcion)
        if detalle["estado"] == "finalizada": raise RecepcionNoEditableError()
        incidencia=next((i for i in detalle["incidencias"] if i["id_incidencia"]==id_incidencia),None)
        if not incidencia: raise RecepcionNoEncontradaError("La incidencia no pertenece a esta recepción.")
        if incidencia["estado_registro"] == "anulada": raise RecepcionNoEditableError("La incidencia ya está anulada.")
        if not (motivo or "").strip(): raise DatoRecepcionInvalidoError("La anulación requiere una justificación.")
        with self.uow.atomic():
            self.repo.anular_incidencia(id_incidencia,motivo.strip(),usuario_id,self.reloj.ahora())
            self._auditar_correccion(
                id_recepcion, id_incidencia, usuario_id,
                "Incidencia de recepción anulada.", motivo.strip(),
                {"antes": {"estado_registro": incidencia["estado_registro"]}, "despues": {"estado_registro": "anulada"}},
            )
        return self.obtener(id_recepcion)

    def finalizar(self,id_recepcion,usuario_id):
        detalle=self.obtener(id_recepcion)
        if detalle["estado"] == "finalizada":
            return detalle
        if detalle["cajas_contadas"] is None: raise DatoRecepcionInvalidoError("Registre las cajas contadas antes de finalizar.")
        with self.uow.atomic():
            self.repo.finalizar(id_recepcion,usuario_id,self.reloj.ahora())
            self._auditar(
                TipoEvento.RECEPCION_REGISTRADA, id_recepcion, usuario_id,
                "Recepción de mercadería finalizada.",
                cambios={
                    "antes": {"estado": detalle["estado"]},
                    "despues": {"estado": "finalizada", "cajas_contadas": detalle["cajas_contadas"]},
                },
            )
        return self.obtener(id_recepcion)

    def reabrir(self,id_recepcion,motivo,usuario_id):
        self.obtener(id_recepcion)
        raise RecepcionNoEditableError(
            "La recepcion finalizada no se reabre. Rectifique un error antes del ingreso o use Correcciones de Inventario."
        )

    def _auditar_correccion(self, recepcion_id, incidencia_id, usuario_id, detalle, motivo, cambios):
        self._auditar(
            TipoEvento.RECEPCION_CORREGIDA, recepcion_id, usuario_id, detalle,
            motivo=motivo,
            cambios=cambios,
            contexto={"incidencia_id": incidencia_id},
        )

    def _auditar(self, tipo, recepcion_id, usuario_id, detalle, motivo=None, cambios=None, contexto=None):
        if not self.auditoria:
            return
        self.auditoria.registrar(RegistrarEventoDTO(
            tipo_evento=tipo,
            severidad=SeveridadEvento.MEDIA,
            resultado=ResultadoEvento.EXITO,
            ip_origen="",
            id_usuario=usuario_id,
            detalle=detalle,
            modulo="ABASTECIMIENTO",
            tipo_objeto="RECEPCION",
            objeto_id=str(recepcion_id),
            motivo=motivo,
            cambios=cambios,
            contexto=contexto,
            exigir_persistencia=True,
        ))

    @staticmethod
    def _incidencia_auditable(incidencia):
        campos = (
            "tipo", "linea_pedido_id", "cajas_afectadas", "piezas_afectadas",
            "piezas_recuperadas", "nota", "estado_resolucion", "estado_registro",
        )
        return {campo: incidencia.get(campo) for campo in campos}

    def _validar_incidencia(self, detalle, datos, excluir_incidencia_id=None):
        resultado={k:v for k,v in datos.items() if k in {"tipo","id_linea_id","cajas_afectadas","piezas_afectadas","piezas_recuperadas","foto_evidencia","nota","estado_resolucion"}}
        if resultado.get("tipo") not in {"danado","faltante"}: raise DatoRecepcionInvalidoError("El tipo debe ser dañado o faltante.")
        if resultado.get("estado_resolucion","pendiente") not in {"pendiente","resuelto","asumido_perdida"}: raise DatoRecepcionInvalidoError("Estado de resolución inválido.")
        resultado.setdefault("estado_resolucion","pendiente")
        linea_id=resultado.get("id_linea_id")
        if not linea_id:
            raise DatoRecepcionInvalidoError("Seleccione el producto afectado.")
        if linea_id not in {l["id_linea"] for l in detalle["lineas_embarcadas"]}:
            raise DatoRecepcionInvalidoError("Solo puede vincular un detalle embarcado de este contenedor.")
        cajas=resultado.get("cajas_afectadas")
        if cajas is not None and (isinstance(cajas,bool) or int(cajas)!=cajas or cajas<=0): raise DatoRecepcionInvalidoError("Las cajas afectadas deben ser un entero mayor que cero.")
        for campo in ("piezas_afectadas","piezas_recuperadas"):
            if resultado.get(campo) not in (None,""):
                try: resultado[campo]=Decimal(str(resultado[campo]))
                except InvalidOperation: raise DatoRecepcionInvalidoError("Las piezas deben ser cantidades válidas.")
                if resultado[campo] < 0: raise DatoRecepcionInvalidoError("Las cantidades no pueden ser negativas.")
            else: resultado[campo]=None
        if resultado.get("piezas_afectadas") is None or resultado["piezas_afectadas"] <= 0:
            raise DatoRecepcionInvalidoError("Ingrese una cantidad de unidades afectadas mayor que cero.")
        linea = next(l for l in detalle["lineas_embarcadas"] if l["id_linea"] == linea_id)
        otras_afectadas = sum((
            Decimal(str(i["piezas_afectadas"]))
            for i in detalle["incidencias"]
            if i["estado_registro"] == "vigente"
            and i["linea_pedido_id"] == linea_id
            and i["id_incidencia"] != excluir_incidencia_id
            and i["piezas_afectadas"] is not None
        ), Decimal("0"))
        if otras_afectadas + resultado["piezas_afectadas"] > Decimal(str(linea["cantidad"])):
            raise DatoRecepcionInvalidoError(
                "Las unidades afectadas acumuladas no pueden superar la cantidad embarcada del producto."
            )
        if resultado.get("piezas_recuperadas") is None:
            resultado["piezas_recuperadas"] = Decimal("0")
        if resultado["tipo"]=="faltante": resultado["piezas_recuperadas"]=Decimal("0")
        if resultado.get("piezas_afectadas") is not None and resultado.get("piezas_recuperadas") is not None and resultado["piezas_recuperadas"]>resultado["piezas_afectadas"]:
            raise DatoRecepcionInvalidoError("Las piezas recuperadas no pueden superar las afectadas.")
        return resultado

    def _indicador(self, fecha_estimada):
        if not fecha_estimada: return "Sin fecha estimada de llegada"
        diferencia=(fecha_estimada-self.reloj.ahora().date()).days
        if diferencia>0: return f"En tránsito · faltan {diferencia} días"
        if diferencia==0: return "Llegada estimada hoy"
        return f"En tránsito · atrasado {abs(diferencia)} días"
