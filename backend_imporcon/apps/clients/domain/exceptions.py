class ErrorClientes(Exception):
    mensaje_defecto = "Error en el módulo de clientes."
    codigo_http = 422

    def __init__(self, mensaje=None):
        self.mensaje = mensaje or self.mensaje_defecto
        super().__init__(self.mensaje)


class ClienteNoEncontrado(ErrorClientes):
    mensaje_defecto = "Cliente no encontrado."
    codigo_http = 404


class ConflictoClientes(ErrorClientes):
    mensaje_defecto = "La operación entra en conflicto con el estado actual."
    codigo_http = 409


class ReglaClientes(ErrorClientes):
    mensaje_defecto = "La operación no cumple las reglas de clientes."
    codigo_http = 422

