from apps.supply.domain.exceptions import ErrorAbastecimiento


class RecepcionNoEncontradaError(ErrorAbastecimiento):
    codigo_http = 404
    mensaje_defecto = "La recepción no existe."


class RecepcionNoEditableError(ErrorAbastecimiento):
    codigo_http = 409
    mensaje_defecto = "La recepción finalizada está cerrada y no admite modificaciones."


class DatoRecepcionInvalidoError(ErrorAbastecimiento):
    codigo_http = 422
    mensaje_defecto = "Los datos de la recepción no son válidos."
