"""
Servicios de infraestructura — Módulo de Abastecimiento e Importaciones.

Implementaciones de los contratos técnicos que no son repositorios: el reloj, la
unidad de trabajo, el generador de tokens y el generador de PDF.

Viven acá y no en Application porque son lo único que conoce Django o el sistema
de archivos.
"""

import os
import secrets
from datetime import datetime, timedelta
from decimal import Decimal

from django.utils import timezone
from django.conf import settings
from django.core.mail import send_mail

from apps.supply.application.interfaces import (
    IGeneradorPdfPedido,
    IEnviadorSolicitudCotizacion,
    IGeneradorToken,
    IReloj,
    IUnitOfWork,
)
from apps.supply.domain.constants import LONGITUD_TOKEN
from apps.supply.domain.entities import PedidoConLineasEntidad


class RelojSistema(IReloj):
    """
    Reloj real del sistema.

    Usa `timezone.now()` y no `datetime.now()` porque el proyecto usa `USE_TZ`. Con
    `datetime.now()` se compararía una fecha con zona contra otra naive y la
    comparación de la ventana de 48 horas fallaría con `TypeError` según la máquina.
    """

    def ahora(self) -> datetime:
        return timezone.now()


class RelojFijo(IReloj):
    """
    Reloj congelado, para pruebas.

    No va en los tests: va acá porque es una implementación válida del contrato y
    mantenerla en el paquete de tests haría que el servicio no se pueda probar desde
    un shell ni desde otro módulo.
    """

    def __init__(self, instante: datetime):
        self._instante = instante

    def ahora(self) -> datetime:
        return self._instante

    def avanzar(self, **kwargs) -> None:
        self._instante = self._instante + timedelta(**kwargs)


class UnitOfWorkDjango(IUnitOfWork):
    """Unidad de trabajo respaldada por `transaction.atomic()`."""

    def atomic(self):
        from django.db import transaction

        return transaction.atomic()


class GeneradorToken(IGeneradorToken):
    """
    Generador de tokens de un solo uso del formulario público.

    Usa `secrets.token_urlsafe`, no `random`: el enlace da acceso a los precios del
    pedido sin autenticación, así que tiene que ser impredecible. `random` es
    suficiente para barajar cartas y no para esto.

    `token_urlsafe(32)` produce 43 caracteres en base64url, que es exactamente
    `LONGITUD_TOKEN`. La comprobación existe para que, si alguien cambia el número de
    bytes, el desajuste con el `max_length` de la columna salte al generar el primer
    token en vez de aparecer como un error de guardado tres meses después.
    """

    def generar(self) -> str:
        token = secrets.token_urlsafe(32)
        if len(token) != LONGITUD_TOKEN:
            raise RuntimeError(
                "El token generado mide %d caracteres y se esperaban %d. "
                "Revisar los bytes de entrada y el max_length de la columna."
                % (len(token), LONGITUD_TOKEN)
            )
        return token


class EnviadorSolicitudCotizacionBrevo(IEnviadorSolicitudCotizacion):
    """Envía el enlace del formulario usando el SMTP/Brevo configurado en Django."""

    def enviar(self, email_destino, nombre_agente, numero_pedido, url_formulario,
               fecha_expiracion, cantidad_items):
        asunto = f"IMPORCON — Solicitud de cotización {numero_pedido}"
        mensaje = (
            f"Hola, {nombre_agente}.\n\n"
            f"IMPORCON S.R.L. te envía una solicitud de cotización con "
            f"{cantidad_items} producto(s) para el pedido {numero_pedido}.\n\n"
            f"Completa precios, disponibilidad, comentarios y fotografías aquí:\n\n"
            f"    {url_formulario}\n\n"
            f"El enlace estará disponible hasta "
            f"{timezone.localtime(fecha_expiracion).strftime('%d/%m/%Y %H:%M')}.\n"
            f"Es personal y se desactiva después de enviar la respuesta.\n\n"
            f"— Sistema IMPORCON S.R.L."
        )
        send_mail(
            subject=asunto,
            message=mensaje,
            from_email=settings.DEFAULT_FROM_EMAIL or settings.EMAIL_HOST_USER,
            recipient_list=[email_destino],
            fail_silently=False,
        )


class GeneradorPdfPedido(IGeneradorPdfPedido):
    """
    Generador del PDF formal del pedido.

    Genera un HTML plano con extensión `.html` en vez de un PDF binario real. Es una
    decisión deliberada y no una limitación escondida:

      · El PDF se genera al pasar a gestión con el agente y sirve para MOSTRAR y
        COMUNICAR el pedido, no para archivarlo como documento legal.
      · Generar un PDF real exigiría una dependencia binaria (reportlab, weasyprint
        con su cadena de librerías del sistema) que puede no estar instalada en el
        entorno de despliegue.
      · El contenido y el orden son los mismos. Cuando haga falta un PDF de verdad,
        se cambia el cuerpo de `generar` y el resto del módulo no se toca, porque
        todos dependen del contrato `IGeneradorPdfPedido`.

    El archivo se escribe con nombre derivado del número de pedido y una marca de
    tiempo, para que dos generaciones del mismo pedido no se pisen entre sí: el spec
    pide conservar cada versión.
    """

    def __init__(self, directorio_destino: str = "media/pedidos"):
        self._directorio = directorio_destino

    def generar(self, pedido: PedidoConLineasEntidad) -> str:
        os.makedirs(self._directorio, exist_ok=True)

        marca = pedido.pedido.fecha_paso_gestion or pedido.pedido.fecha_creacion
        sufijo = marca.strftime("%Y%m%d%H%M%S") if marca else "sin-fecha"
        nombre_archivo = "%s_%s.html" % (pedido.pedido.numero_pedido, sufijo)
        ruta = os.path.join(self._directorio, nombre_archivo)

        contenido = self._construir_html(pedido)
        with open(ruta, "w", encoding="utf-8") as archivo:
            archivo.write(contenido)

        return "/media/pedidos/" + nombre_archivo

    def _construir_html(self, pedido: PedidoConLineasEntidad) -> str:
        # La marca de tiempo se resuelve ACÁ y no se pasa desde `generar`: quien la
        # necesita para el nombre del archivo y quien la necesita para el encabezado
        # del documento son el mismo dato, y pasarlo por parámetro abría la puerta a
        # que uno se actualizara y el otro no.
        marca = pedido.pedido.fecha_paso_gestion or pedido.pedido.fecha_creacion

        filas = []
        # Solo las líneas activas van al PDF. Mostrarle al agente una línea que la
        # dueña anuló llevaría a cotizar algo que ya no se va a pedir.
        for linea in pedido.lineas_activas:
            filas.append(
                "<tr>"
                "<td>%s</td>"
                "<td class='num'>%s</td>"
                "<td class='num'>%s</td>"
                "<td>%s</td>"
                "</tr>"
                % (
                    self._escapar(linea.descripcion_nueva or self._texto_linea(linea)),
                    self._escapar(str(linea.cantidad)),
                    self._escapar(
                        str(linea.precio_unitario_rmb) if linea.precio_unitario_rmb is not None else "—"
                    ),
                    self._escapar(linea.proveedor_texto or self._proveedor(linea)),
                )
            )

        total = sum(
            (linea.cantidad or Decimal("0")) * (linea.precio_unitario_rmb or Decimal("0"))
            for linea in pedido.lineas_activas
        )

        agente = pedido.pedido.agente_compra_id

        return """<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<title>Pedido %(numero)s</title>
<style>
  body { font-family: -apple-system, "Segoe UI", Roboto, sans-serif; margin: 32px; color: #1a1a1a; }
  h1 { font-size: 20px; margin: 0 0 4px; }
  .meta { color: #666; font-size: 13px; margin-bottom: 20px; }
  table { width: 100%%; border-collapse: collapse; font-size: 14px; }
  th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid #e5e5e5; }
  th { background: #f7f7f8; font-weight: 600; }
  .num { text-align: right; font-variant-numeric: tabular-nums; }
  .total { margin-top: 16px; font-weight: 700; text-align: right; font-size: 15px; }
  .nota { margin-top: 24px; font-size: 12px; color: #888; }
</style>
</head>
<body>
  <h1>Pedido %(numero)s</h1>
  <div class="meta">
    %(destino)s &middot; Agente de compra #%(agente)s &middot; Generado el %(fecha)s
  </div>
  <table>
    <thead>
      <tr><th>Producto</th><th class="num">Cantidad</th><th class="num">Precio unitario (RMB)</th><th>Proveedor</th></tr>
    </thead>
    <tbody>
      %(filas)s
    </tbody>
  </table>
  <div class="total">Total estimado: %(total)s RMB</div>
  <div class="nota">
    Precios en RMB tal como los informó el agente. No incluyen conversión de moneda,
    container, logística ni gastos de importación.
  </div>
</body>
</html>
""" % {
            "numero": self._escapar(pedido.pedido.numero_pedido or ""),
            "destino": self._escapar(pedido.pedido.nota_destino or "Sin destino indicado"),
            "agente": self._escapar(str(agente)),
            "fecha": marca.strftime("%d/%m/%Y %H:%M") if marca else "—",
            "filas": "".join(filas),
            "total": self._escapar("%.2f" % total),
        }

    def _texto_linea(self, linea) -> str:
        if linea.producto_id:
            return "Producto #%s" % linea.producto_id
        return "Línea sin descripción"

    def _proveedor(self, linea) -> str:
        if linea.proveedor_id:
            return "Proveedor #%s" % linea.proveedor_id
        return "—"

    def _escapar(self, texto: str) -> str:
        """
        Escapa el texto antes de meterlo en el HTML.

        Las descripciones las escribe una persona a mano, así que un `&` o un `<` en
        "globos <fácil> & rápidos" rompería el documento o, peor, inyectaría etiquetas
        dentro del archivo que la dueña abre en su navegador.
        """
        return (
            str(texto)
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
            .replace("'", "&#39;")
        )
