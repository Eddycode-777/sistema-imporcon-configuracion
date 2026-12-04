from dataclasses import replace

from apps.reports.domain.exceptions import ReglaReportes
from apps.reports.domain.validators import validar_paginacion, validar_rango_fechas


class ReportesService:
    MAXIMO_FILAS_EXPORTACION = 5000

    def __init__(self, repositorio, reloj, generador=None):
        self.repo = repositorio
        self.reloj = reloj
        self.generador = generador

    def ventas(self, filtros):
        filtros = self._con_rango(filtros)
        validar_paginacion(filtros.pagina, filtros.tamano)
        return self.repo.ventas(filtros)

    def inventario(self, filtros):
        validar_paginacion(filtros.pagina, filtros.tamano)
        if filtros.vista == "movimientos":
            filtros = self._con_rango(filtros)
            return self.repo.inventario_movimientos(filtros)
        if filtros.vista != "existencias":
            raise ReglaReportes("La vista de inventario no es válida.")
        return self.repo.inventario_existencias(filtros)

    def cuentas_por_cobrar(self, filtros):
        validar_paginacion(filtros.pagina, filtros.tamano)
        return self.repo.cuentas_por_cobrar(filtros, self.reloj.hoy())

    def abastecimiento(self, filtros):
        filtros = self._con_rango(filtros)
        validar_paginacion(filtros.pagina, filtros.tamano)
        return self.repo.abastecimiento(filtros)

    def exportar_ventas(self, filtros, formato):
        filtros = self._con_rango(filtros)
        return self._exportar("ventas", formato, filtros, self.repo.ventas)

    def exportar_inventario(self, filtros, formato):
        if filtros.vista == "movimientos":
            filtros = self._con_rango(filtros)
            return self._exportar("inventario_movimientos", formato, filtros, self.repo.inventario_movimientos)
        if filtros.vista != "existencias":
            raise ReglaReportes("La vista de inventario no es válida.")
        return self._exportar("inventario_existencias", formato, filtros, self.repo.inventario_existencias)

    def exportar_cuentas_por_cobrar(self, filtros, formato):
        return self._exportar(
            "cuentas_por_cobrar", formato, filtros,
            lambda internos: self.repo.cuentas_por_cobrar(internos, self.reloj.hoy()),
        )

    def exportar_abastecimiento(self, filtros, formato):
        filtros = self._con_rango(filtros)
        return self._exportar("abastecimiento", formato, filtros, self.repo.abastecimiento)

    def _exportar(self, tipo, formato, filtros, consulta):
        if formato not in {"pdf", "excel"}:
            raise ReglaReportes("El formato de exportación no es válido.")
        if not self.generador:
            raise RuntimeError("No se configuró el generador de documentos.")
        internos = replace(filtros, pagina=1, tamano=self.MAXIMO_FILAS_EXPORTACION + 1)
        datos = consulta(internos)
        total = datos["paginacion"]["total"]
        if total > self.MAXIMO_FILAS_EXPORTACION:
            raise ReglaReportes(
                "La exportación supera 5.000 filas. Reduzca el rango o aplique más filtros."
            )
        contenido = self.generador.generar(tipo, formato, datos)
        extension = "xlsx" if formato == "excel" else "pdf"
        fecha = self.reloj.hoy().isoformat()
        nombre = f"reporte-{tipo.replace('_', '-')}-{fecha}.{extension}"
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if formato == "excel" else "application/pdf"
        return {"contenido": contenido, "nombre": nombre, "mime": mime}

    def _con_rango(self, filtros):
        hoy = self.reloj.hoy()
        fecha_hasta = filtros.fecha_hasta or hoy
        fecha_desde = filtros.fecha_desde or fecha_hasta.replace(day=1)
        validar_rango_fechas(fecha_desde, fecha_hasta)
        return replace(filtros, fecha_desde=fecha_desde, fecha_hasta=fecha_hasta)
