"""Generación de símbolos y documentos provisionales de P2."""

from io import BytesIO

import barcode
from barcode.writer import ImageWriter, SVGWriter
from reportlab.lib.utils import ImageReader
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from apps.catalog.application.interfaces import IGeneradorEtiquetas


class GeneradorEtiquetasBarcode(IGeneradorEtiquetas):
    opciones_svg = {
        "module_width": 0.33,
        "module_height": 18,
        "quiet_zone": 3.5,
        "font_size": 10,
        "text_distance": 3,
        "write_text": True,
    }

    @staticmethod
    def _clase(codigo):
        return barcode.get_barcode_class(codigo.simbologia)

    def _objeto(self, codigo, writer):
        valor = codigo.valor[:12] if codigo.simbologia == "ean13" else codigo.valor
        return self._clase(codigo)(valor, writer=writer)

    def generar_svg(self, codigo):
        salida = BytesIO()
        self._objeto(codigo, SVGWriter()).write(salida, options=self.opciones_svg)
        return salida.getvalue()

    def _png(self, codigo):
        salida = BytesIO()
        self._objeto(codigo, ImageWriter()).write(
            salida,
            options={**self.opciones_svg, "dpi": 300},
        )
        salida.seek(0)
        return salida

    def generar_pdf(self, etiquetas):
        ancho, alto = A4
        margen_x = 10 * mm
        margen_y = 10 * mm
        espacio_x = 5 * mm
        espacio_y = 3 * mm
        columnas = 2
        filas = 4
        por_pagina = columnas * filas
        ancho_etiqueta = (ancho - 2 * margen_x - espacio_x) / columnas
        alto_etiqueta = (alto - 2 * margen_y - 3 * espacio_y) / filas
        salida = BytesIO()
        documento = canvas.Canvas(salida, pagesize=(ancho, alto))
        documento.setTitle("Etiquetas IMPORCON - 8 por hoja")
        indice = 0
        for etiqueta in etiquetas:
            imagen = ImageReader(self._png(etiqueta["codigo"]))
            for _ in range(etiqueta["copias"]):
                posicion = indice % por_pagina
                columna = posicion % columnas
                fila = posicion // columnas
                x = margen_x + columna * (ancho_etiqueta + espacio_x)
                y = alto - margen_y - (fila + 1) * alto_etiqueta - fila * espacio_y
                documento.setLineWidth(0.4)
                documento.setStrokeColorRGB(0.75, 0.78, 0.82)
                documento.roundRect(x, y, ancho_etiqueta, alto_etiqueta, 2 * mm, stroke=1, fill=0)
                documento.setFont("Helvetica-Bold", 9)
                documento.drawString(x + 4 * mm, y + alto_etiqueta - 7 * mm, etiqueta["producto"][:42])
                documento.setFont("Helvetica", 8)
                documento.drawString(x + 4 * mm, y + alto_etiqueta - 12 * mm, etiqueta["presentacion"][:48])
                documento.setFont("Helvetica", 6.5)
                documento.drawString(x + 4 * mm, y + alto_etiqueta - 17 * mm, etiqueta["contenido"][:62])
                documento.drawImage(
                    imagen,
                    x + 4 * mm,
                    y + 4 * mm,
                    width=ancho_etiqueta - 8 * mm,
                    height=alto_etiqueta - 24 * mm,
                    preserveAspectRatio=True,
                    anchor="c",
                    mask="auto",
                )
                indice += 1
                if indice % por_pagina == 0:
                    documento.showPage()
        if indice and indice % por_pagina:
            documento.showPage()
        documento.save()
        return salida.getvalue()
