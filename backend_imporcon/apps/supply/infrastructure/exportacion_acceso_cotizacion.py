"""Documento sencillo para compartir el acceso público a una cotización."""

from io import BytesIO

from reportlab.graphics import renderPDF
from reportlab.graphics.barcode import qr
from reportlab.graphics.shapes import Drawing
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas


def generar_pdf_acceso_cotizacion(url: str, numero_pedido: str, fecha_expiracion=None) -> bytes:
    salida = BytesIO()
    documento = canvas.Canvas(salida, pagesize=A4)
    ancho, alto = A4

    documento.setTitle("Acceso a cotización")
    documento.setFont("Helvetica-Bold", 18)
    documento.drawCentredString(ancho / 2, alto - 35 * mm, "Solicitud de cotización")
    documento.setFont("Helvetica", 11)
    documento.drawCentredString(ancho / 2, alto - 44 * mm, f"Pedido {numero_pedido or 'sin número'}")

    codigo = qr.QrCodeWidget(url)
    x1, y1, x2, y2 = codigo.getBounds()
    medida = 62 * mm
    escala = medida / max(x2 - x1, y2 - y1)
    dibujo = Drawing(medida, medida, transform=[escala, 0, 0, escala, 0, 0])
    dibujo.add(codigo)
    renderPDF.draw(dibujo, documento, (ancho - medida) / 2, alto - 116 * mm)

    documento.setFont("Helvetica-Bold", 10)
    documento.drawCentredString(ancho / 2, alto - 127 * mm, "Escanea el código QR o abre el enlace:")
    documento.setFont("Helvetica", 8)
    texto = documento.beginText(24 * mm, alto - 137 * mm)
    texto.setLeading(4 * mm)
    limite = 92
    for inicio in range(0, len(url), limite):
        texto.textLine(url[inicio:inicio + limite])
    documento.drawText(texto)

    if fecha_expiracion:
        documento.setFont("Helvetica", 9)
        documento.drawCentredString(
            ancho / 2,
            28 * mm,
            "Enlace válido hasta %s" % fecha_expiracion.strftime("%d/%m/%Y %H:%M"),
        )

    documento.save()
    return salida.getvalue()
