"""
Rutas de la API de Abastecimiento e Importaciones.

Se montan bajo `/api/supply/` desde `config/urls.py`.

El prefijo `publico/` agrupa los endpoints sin sesión. No es cosmético: separarlos
hace evidente al leer el archivo que `/publico/formulario/<token>` es la ÚNICA parte
del módulo que responde sin autenticación, que es justamente lo que un revisor de
seguridad necesita poder verificar de un vistazo.
"""

from django.urls import path

from apps.supply.presentation.views import (
    AgenteCompraCreateView,
    AgenteCompraListView,
    FormularioAgenteResponderView,
    FormularioAgenteView,
    ConfirmacionMarcarEnviadaView,
    ConfirmacionNuevaVersionView,
    ConfirmacionPublicaView,
    ConfirmacionPublicaPdfView,
    ItemDecisionView,
    ItemCompraSeparadaView,
    ItemCotizacionDeleteView,
    ItemRecotizarView,
    LineaConsultaReferenciaView,
    LineaDetailView,
    LineaListCreateView,
    PedidoCancelarView,
    PedidoDetailView,
    PedidoDocumentosView,
    PedidoPlanificacionPdfView,
    PedidoPlanificacionExcelView,
    PedidoResumenVigentePdfView,
    PedidoHistorialView,
    PedidoItemsPendientesView,
    PedidoListCreateView,
    PedidoPasarAGestionView,
    PedidoRevisionLineaView,
    PedidoEstadoPlanificacionLineaView,
    PedidoUpdateView,
    ProveedorListCreateView,
    RespuestaManualView,
    RegistrarCotizacionManualView,
    SolicitudCerrarView,
    SolicitudAccesoPdfView,
    SolicitudDetailView,
    SolicitudEnviarView,
    SolicitudItemCreateView,
    SolicitudListCreateView,
    ImportacionExcelAnalizarView,
    ImportacionExcelPrepararView,
    ImportacionExcelSesionView,
    ImportacionExcelConfirmarView,
    RecepcionPorPedidoView,
    RecepcionDetalleView,
    RecepcionConteoView,
    RecepcionIncidenciaCrearView,
    RecepcionIncidenciaActualizarView,
    RecepcionIncidenciaRectificarView,
    RecepcionIncidenciaAnularView,
    RecepcionFinalizarView,
    RecepcionReabrirView,
)

app_name = "supply"

urlpatterns = [
    path("pedidos/<int:id_pedido>/recepcion/", RecepcionPorPedidoView.as_view(), name="recepcion-por-pedido"),
    path("recepciones/<int:id_recepcion>/", RecepcionDetalleView.as_view(), name="recepcion-detalle"),
    path("recepciones/<int:id_recepcion>/conteo/", RecepcionConteoView.as_view(), name="recepcion-conteo"),
    path("recepciones/<int:id_recepcion>/incidencias/", RecepcionIncidenciaCrearView.as_view(), name="recepcion-incidencias"),
    path("recepciones/<int:id_recepcion>/incidencias/<int:id_incidencia>/", RecepcionIncidenciaActualizarView.as_view(), name="recepcion-incidencia-editar"),
    path("recepciones/<int:id_recepcion>/incidencias/<int:id_incidencia>/anular/", RecepcionIncidenciaAnularView.as_view(), name="recepcion-incidencia-anular"),
    path("recepciones/<int:id_recepcion>/incidencias/<int:id_incidencia>/rectificar/", RecepcionIncidenciaRectificarView.as_view(), name="recepcion-incidencia-rectificar"),
    path("recepciones/<int:id_recepcion>/finalizar/", RecepcionFinalizarView.as_view(), name="recepcion-finalizar"),
    path("recepciones/<int:id_recepcion>/reabrir/", RecepcionReabrirView.as_view(), name="recepcion-reabrir"),
    path("pedidos/<int:id_pedido>/importacion-excel/analizar/", ImportacionExcelAnalizarView.as_view(), name="excel-analizar"),
    path("pedidos/<int:id_pedido>/importacion-excel/preparar/", ImportacionExcelPrepararView.as_view(), name="excel-preparar"),
    path("importacion-excel/<uuid:sesion_id>/", ImportacionExcelSesionView.as_view(), name="excel-sesion"),
    path("importacion-excel/<uuid:sesion_id>/confirmar/", ImportacionExcelConfirmarView.as_view(), name="excel-confirmar"),
    # ─── Catálogos: agentes y proveedores ───
    path("agentes-compra/", AgenteCompraListView.as_view(), name="agentes-compra"),
    path("agentes-compra/crear/", AgenteCompraCreateView.as_view(), name="agentes-compra-crear"),
    path("proveedores/", ProveedorListCreateView.as_view(), name="proveedores"),

    # ─── Pedidos ───
    path("pedidos/", PedidoListCreateView.as_view(), name="pedidos"),
    path("pedidos/<int:id_pedido>/", PedidoDetailView.as_view(), name="pedido-detalle"),
    path("pedidos/<int:id_pedido>/editar/", PedidoUpdateView.as_view(), name="pedido-editar"),
    path("pedidos/<int:id_pedido>/cancelar/", PedidoCancelarView.as_view(), name="pedido-cancelar"),
    path("pedidos/<int:id_pedido>/historial/", PedidoHistorialView.as_view(), name="pedido-historial"),
    path("pedidos/<int:id_pedido>/documentos/", PedidoDocumentosView.as_view(), name="pedido-documentos"),
    path("pedidos/<int:id_pedido>/planificacion/pdf/", PedidoPlanificacionPdfView.as_view(), name="pedido-planificacion-pdf"),
    path("pedidos/<int:id_pedido>/planificacion/excel/", PedidoPlanificacionExcelView.as_view(), name="pedido-planificacion-excel"),
    path("pedidos/<int:id_pedido>/resumen-vigente/pdf/", PedidoResumenVigentePdfView.as_view(), name="pedido-resumen-vigente-pdf"),
    path(
        "pedidos/<int:id_pedido>/items-pendientes/",
        PedidoItemsPendientesView.as_view(),
        name="pedido-items-pendientes",
    ),

    # ─── Paso a gestión con el agente ───
    path(
        "pedidos/<int:id_pedido>/pasar-a-gestion/",
        PedidoPasarAGestionView.as_view(),
        name="pedido-pasar-a-gestion",
    ),

    # ─── Líneas ───
    path("pedidos/<int:id_pedido>/lineas/", LineaListCreateView.as_view(), name="lineas"),
    path("lineas/<int:id_linea>/", LineaDetailView.as_view(), name="linea-detalle"),
    path(
        "lineas/<int:id_linea>/revision/",
        PedidoRevisionLineaView.as_view(),
        name="linea-revision",
    ),
    path(
        "lineas/<int:id_linea>/estado-planificacion/",
        PedidoEstadoPlanificacionLineaView.as_view(),
        name="linea-estado-planificacion",
    ),
    path(
        "lineas/<int:id_linea>/consulta-referencia/",
        LineaConsultaReferenciaView.as_view(),
        name="linea-consulta-referencia",
    ),

    # ─── Solicitudes de cotización ───
    path("solicitudes/", SolicitudListCreateView.as_view(), name="solicitudes"),
    path("solicitudes/<int:id_solicitud>/", SolicitudDetailView.as_view(), name="solicitud-detalle"),
    path(
        "solicitudes/<int:id_solicitud>/enviar/",
        SolicitudEnviarView.as_view(),
        name="solicitud-enviar",
    ),
    path(
        "solicitudes/acceso/<str:token>/pdf/",
        SolicitudAccesoPdfView.as_view(),
        name="solicitud-acceso-pdf",
    ),
    path(
        "solicitudes/<int:id_solicitud>/cerrar/",
        SolicitudCerrarView.as_view(),
        name="solicitud-cerrar",
    ),
    path(
        "solicitudes/<int:id_solicitud>/items/",
        SolicitudItemCreateView.as_view(),
        name="solicitud-items",
    ),

    # ─── Decisiones sobre ítems ───
    path("items/<int:id_item>/decidir/", ItemDecisionView.as_view(), name="item-decidir"),
    path(
        "items/<int:id_item>/compra-separada/",
        ItemCompraSeparadaView.as_view(),
        name="item-compra-separada",
    ),
    path("items/<int:id_item>/", ItemCotizacionDeleteView.as_view(), name="item-eliminar"),
    path("items/<int:id_item>/recotizar/", ItemRecotizarView.as_view(), name="item-recotizar"),
    path(
        "confirmaciones/<int:id_confirmacion>/marcar-enviada/",
        ConfirmacionMarcarEnviadaView.as_view(),
        name="confirmacion-marcar-enviada",
    ),
    path(
        "confirmaciones/<int:id_confirmacion>/nueva-version/",
        ConfirmacionNuevaVersionView.as_view(),
        name="confirmacion-nueva-version",
    ),

    # ─── Respuesta manual transcrita ───
    path("respuestas-manuales/", RespuestaManualView.as_view(), name="respuestas-manuales"),
    path(
        "pedidos/<int:id_pedido>/cotizacion-manual/",
        RegistrarCotizacionManualView.as_view(),
        name="pedido-cotizacion-manual",
    ),

    # ─── Formulario público del agente ───
    # Únicos endpoints sin sesión. El token de un solo uso es la autorización.
    path("publico/formulario/<str:token>/", FormularioAgenteView.as_view(), name="formulario-agente"),
    path(
        "publico/confirmacion/<str:token>/",
        ConfirmacionPublicaView.as_view(),
        name="confirmacion-publica",
    ),
    path(
        "publico/confirmacion/<str:token>/pdf/",
        ConfirmacionPublicaPdfView.as_view(),
        name="confirmacion-publica-pdf",
    ),
    path(
        "publico/formulario/<str:token>/responder/",
        FormularioAgenteResponderView.as_view(),
        name="formulario-agente-responder",
    ),
]
