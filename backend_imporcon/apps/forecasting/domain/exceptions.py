class ErrorPronostico(Exception):
    mensaje_defecto = "No fue posible generar el pronostico."
    codigo_http = 422

    def __init__(self, mensaje=None):
        self.mensaje = mensaje or self.mensaje_defecto
        super().__init__(self.mensaje)


class PeriodoPronosticoInvalido(ErrorPronostico):
    mensaje_defecto = "El periodo solicitado no es valido."


class FamiliaPredictivaNoDisponible(ErrorPronostico):
    mensaje_defecto = "La familia predictiva no tiene un modelo disponible."
    codigo_http = 404


class PaqueteModelosInvalido(ErrorPronostico):
    mensaje_defecto = "El paquete de modelos predictivos no esta disponible."
    codigo_http = 503


class PlanificacionCompraNoDisponible(ErrorPronostico):
    mensaje_defecto = "La planificación de compra no existe."
    codigo_http = 404


class PlanificacionCompraIncompleta(ErrorPronostico):
    mensaje_defecto = "La planificación no está lista para crear un borrador."
    codigo_http = 409
