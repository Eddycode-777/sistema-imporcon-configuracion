class ErrorInventario(Exception):
    codigo_http = 422
    def __init__(self, mensaje): self.mensaje = mensaje; super().__init__(mensaje)


class ConflictoInventario(ErrorInventario):
    codigo_http = 409


class NoEncontradoInventario(ErrorInventario):
    codigo_http = 404
