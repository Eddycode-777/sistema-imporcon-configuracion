class ErrorPedidos(Exception):
    codigo_http = 422

    def __init__(self, mensaje):
        self.mensaje = mensaje
        super().__init__(mensaje)


class PedidoNoEncontrado(ErrorPedidos):
    codigo_http = 404


class ConflictoPedido(ErrorPedidos):
    codigo_http = 409


class ReglaPedido(ErrorPedidos):
    codigo_http = 422


class ErrorVentas(ErrorPedidos):
    """Base de errores del submódulo de ventas y cobros."""


class VentaNoEncontrada(ErrorVentas):
    codigo_http = 404


class ConflictoVenta(ErrorVentas):
    codigo_http = 409


class ReglaVenta(ErrorVentas):
    codigo_http = 422
