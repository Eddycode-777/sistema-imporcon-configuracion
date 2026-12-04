"""
Serializers del módulo de Abastecimiento e Importaciones.

Validan la forma de los datos que llegan por HTTP. NO validan reglas de negocio:
eso es trabajo del dominio. Un serializer que sabe que la ventana de 48 horas ya
venció sería una segunda implementación de la misma regla, y las dos se desincronizan.

Lo que sí hacen, y debe hacer todo serializer:
  · Rechazar tipos equivocados (un texto donde va un número).
  · Aplicar límites de longitud y de rango que son sobre la FORMA del dato, no sobre
    el estado del pedido.

El orden importa: si el serializer valida el tipo, el servicio recibe un `Decimal` y
no tiene que defenderse de un string.

Todos los campos de cantidad y precio son `DecimalField` con la misma escala que las
columnas: si el serializer aceptara más decimales de los que la columna guarda, el
dato se perdería en silencio al guardar.
"""

from decimal import Decimal

from rest_framework import serializers

from apps.supply.domain.constants import (
    DecisionRonda,
    EstadoItemCotizacion,
    EstadoPedido,
    EstadoPlanificacionLinea,
    EstadoSolicitud,
    EtiquetaAvance,
    MetodoEnvio,
    OrigenCambio,
    TipoItemCotizacion,
    ViaRespuestaCotizacion,
)

#: Escala de las cantidades. La misma que `linea_pedido.cantidad`.
ESCALA_CANTIDAD = 3
#: Escala de los precios. La misma que `linea_pedido.precio_unitario_rmb`.
ESCALA_PRECIO = 4


def _cantidad(**ajustes):
    """
    Cantidad: hasta tres decimales, nunca negativa.

    Los ajustes del llamador pisan los valores por defecto, así un campo puede
    endurecer el mínimo sin tener que repetir `max_digits` y `decimal_places`.
    """
    argumentos = {
        "max_digits": 14,
        "decimal_places": ESCALA_CANTIDAD,
        "min_value": 0,
    }
    argumentos.update(ajustes)
    return serializers.DecimalField(**argumentos)


def _precio(**ajustes):
    """Precio en RMB: hasta cuatro decimales, nunca negativo."""
    argumentos = {
        "max_digits": 14,
        "decimal_places": ESCALA_PRECIO,
        "min_value": 0,
    }
    argumentos.update(ajustes)
    return serializers.DecimalField(**argumentos)


# ─── Agentes y proveedores ───────────────────────────────────────────────────

class CrearAgenteCompraSerializer(serializers.Serializer):
    nombre = serializers.CharField(max_length=150)
    empresa = serializers.CharField(max_length=150, required=False, allow_blank=True)
    telefono_wechat = serializers.CharField(max_length=100, required=False, allow_blank=True)
    # El email es opcional en el modelo, pero si viene tiene que ser válido: es lo
    # que permite después el envío automático del PDF.
    email = serializers.EmailField(required=False, allow_blank=True)


class CrearProveedorSerializer(serializers.Serializer):
    codigo_tienda = serializers.CharField(max_length=60)
    nombre = serializers.CharField(max_length=200, required=False, allow_blank=True)
    telefono = serializers.CharField(max_length=100, required=False, allow_blank=True)
    linea_producto = serializers.CharField(max_length=200, required=False, allow_blank=True)
    agente_compra_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)


# ─── Pedido ───────────────────────────────────────────────────────────────────

class CrearPedidoSerializer(serializers.Serializer):
    """
    Alta de pedido.

    No lleva `estado`: el pedido siempre nace en `en_preparacion`. Aceptarlo aquí
    permitiría crear un pedido ya confirmado saltándose el ciclo completo.
    """

    agente_compra_id = serializers.IntegerField(min_value=1)
    nota_destino = serializers.CharField(max_length=200, required=False, allow_blank=True)
    etiqueta_avance = serializers.ChoiceField(
        choices=[e.value for e in EtiquetaAvance],
        required=False,
        allow_null=True,
    )


class ActualizarPedidoSerializer(serializers.Serializer):
    nota_destino = serializers.CharField(max_length=200, required=False, allow_blank=True)
    etiqueta_avance = serializers.ChoiceField(
        choices=[e.value for e in EtiquetaAvance],
        required=False,
        allow_null=True,
    )
    agente_compra_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)


class FiltroPedidosSerializer(serializers.Serializer):
    """Filtros de la lista de pedidos."""

    estado = serializers.ChoiceField(
        choices=[e.value for e in EstadoPedido], required=False
    )
    agente_compra_id = serializers.IntegerField(required=False, min_value=1)


# ─── Líneas ──────────────────────────────────────────────────────────────────

class CrearLineaSerializer(serializers.Serializer):
    """
    Alta de una línea de pedido.

    Deliberadamente NO valida que venga producto o descripción. Esa regla es del
    dominio, y duplicarla acá produciría dos mensajes distintos para el mismo error: el
    422 del dominio —"Indica un producto o describe qué se necesita"— y un 400 de campo
    que además la dejaría como si el campo estuviera mal escrito cuando lo que falta
    es una decisión de negocio.

    Tampoco valida la cantidad contra cero: una línea sin cantidad es válida al
    principio, cuando la dueña anota una necesidad general y todavía no sabe cuánto va
    a pedir.
    """

    descripcion_nueva = serializers.CharField(required=False, allow_blank=True)
    producto_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    proveedor_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    proveedor_texto = serializers.CharField(max_length=200, required=False, allow_blank=True)
    indicaciones_compra = serializers.CharField(required=False, allow_blank=True)
    foto_planificacion = serializers.ImageField(required=False, allow_null=True)
    cantidad = _cantidad(required=False, default=0)
    precio_unitario_rmb = _precio(required=False, allow_null=True, min_value=Decimal("0.0001"))
    unidad_texto = serializers.CharField(max_length=50, required=False, allow_blank=True)


class ActualizarLineaSerializer(serializers.Serializer):
    descripcion_nueva = serializers.CharField(required=False, allow_blank=True)
    producto_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    proveedor_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    proveedor_texto = serializers.CharField(max_length=200, required=False, allow_blank=True)
    indicaciones_compra = serializers.CharField(required=False, allow_blank=True)
    foto_planificacion = serializers.ImageField(required=False, allow_null=True)
    eliminar_foto_planificacion = serializers.BooleanField(required=False, default=False)
    cantidad = _cantidad(required=False)
    precio_unitario_rmb = _precio(required=False, allow_null=True, min_value=Decimal("0.0001"))
    unidad_texto = serializers.CharField(max_length=50, required=False, allow_blank=True)


class RevisionLineaSerializer(serializers.Serializer):
    requiere_revision = serializers.BooleanField()
    motivo_revision = serializers.CharField(required=False, allow_blank=True)

    def validate(self, data):
        """
        El motivo es obligatorio cuando la marca se activa.

        Se valida acá y también en el dominio. Queda duplicado a propósito: acá el
        mensaje es un error de campo que la dueña ve pegado al campo, que es mejor
        que un error global; y en el dominio sigue estando, que es lo que la protege
        si mañana alguien llama al servicio desde otro lado.
        """
        if data.get("requiere_revision") and not (data.get("motivo_revision") or "").strip():
            raise serializers.ValidationError(
                {
                    "motivo_revision": "Explica qué hay que revisar en esta línea."
                }
            )
        return data


class EstadoPlanificacionLineaSerializer(serializers.Serializer):
    estado_planificacion = serializers.ChoiceField(
        choices=[estado.value for estado in EstadoPlanificacionLinea]
    )


# ─── Consulta de precio de referencia ─────────────────────────────────────────

class RegistrarConsultaReferenciaSerializer(serializers.Serializer):
    """
    Precio de referencia consultado al agente.

    NO lleva `id_linea`: la línea viaja en la URL. Declararla también en el cuerpo
    haría que el serializer y la ruta pudieran contradecirse —`/lineas/7/` con
    `{"id_linea": 9}`— y no habría forma de saber cuál de los dos manda.
    """

    precio_referencia_rmb = _precio()
    disponible = serializers.BooleanField(required=False, default=True)
    nota = serializers.CharField(required=False, allow_blank=True)
    fecha_consulta = serializers.DateField(required=False, allow_null=True)


# ─── Paso a gestión con el agente ─────────────────────────────────────────────

class PrecioNegociadoSerializer(serializers.Serializer):
    id_linea = serializers.IntegerField(min_value=1)
    precio_unitario_rmb = _precio(min_value=Decimal("0.0001"))
    proveedor_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    proveedor_texto = serializers.CharField(max_length=200, required=False, allow_blank=True)


class PasarAGestionSerializer(serializers.Serializer):
    """
    Payload del paso a gestión con el agente.

    `precios` es una lista, no un diccionario, y cada elemento trae su `id_linea`. El
    servicio verifica que estén todas las líneas activas; el serializer solo
    comprueba la forma y que no haya ids repetidos, que es un error de captura evidente.
    """

    precios = PrecioNegociadoSerializer(many=True)

    def validate_precios(self, precios):
        ids = [p["id_linea"] for p in precios]
        repetidos = {i for i in ids if ids.count(i) > 1}
        if repetidos:
            raise serializers.ValidationError(
                "Estas líneas aparecen más de una vez: %s."
                % ", ".join(str(i) for i in sorted(repetidos))
            )
        return precios


# ─── Cotización ──────────────────────────────────────────────────────────────

class CrearSolicitudSerializer(serializers.Serializer):
    id_pedido = serializers.IntegerField(min_value=1)


class RegistrarItemCotizacionSerializer(serializers.Serializer):
    id_linea = serializers.IntegerField(min_value=1)
    tipo = serializers.ChoiceField(
        choices=[
            e.value
            for e in TipoItemCotizacion
            if e != TipoItemCotizacion.REGISTRO_DIRECTO
        ]
    )
    id_solicitud = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    cantidad_adicional = _cantidad(required=False, allow_null=True)


class EnviarSolicitudSerializer(serializers.Serializer):
    metodo = serializers.ChoiceField(
        choices=[MetodoEnvio.LINK_MANUAL.value],
        required=False,
        default=MetodoEnvio.LINK_MANUAL.value,
    )
    horas_validez = serializers.IntegerField(required=False, default=72, min_value=1, max_value=720)


class RespuestaItemSerializer(serializers.Serializer):
    """Una respuesta del agente sobre un ítem."""

    id_item = serializers.IntegerField(min_value=1)
    precio_unitario_rmb = _precio(required=False, allow_null=True)
    disponibilidad = serializers.ChoiceField(
        choices=["disponible", "agotado", "no_encontrado"],
        required=False,
        default="disponible",
    )
    comentario_agente = serializers.CharField(
        max_length=1000, required=False, allow_blank=True, allow_null=True
    )
    proveedor_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    proveedor_texto = serializers.CharField(max_length=200, required=False, allow_blank=True)
    foto_producto = serializers.CharField(max_length=500, required=False, allow_blank=True)
    via_respuesta = serializers.ChoiceField(
        choices=[e.value for e in ViaRespuestaCotizacion],
        required=False,
        default=ViaRespuestaCotizacion.FORMULARIO.value,
    )
    fecha_respuesta = serializers.DateField(required=False, allow_null=True)

    def validate(self, data):
        if data.get("disponibilidad", "disponible") == "disponible" and data.get(
            "precio_unitario_rmb"
        ) is None:
            raise serializers.ValidationError(
                {"precio_unitario_rmb": "Indique el precio del producto disponible."}
            )
        return data


class ResponderFormularioSerializer(serializers.Serializer):
    """
    Respuesta del agente desde el formulario público.

    El token NO viene en el cuerpo: viene en la URL. Aceptarlo en el body haría que
    la respuesta quedara registrada en los logs de la capa que la leyó.
    """

    respuestas = RespuestaItemSerializer(many=True)

    def validate_respuestas(self, respuestas):
        if not respuestas:
            raise serializers.ValidationError("El agente tiene que responder al menos un ítem.")
        ids = [r["id_item"] for r in respuestas]
        repetidos = {i for i in ids if ids.count(i) > 1}
        if repetidos:
            raise serializers.ValidationError(
                "Estos ítems aparecen más de una vez: %s."
                % ", ".join(str(i) for i in sorted(repetidos))
            )
        return respuestas


class FotoRespuestaCotizacionSerializer(serializers.Serializer):
    """Valida la imagen opcional adjunta por el agente."""

    foto = serializers.ImageField()

    def validate_foto(self, foto):
        if foto.size > 5 * 1024 * 1024:
            raise serializers.ValidationError("La imagen no puede superar 5 MB.")
        return foto


class RespuestaManualSerializer(serializers.Serializer):
    """Respuesta que la dueña transcribe de lo que le dijo el agente."""

    respuestas = RespuestaItemSerializer(many=True)


class RegistrarCotizacionManualSerializer(serializers.Serializer):
    """Acuerdo ya confirmado que se incorpora sin enviar un formulario al agente."""

    tipo = serializers.ChoiceField(
        choices=[
            TipoItemCotizacion.NUEVO_PRODUCTO.value,
            TipoItemCotizacion.AUMENTO_CANTIDAD.value,
        ]
    )
    id_linea = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    descripcion_nueva = serializers.CharField(required=False, allow_blank=True, max_length=500)
    producto_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    cantidad = _cantidad(min_value=Decimal("0.001"))
    unidad = serializers.CharField(max_length=50)
    precio_unitario_rmb = _precio(min_value=Decimal("0.0001"))
    proveedor_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    proveedor_texto = serializers.CharField(max_length=200, required=False, allow_blank=True)
    observacion = serializers.CharField(max_length=1000, required=False, allow_blank=True)

    def validate(self, data):
        if (
            data["tipo"] == TipoItemCotizacion.AUMENTO_CANTIDAD.value
            and data.get("id_linea") is None
        ):
            raise serializers.ValidationError(
                {"id_linea": "Selecciona el producto que recibirá el aumento."}
            )
        return data


class DecidirItemSerializer(serializers.Serializer):
    aprobar = serializers.BooleanField()
    motivo_rechazo = serializers.CharField(required=False, allow_blank=True)
    cantidad_final = serializers.DecimalField(max_digits=14, decimal_places=3, required=False, min_value=Decimal("0.001"))
    unidad = serializers.CharField(required=False, allow_blank=True, max_length=50)
    precio_unitario_rmb = serializers.DecimalField(max_digits=14, decimal_places=4, required=False, min_value=Decimal("0.0001"))
    proveedor_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    proveedor_texto = serializers.CharField(required=False, allow_blank=True, max_length=200)
    observacion = serializers.CharField(required=False, allow_blank=True, max_length=1000)

    def validate(self, data):
        """
        Exige motivo al rechazar.

        Sin motivo, los rechazos se acumulan sin explicación y a los dos meses nadie
        sabe por qué se descartó un precio, que es justo lo que hace falta para no
        volver a comprarlo.
        """
        if not data.get("aprobar") and not (data.get("motivo_rechazo") or "").strip():
            raise serializers.ValidationError(
                {
                    "motivo_rechazo": (
                        "Explica por qué se rechaza el precio. Si solo no conviene, "
                        "eso también es un motivo: escribe 'muy caro'."
                    )
                }
            )
        return data


class CancelarPedidoSerializer(serializers.Serializer):
    """
    Cancelación del pedido.

    El motivo es opcional en el schema porque el spec no lo exige, pero el servicio
    lo registra si viene. Guardarlo cuesta nada y después evita cualquier pregunta.
    """

    motivo = serializers.CharField(required=False, allow_blank=True)


# ─── Filtros ──────────────────────────────────────────────────────────────────

class FiltroSolicitudesSerializer(serializers.Serializer):
    estado = serializers.ChoiceField(
        choices=[e.value for e in EstadoSolicitud], required=False
    )


# ─── Salida ───────────────────────────────────────────────────────────────────

class LineaSerializer(serializers.Serializer):
    """Forma de salida de una línea. No valida: describe."""

    id_linea = serializers.IntegerField()
    descripcion = serializers.CharField()
    producto_id = serializers.IntegerField(allow_null=True)
    proveedor_id = serializers.IntegerField(allow_null=True)
    proveedor_texto = serializers.CharField(allow_null=True)
    indicaciones_compra = serializers.CharField(allow_null=True)
    foto_planificacion = serializers.CharField(allow_null=True)
    cantidad = _cantidad()
    cantidad_pedida = _cantidad(allow_null=True)
    precio_unitario_rmb = _precio(allow_null=True)
    precio_fob_usd = _precio(allow_null=True)
    codigo_item_excel = serializers.CharField(allow_null=True)
    cartones = serializers.DecimalField(max_digits=12, decimal_places=2, allow_null=True)
    cbm_total = serializers.DecimalField(max_digits=12, decimal_places=3, allow_null=True)
    estado_linea = serializers.CharField()
    estado_planificacion = serializers.CharField()
    estado_cumplimiento = serializers.CharField(allow_null=True)
    es_detalle_excel = serializers.BooleanField()
    estado_conciliacion = serializers.CharField(allow_null=True)
    grupo_carton_id = serializers.IntegerField(allow_null=True)
    unidad_texto = serializers.CharField(allow_null=True)
    origenes_excel = serializers.ListField(child=serializers.DictField(), required=False)
    agregada_post_gestion = serializers.BooleanField()
    requiere_revision = serializers.BooleanField()
    motivo_revision = serializers.CharField(allow_null=True)
    precio_referencia_rmb = _precio(allow_null=True)
    fecha_creacion = serializers.CharField(allow_null=True)


class PedidoSerializer(serializers.Serializer):
    id_pedido = serializers.IntegerField()
    numero_pedido = serializers.CharField()
    estado = serializers.CharField()
    agente_compra_id = serializers.IntegerField()
    nota_destino = serializers.CharField(allow_null=True)
    etiqueta_avance = serializers.CharField(allow_null=True)
    fecha_creacion = serializers.DateTimeField(allow_null=True)
    fecha_paso_gestion = serializers.DateTimeField(allow_null=True)
    fecha_excel_confirmado = serializers.DateTimeField(allow_null=True)
    total_productos = serializers.IntegerField(min_value=0)


class ConteoRecepcionSerializer(serializers.Serializer):
    cajas_contadas = serializers.IntegerField(min_value=0)
    motivo = serializers.CharField(required=False, allow_blank=True)


class IncidenciaRecepcionSerializer(serializers.Serializer):
    tipo = serializers.ChoiceField(choices=["danado", "faltante"])
    linea_pedido_id = serializers.IntegerField(required=False, allow_null=True)
    cajas_afectadas = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    piezas_afectadas = serializers.DecimalField(required=False, allow_null=True, max_digits=14, decimal_places=3, min_value=0)
    piezas_recuperadas = serializers.DecimalField(required=False, allow_null=True, max_digits=14, decimal_places=3, min_value=0)
    foto_evidencia = serializers.FileField(required=False, allow_null=True)
    nota = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    estado_resolucion = serializers.ChoiceField(choices=["pendiente", "resuelto", "asumido_perdida"], required=False)


class ActualizarIncidenciaRecepcionSerializer(IncidenciaRecepcionSerializer):
    tipo = serializers.ChoiceField(choices=["danado", "faltante"], required=False)
    motivo = serializers.CharField(required=False, allow_blank=True, write_only=True)


class RectificarIncidenciaRecepcionSerializer(serializers.Serializer):
    piezas_afectadas = serializers.DecimalField(max_digits=14, decimal_places=3, min_value=0)
    piezas_recuperadas = serializers.DecimalField(max_digits=14, decimal_places=3, min_value=0)
    nota = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    motivo = serializers.CharField(allow_blank=False, write_only=True)


class MotivoRecepcionSerializer(serializers.Serializer):
    motivo = serializers.CharField(allow_blank=False)
