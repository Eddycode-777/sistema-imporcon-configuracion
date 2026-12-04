class ErrorCatalogo(Exception):
    mensaje_defecto = "Error en el modulo de catalogo."
    codigo_http = 422

    def __init__(self, mensaje=None):
        self.mensaje = mensaje or self.mensaje_defecto
        super().__init__(self.mensaje)


class NoEncontradoError(ErrorCatalogo):
    mensaje_defecto = "Registro de catalogo no encontrado."
    codigo_http = 404


class ReglaCatalogoError(ErrorCatalogo):
    mensaje_defecto = "La operacion no cumple las reglas de catalogo."
    codigo_http = 422


class ConflictoCatalogoError(ErrorCatalogo):
    mensaje_defecto = "La operacion entra en conflicto con el estado actual del catalogo."
    codigo_http = 409
