from io import BytesIO

from django.conf import settings
from django.core.mail import EmailMessage
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _pdf(titulo, datos_cabecera, filas, totales):
    salida = BytesIO()
    doc = SimpleDocTemplate(salida, pagesize=A4, rightMargin=15 * mm, leftMargin=15 * mm, topMargin=12 * mm, bottomMargin=12 * mm)
    estilos = getSampleStyleSheet()
    elementos = [Paragraph("<b>IMPORCON S.R.L.</b>", estilos["Title"]), Paragraph(titulo, estilos["Heading2"]), Spacer(1, 4 * mm)]
    elementos.extend(Paragraph(f"<b>{etiqueta}:</b> {valor or '-'}", estilos["BodyText"]) for etiqueta, valor in datos_cabecera)
    elementos.append(Spacer(1, 4 * mm))
    tabla = Table(filas, repeatRows=1, colWidths=[25 * mm, 65 * mm, 25 * mm, 30 * mm, 30 * mm])
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2563EB")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("ALIGN", (2, 1), (-1, -1), "RIGHT"),
        ("FONTSIZE", (0, 0), (-1, -1), 8), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
    ]))
    elementos.extend([tabla, Spacer(1, 4 * mm)])
    elementos.extend(Paragraph(f"<b>{etiqueta}:</b> {valor}", estilos["BodyText"]) for etiqueta, valor in totales)
    elementos.extend([Spacer(1, 5 * mm), Paragraph("Documento comercial no fiscal. No es factura ni nota de crédito fiscal. Gracias por su preferencia.", estilos["BodyText"])])
    doc.build(elementos)
    return salida.getvalue()


def ticket_venta(venta):
    filas = [["Código", "Producto / presentación", "Cantidad", "P. unitario", "Subtotal"]]
    filas.extend([
        [d["codigo"], f"{d['descripcion']} · {d['presentacion']}", str(d["cantidad_presentacion"]), f"Bs {d['precio_presentacion']}", f"Bs {d['subtotal_neto']}"]
        for d in venta["detalles"]
    ])
    return _pdf("Nota/Ticket de venta", [
        ("N.º", venta["codigo"]), ("Fecha", venta["fecha_confirmacion"].strftime("%d/%m/%Y %H:%M")),
        ("Cliente", venta["cliente_nombre"]), ("Documento", venta["cliente_documento"]),
        ("Condición", venta["condicion_pago"].title()), ("Nota física", venta["numero_nota_fisica"]),
    ], filas, [
        ("Subtotal bruto", f"Bs {venta['subtotal_bruto']}"), ("Descuento", f"{venta['descuento_aplicado']} % · Bs {venta['monto_descuento']}"),
        ("TOTAL", f"Bs {venta['total_neto']}"), ("Pagado", f"Bs {venta['pagado']}"), ("Saldo", f"Bs {venta['saldo']}"),
    ])


def recibo_pago(pago):
    filas = [["Venta", "Aplicación", "", "", "Monto"]]
    filas.extend([[a["venta_codigo"], "Pago aplicado", "", "", f"Bs {a['monto_aplicado']}"] for a in pago["aplicaciones"]])
    medios = ", ".join(m["medio"].title() for m in pago["medios"])
    return _pdf("Recibo de pago", [
        ("N.º", pago["codigo"]), ("Fecha", pago["fecha_pago"].strftime("%d/%m/%Y %H:%M")),
        ("Cliente", pago["cliente_nombre"]), ("Documento", pago["cliente_documento"]), ("Medios", medios),
    ], filas, [
        ("Monto recibido y aplicado", f"Bs {pago['monto_total_aplicado']}"),
        ("Deuda anterior", f"Bs {pago['deuda_anterior']}"), ("Deuda nueva", f"Bs {pago['deuda_nueva']}"),
    ])


def enviar_documento(destinatario, asunto, cuerpo, nombre, contenido):
    correo = EmailMessage(asunto, cuerpo, getattr(settings, "DEFAULT_FROM_EMAIL", None), [destinatario])
    correo.attach(nombre, contenido, "application/pdf")
    correo.send(fail_silently=False)


class DocumentosVentasAdapter:
    """Adaptador de generación y envío inyectado en la aplicación."""

    @staticmethod
    def ticket_venta(venta):
        return ticket_venta(venta)

    @staticmethod
    def recibo_pago(pago):
        return recibo_pago(pago)

    @staticmethod
    def enviar(destinatario, asunto, texto, nombre, contenido):
        return enviar_documento(destinatario, asunto, texto, nombre, contenido)
