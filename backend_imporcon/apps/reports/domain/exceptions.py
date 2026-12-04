class ErrorReportes(Exception):
    mensaje_defecto = "Error en el módulo de reportes."
    codigo_http = 422

    def __init__(self, mensaje=None):
        self.mensaje = mensaje or self.mensaje_defecto
        super().__init__(self.mensaje)


class ReglaReportes(ErrorReportes):
    mensaje_defecto = "Los filtros del reporte no son válidos."
