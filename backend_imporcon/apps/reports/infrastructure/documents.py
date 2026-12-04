from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO
from xml.sax.saxutils import escape

from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.reports.application.interfaces import IGeneradorDocumentosReportes


DEFINICIONES = {
    "ventas": {
        "titulo": "Reporte de ventas",
        "columnas": [
            ("codigo", "Venta"), ("cliente", "Cliente"),
            ("fecha_confirmacion", "Fecha"), ("condicion_pago", "Condición"),
            ("subtotal_bruto", "Subtotal Bs"), ("descuento", "Descuento Bs"),
            ("total_neto", "Total Bs"), ("cantidad_lineas", "Productos"),
        ],
        "numericos": {"subtotal_bruto", "descuento", "total_neto", "cantidad_lineas", "unidades_base"},
    },
    "inventario_existencias": {
        "titulo": "Reporte de existencias",
        "columnas": [
            ("producto", "Producto"), ("categoria", "Categoría"),
            ("unidad_base", "Unidad base"), ("saldo_base", "Existencia"),
            ("stock_minimo_base", "Stock mínimo"), ("estado_stock", "Estado"),
            ("ubicaciones", "Ubicaciones"),
        ],
        "numericos": {"saldo_base", "stock_minimo_base"},
    },
    "inventario_movimientos": {
        "titulo": "Reporte de movimientos de inventario",
        "columnas": [
            ("fecha", "Fecha"), ("producto", "Producto"), ("tipo", "Movimiento"),
            ("direccion", "Dirección"), ("presentacion", "Presentación"),
            ("cantidad_presentacion", "Cantidad"), ("cantidad_base", "Unidades base"),
            ("referencia", "Referencia"), ("responsable", "Responsable"),
        ],
        "numericos": {"cantidad_presentacion", "cantidad_base"},
    },
    "cuentas_por_cobrar": {
        "titulo": "Reporte de cuentas por cobrar",
        "columnas": [
            ("venta", "Venta"), ("cliente", "Cliente"),
            ("total_financiado", "Total Bs"), ("total_pagado", "Pagado Bs"),
            ("saldo", "Saldo Bs"), ("saldo_vencido", "Vencido Bs"),
            ("cuotas_vencidas", "Cuotas vencidas"),
            ("proximo_vencimiento", "Próximo vencimiento"), ("estado", "Estado"),
        ],
        "numericos": {"total_financiado", "total_pagado", "saldo", "saldo_vencido", "cuotas_vencidas"},
    },
    "abastecimiento": {
        "titulo": "Reporte de abastecimiento",
        "columnas": [
            ("pedido", "Pedido"), ("estado", "Estado"), ("fecha_creacion", "Fecha"),
            ("agente", "Agente"), ("lineas_planificadas", "Planificadas"),
            ("lineas_embarcadas", "Embarcadas"), ("lineas_en_bodega", "En bodega"),
            ("lineas_no_entregadas", "No entregadas"), ("total_rmb", "Total RMB"),
            ("total_fob_usd", "Total FOB USD"), ("contenedor", "Contenedor"),
            ("fecha_estimada_llegada", "Llegada"), ("incidencias_pendientes", "Incidencias"),
        ],
        "numericos": {"lineas_planificadas", "lineas_embarcadas", "lineas_en_bodega", "lineas_no_entregadas", "total_rmb", "total_fob_usd", "incidencias_pendientes"},
    },
}


class GeneradorDocumentosReportes(IGeneradorDocumentosReportes):
    def generar(self, tipo, formato, datos):
        definicion = DEFINICIONES[tipo]
        if formato == "pdf":
            return self._pdf(definicion, datos)
        return self._excel(definicion, datos)

    def _pdf(self, definicion, datos):
        salida = BytesIO()
        documento = SimpleDocTemplate(
            salida, pagesize=landscape(A4), rightMargin=10 * mm, leftMargin=10 * mm,
            topMargin=10 * mm, bottomMargin=10 * mm, title=definicion["titulo"],
        )
        estilos = getSampleStyleSheet()
        titulo = ParagraphStyle(
            "TituloReporte", parent=estilos["Title"], fontName="Helvetica-Bold",
            fontSize=16, leading=19, textColor=colors.HexColor("#17365D"),
        )
        pequeno = ParagraphStyle(
            "CeldaReporte", parent=estilos["BodyText"], fontSize=6.8, leading=8.2,
        )
        centro = ParagraphStyle("CentroReporte", parent=pequeno, alignment=TA_CENTER)
        elementos = [
            Paragraph("IMPORCON S.R.L.", titulo),
            Paragraph(escape(definicion["titulo"]), estilos["Heading2"]),
            Paragraph(
                "Generado: %s" % timezone.localtime().strftime("%d/%m/%Y %H:%M"),
                estilos["BodyText"],
            ),
        ]
        filtros = datos.get("filtros") or {}
        if filtros.get("fecha_desde"):
            elementos.append(Paragraph(
                "Periodo: %s al %s" % (
                    self._texto(filtros["fecha_desde"]), self._texto(filtros["fecha_hasta"]),
                ), estilos["BodyText"],
            ))
        resumen = datos.get("resumen") or {}
        if resumen:
            resumen_texto = " · ".join(
                "%s: %s" % (clave.replace("_", " ").capitalize(), self._texto(valor))
                for clave, valor in resumen.items()
            )
            elementos.extend([Spacer(1, 2 * mm), Paragraph(escape(resumen_texto), pequeno)])
        elementos.append(Spacer(1, 4 * mm))
        columnas = definicion["columnas"]
        filas = [[Paragraph(escape(etiqueta), centro) for _, etiqueta in columnas]]
        for registro in datos.get("resultados", []):
            filas.append([
                Paragraph(escape(self._texto(registro.get(clave))), pequeno)
                for clave, _ in columnas
            ])
        if len(filas) == 1:
            filas.append([Paragraph("Sin resultados", centro)] + [""] * (len(columnas) - 1))
        ancho = 277 * mm / len(columnas)
        tabla = Table(filas, repeatRows=1, colWidths=[ancho] * len(columnas))
        tabla.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1D4ED8")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("GRID", (0, 0), (-1, -1), .3, colors.HexColor("#CBD5E1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
            ("LEFTPADDING", (0, 0), (-1, -1), 3),
            ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        elementos.append(tabla)
        documento.build(elementos)
        return salida.getvalue()

    def _excel(self, definicion, datos):
        libro = Workbook()
        hoja = libro.active
        hoja.title = "Reporte"
        columnas = definicion["columnas"]
        ultima = get_column_letter(len(columnas))
        hoja.merge_cells(f"A1:{ultima}1")
        hoja["A1"] = "IMPORCON S.R.L. · %s" % definicion["titulo"]
        hoja["A1"].font = Font(bold=True, color="FFFFFF", size=15)
        hoja["A1"].fill = PatternFill("solid", fgColor="17365D")
        hoja["A1"].alignment = Alignment(horizontal="center")
        hoja.append(["Generado", timezone.localtime().strftime("%d/%m/%Y %H:%M")])
        filtros = datos.get("filtros") or {}
        if filtros.get("fecha_desde"):
            hoja.append(["Periodo", self._texto(filtros["fecha_desde"]), "al", self._texto(filtros["fecha_hasta"])])
        else:
            hoja.append([])
        resumen = datos.get("resumen") or {}
        hoja.append([clave.replace("_", " ").capitalize() for clave in resumen])
        hoja.append([self._numero_excel(valor) for valor in resumen.values()])
        hoja.append([])
        fila_encabezado = hoja.max_row + 1
        hoja.append([etiqueta for _, etiqueta in columnas])
        for celda in hoja[fila_encabezado]:
            celda.font = Font(bold=True, color="FFFFFF")
            celda.fill = PatternFill("solid", fgColor="2563EB")
            celda.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        for registro in datos.get("resultados", []):
            hoja.append([
                self._valor_excel(clave, registro.get(clave), definicion["numericos"])
                for clave, _ in columnas
            ])
        hoja.freeze_panes = f"A{fila_encabezado + 1}"
        hoja.auto_filter.ref = f"A{fila_encabezado}:{ultima}{max(fila_encabezado, hoja.max_row)}"
        for indice, (clave, etiqueta) in enumerate(columnas, 1):
            ancho = min(34, max(12, len(etiqueta) + 3))
            if clave in {"producto", "cliente", "referencia", "responsable", "ubicaciones"}:
                ancho = 28
            hoja.column_dimensions[get_column_letter(indice)].width = ancho
        for fila in hoja.iter_rows(min_row=fila_encabezado + 1):
            for celda in fila:
                celda.alignment = Alignment(vertical="top", wrap_text=True)
        salida = BytesIO()
        libro.save(salida)
        return salida.getvalue()

    @classmethod
    def _texto(cls, valor):
        if valor is None or valor == "":
            return "—"
        if isinstance(valor, datetime):
            return timezone.localtime(valor).strftime("%d/%m/%Y %H:%M")
        if isinstance(valor, date):
            return valor.strftime("%d/%m/%Y")
        if isinstance(valor, list):
            return ", ".join(
                item.get("referencia", str(item)) if isinstance(item, dict) else str(item)
                for item in valor
            ) or "—"
        return str(valor).replace("_", " ").capitalize() if isinstance(valor, str) and valor in {
            "contado", "credito", "entrada", "salida", "normal", "bajo_minimo",
            "agotado", "sin_apertura", "vigente", "vencida", "en_preparacion",
            "en_gestion_con_agente", "confirmado", "cancelado", "embarcada",
            "en_bodega", "no_entregada",
        } else str(valor)

    @staticmethod
    def _numero_excel(valor):
        try:
            return float(Decimal(str(valor)))
        except (InvalidOperation, TypeError, ValueError):
            return valor

    @classmethod
    def _valor_excel(cls, clave, valor, numericos):
        if clave in numericos and valor is not None:
            return cls._numero_excel(valor)
        return cls._texto(valor)
