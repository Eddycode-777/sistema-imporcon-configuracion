"""
Modelos Django ORM del módulo de Abastecimiento e Importaciones.

Este archivo NO define modelos. Django solo descubre modelos si están importables
desde `<app>/models.py`, y en este proyecto los modelos viven en la capa de
Infrastructure (arquitectura por capas). Este reexport existe únicamente para que
Django los registre.
"""

from apps.supply.infrastructure.models import (  # noqa: F401
    ModeloAgenteCompra,
    ModeloProveedor,
    ModeloPedido,
    ModeloLineaPedido,
    ModeloConsultaPrecioReferencia,
    ModeloSolicitudCotizacion,
    ModeloItemCotizacion,
    ModeloRondaCotizacion,
    ModeloEnvioSolicitudCotizacion,
    ModeloConfirmacionCotizacion,
    ModeloDocumentoPdfPedido,
    ModeloHistorialCambioPedido,
    ModeloGrupoCarton,
    ModeloContenedor,
    ModeloRecepcionContenedor,
    ModeloSesionImportacionExcel,
    ModeloImportacionExcelStaging,
    ModeloOrigenLineaExcel,
    ModeloIncidenciaRecepcion,
    ModeloHistorialRecepcion,
)
