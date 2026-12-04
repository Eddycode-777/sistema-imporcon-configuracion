# Integraciones pendientes de Clientes

El módulo `apps.clients` administra únicamente identidad, contacto, clasificación,
estado de crédito, activación y descuentos habituales. No mantiene un saldo editable.

Cuando se implementen Ventas y Cobros deberán integrarse mediante contratos de
aplicación, sin consultar modelos ORM de Clientes desde esos servicios:

- Ventas validará que una venta a crédito tenga cliente activo, cédula registrada y
  crédito habilitado. Antes de confirmar mostrará deuda actual, nuevo importe pendiente
  y deuda resultante.
- Ventas conservará en cada venta confirmada el porcentaje y monto de descuento aplicado.
- Cobros será responsable de abonos, deuda anterior y estado de revisión del saldo previo.
- Ventas o Cobros administrarán comprobantes, fotografías firmadas y envíos de correo.
- Pedidos, entregas y devoluciones pertenecerán a Ventas.

Hasta disponer de esos módulos, la API de detalle de Clientes devuelve el estado
`no_disponible` para compras, créditos, abonos y saldo. No debe interpretarse como cero.
