"""Exportadores de la lista de planificación de un pedido."""

from io import BytesIO
from pathlib import Path

from django.conf import settings
from openpyxl import Workbook
from openpyxl.drawing.image import Image as ExcelImage
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


ESTADOS = {"por_revisar": "Por revisar", "listo": "Listo"}


def _ruta_media(url):
    if not url:
        return None
    prefijo = settings.MEDIA_URL.rstrip("/") + "/"
    relativa = str(url).split(prefijo, 1)[-1] if prefijo in str(url) else str(url).lstrip("/")
    ruta = Path(settings.MEDIA_ROOT) / relativa
    return ruta if ruta.is_file() else None


def _proveedor(linea):
    return linea.proveedor_texto or (f"Proveedor #{linea.proveedor_id}" if linea.proveedor_id else "Sin proveedor")


def generar_pdf_planificacion(detalle):
    salida = BytesIO()
    documento = SimpleDocTemplate(
        salida, pagesize=landscape(A4), rightMargin=12 * mm, leftMargin=12 * mm,
        topMargin=12 * mm, bottomMargin=12 * mm,
        title=f"Planificación {detalle.pedido.numero_pedido}",
    )
    estilos = getSampleStyleSheet()
    titulo = ParagraphStyle("Titulo", parent=estilos["Title"], fontName="Helvetica-Bold", fontSize=16, leading=19, textColor=colors.HexColor("#17365D"))
    pequeno = ParagraphStyle("Pequeno", parent=estilos["BodyText"], fontName="Helvetica", fontSize=7.5, leading=9)
    centro = ParagraphStyle("Centro", parent=pequeno, alignment=TA_CENTER)
    historia = [Paragraph("Lista de planificación - Borrador", titulo), Spacer(1, 2 * mm)]
    historia.append(Paragraph(f"Pedido: {detalle.pedido.numero_pedido} &nbsp;&nbsp; Descripción: {detalle.pedido.nota_destino or 'Sin descripción'}", estilos["BodyText"]))
    historia.append(Spacer(1, 4 * mm))
    filas = [["Foto", "Producto", "Cantidad", "Precio ref. RMB", "Proveedor", "Estado", "Indicaciones de compra"]]
    for linea in detalle.lineas:
        if linea.estado_linea != "activa":
            continue
        ruta = _ruta_media(linea.foto_planificacion)
        foto = Image(str(ruta), width=18 * mm, height=18 * mm, kind="proportional") if ruta else Paragraph("Sin foto", centro)
        filas.append([
            foto,
            Paragraph(linea.descripcion, pequeno),
            Paragraph(str(linea.cantidad), centro),
            Paragraph(str(linea.precio_referencia_rmb) if linea.precio_referencia_rmb is not None else "Sin referencia", centro),
            Paragraph(_proveedor(linea), pequeno),
            Paragraph(ESTADOS.get(linea.estado_planificacion, linea.estado_planificacion), centro),
            Paragraph(linea.indicaciones_compra or "Sin indicaciones", pequeno),
        ])
    tabla = Table(filas, repeatRows=1, colWidths=[22*mm, 49*mm, 22*mm, 28*mm, 35*mm, 27*mm, 78*mm])
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#17365D")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 8),
        ("ALIGN", (0, 0), (-1, 0), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), .35, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("TOPPADDING", (0, 1), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 1), (-1, -1), 5),
    ]))
    historia.append(tabla)
    documento.build(historia)
    return salida.getvalue()


def generar_excel_planificacion(detalle):
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Planificación"
    hoja.append(["LISTA DE PLANIFICACIÓN - BORRADOR"])
    hoja.merge_cells("A1:H1")
    hoja["A1"].font = Font(bold=True, color="FFFFFF", size=15)
    hoja["A1"].fill = PatternFill("solid", fgColor="17365D")
    hoja["A1"].alignment = Alignment(horizontal="center")
    hoja.append(["Pedido", detalle.pedido.numero_pedido, "Descripción", detalle.pedido.nota_destino or "Sin descripción"])
    hoja.append([])
    encabezados = ["Foto", "Producto", "Cantidad", "Precio referencial RMB", "Proveedor", "Estado", "Indicaciones de compra", "Código interno"]
    hoja.append(encabezados)
    for celda in hoja[4]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor="2563EB")
        celda.alignment = Alignment(horizontal="center", vertical="center")
    fila = 5
    for linea in detalle.lineas:
        if linea.estado_linea != "activa":
            continue
        hoja.append([None, linea.descripcion, float(linea.cantidad), float(linea.precio_referencia_rmb) if linea.precio_referencia_rmb is not None else None, _proveedor(linea), ESTADOS.get(linea.estado_planificacion, linea.estado_planificacion), linea.indicaciones_compra or "", linea.producto_id])
        hoja.row_dimensions[fila].height = 52
        ruta = _ruta_media(linea.foto_planificacion)
        if ruta:
            imagen = ExcelImage(str(ruta)); imagen.width = 64; imagen.height = 64
            hoja.add_image(imagen, f"A{fila}")
        fila += 1
    hoja.freeze_panes = "A5"
    hoja.auto_filter.ref = f"A4:H{max(4, fila - 1)}"
    anchos = [12, 34, 14, 23, 24, 16, 55, 16]
    for indice, ancho in enumerate(anchos, 1):
        hoja.column_dimensions[get_column_letter(indice)].width = ancho
    for fila_celdas in hoja.iter_rows(min_row=5, max_row=max(5, fila - 1), min_col=1, max_col=8):
        for celda in fila_celdas:
            celda.alignment = Alignment(vertical="center", wrap_text=True)
    for celda in hoja["C"][4:]: celda.number_format = "#,##0.000"
    for celda in hoja["D"][4:]: celda.number_format = "#,##0.0000"
    salida = BytesIO(); libro.save(salida)
    return salida.getvalue()


def generar_pdf_resumen_vigente(detalle):
    """Resumen acumulado: armado original más incorporaciones aprobadas."""
    salida = BytesIO()
    documento = SimpleDocTemplate(
        salida, pagesize=A4, rightMargin=14 * mm, leftMargin=14 * mm,
        topMargin=14 * mm, bottomMargin=14 * mm,
        title=f"Lista formal {detalle.pedido.numero_pedido}",
    )
    estilos = getSampleStyleSheet()
    historia = [
        Paragraph("IMPORCON S.R.L. · Lista formal de compra", estilos["Title"]),
        Paragraph(
            f"Pedido: {detalle.pedido.numero_pedido} &nbsp;&nbsp; "
            f"Destino: {detalle.pedido.nota_destino or 'Sin descripción'}",
            estilos["BodyText"],
        ),
        Spacer(1, 5 * mm),
    ]
    filas = [["Origen", "Producto", "Cantidad", "Unidad", "Precio unitario RMB", "Proveedor"]]
    for linea in detalle.lineas:
        if (
            linea.estado_linea != "activa"
            or linea.es_detalle_excel
            or linea.estado_incorporacion != "aprobada"
        ):
            continue
        filas.append([
            "Cotización aprobada" if linea.agregada_post_gestion else "Pedido original",
            linea.descripcion,
            str(linea.cantidad),
            linea.unidad_texto or "unidades",
            str(linea.precio_unitario_rmb or "Pendiente"),
            _proveedor(linea),
        ])
    tabla = Table(filas, repeatRows=1, colWidths=[32*mm, 48*mm, 22*mm, 23*mm, 31*mm, 34*mm])
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#17365D")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), .35, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    historia.append(tabla)
    documento.build(historia)
    return salida.getvalue()
