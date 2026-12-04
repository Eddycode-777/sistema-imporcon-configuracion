# API de reportes administrativos

Todos los endpoints son de solo lectura, requieren un access token y permiten
únicamente el rol `ADMINISTRADOR`. La respuesta usa importes decimales como texto
para no perder precisión monetaria.

## Convenciones comunes

- `fecha_desde` y `fecha_hasta`: formato `AAAA-MM-DD`; por defecto, mes actual.
- Rango máximo: 366 días.
- `pagina`: desde 1.
- `tamano`: entre 1 y 100; por defecto 20.
- Todos los listados devuelven `resultados` y `paginacion`.
- `paginacion` contiene `pagina`, `tamano_pagina`, `total` y `total_paginas`.

## Ventas

`GET /api/reports/ventas/`

Filtros adicionales: `q`, `condicion_pago`, `cliente_id`, `categoria_id`.

Devuelve `resumen` con cantidad, subtotal, descuentos, total neto y distribución
contado/crédito; `productos_mas_vendidos`; y las ventas paginadas.

## Inventario

`GET /api/reports/inventario/`

La consulta carga una sola vista por petición:

- `vista=existencias`: filtros `q`, `categoria_id` y `estado_stock` (`todos`,
  `normal`, `bajo_minimo`, `agotado`, `sin_apertura`).
- `vista=movimientos`: filtros de fecha, `q`, `categoria_id`, `tipo_movimiento` y
  `direccion` (`entrada`, `salida`).

Los saldos se calculan desde movimientos confirmados; no existe una copia de stock
en Reportes.

## Cuentas por cobrar

`GET /api/reports/cuentas-por-cobrar/`

Filtros: `q`, `estado` (`todos`, `vigente`, `vencida`).

Devuelve deuda total, deuda vencida, créditos activos y, por plan, saldo, cuotas
vencidas y próximo vencimiento. Los pagos anulados no reducen la deuda.

## Abastecimiento

`GET /api/reports/abastecimiento/`

Filtros adicionales: `q` y `estado` (`en_preparacion`,
`en_gestion_con_agente`, `confirmado`, `cancelado`).

Se mantienen separados los productos planificados de los detalles definitivos del
Excel. Los totales RMB y FOB USD se calculan solo desde detalles definitivos, sin
convertir monedas ni interpretar valores ausentes como cero de negocio. Las
incidencias anuladas no cuentan como vigentes.
