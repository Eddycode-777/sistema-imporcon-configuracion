"""Generación del PDF de confirmación enviado al agente de compra."""

from pathlib import Path

from django.conf import settings
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.supply.application.interfaces import IGeneradorPdfConfirmacion


class GeneradorPdfConfirmacion(IGeneradorPdfConfirmacion):
    """Crea un archivo independiente por número y versión."""

    def generar(self, contenido: dict, numero: int, version: int) -> str:
        carpeta = Path(settings.MEDIA_ROOT) / "supply" / "confirmaciones"
        carpeta.mkdir(parents=True, exist_ok=True)
        nombre = "confirmacion-%04d-v%02d.pdf" % (numero, version)
        ruta = carpeta / nombre

        estilos = getSampleStyleSheet()
        titulo = ParagraphStyle(
            "TituloConfirmacion",
            parent=estilos["Title"],
            alignment=TA_CENTER,
            textColor=colors.HexColor("#172554"),
            fontSize=18,
            spaceAfter=8,
        )
        normal = estilos["BodyText"]
        elementos = [
            Paragraph("IMPORCON S.R.L.", titulo),
            Paragraph("Confirmación de compra N.º %04d · Versión %d" % (numero, version), estilos["Heading2"]),
            Paragraph("Pedido: %s" % contenido.get("numero_pedido", ""), normal),
            Paragraph("Solicitud de cotización: #%s" % contenido.get("id_solicitud", ""), normal),
            Paragraph("Fecha: %s" % contenido.get("fecha_generacion", ""), normal),
            Paragraph("Responsable: %s" % contenido.get("responsable", ""), normal),
            Spacer(1, 7 * mm),
        ]

        filas = [["Tipo", "Producto", "Cantidad aprobada", "Precio RMB", "Proveedor"]]
        for item in contenido.get("items_aprobados", []):
            filas.append([
                item.get("tipo_etiqueta", item.get("tipo", "")),
                item.get("descripcion", ""),
                item.get("cantidad_confirmada", ""),
                item.get("precio_confirmado_rmb", ""),
                item.get("proveedor", ""),
            ])
        tabla = Table(filas, colWidths=[31 * mm, 61 * mm, 32 * mm, 26 * mm, 35 * mm], repeatRows=1)
        tabla.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1D4ED8")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ]))
        elementos.extend([tabla, Spacer(1, 8 * mm)])
        if contenido.get("nota_version"):
            elementos.append(Paragraph("Nota de versión: %s" % contenido["nota_version"], normal))
        elementos.append(Paragraph(
            "Este documento comunica los productos aprobados por la propietaria. "
            "No permite modificar ni aprobar productos.", normal
        ))

        SimpleDocTemplate(
            str(ruta), pagesize=A4, rightMargin=12 * mm, leftMargin=12 * mm,
            topMargin=14 * mm, bottomMargin=14 * mm,
        ).build(elementos)
        return "%ssupply/confirmaciones/%s" % (settings.MEDIA_URL.rstrip("/") + "/", nombre)
