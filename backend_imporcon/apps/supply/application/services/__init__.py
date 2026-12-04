"""
Servicios de Application — Abastecimiento e Importaciones.

Los servicios viven acá, no en `apps/supply/application/services/pedido_service.py`
suelto: el paquete los agrupa y deja explícito que son el corazón de la capa de
aplicación, la que coordina casos de uso usando el dominio.

No se exportan acá a propósito. Quien los use los importa del módulo concreto
(`from apps.supply.application.services.pedido_service import PedidoService`). Un
`__init__.py` reexportando todo facilitaría los imports, pero también escondería de
dónde viene cada clase y haría más difícil seguir el camino de una dependencia.
"""