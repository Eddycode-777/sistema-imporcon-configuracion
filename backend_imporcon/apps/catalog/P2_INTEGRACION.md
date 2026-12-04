# Contrato de P2 con P3 e Inventario

P2 identifica una presentación, pero no registra cantidades ni movimientos.

## Identificación

`GET /api/catalog/codigos/escanear/?valor=<codigo>` devuelve el producto, la
presentación, el estado del código y advertencias de desactivación o retiro. P3 puede
usar `producto_id` y `presentacion_id` para completar una selección; la cantidad debe
ser indicada y confirmada en su propio caso de uso.

Un `404` con `Código no registrado en el sistema` no autoriza crear fichas ni entradas
automáticamente. Un código retirado continúa resolviendo su referencia histórica, pero
no se considera vigente.

## Equivalencias y protección

La equivalencia se obtiene de las relaciones de P1. Una emisión definitiva en P2
compromete la presentación y todas las presentaciones inferiores que determinan su
contenido. `RepositorioCatalogo.presentacion_esta_comprometida()` ya consulta las
emisiones de P2; Inventario deberá ampliar ese mismo contrato para considerar sus
movimientos, sin importar modelos ORM dentro de los servicios de aplicación.

## Exclusiones deliberadas

- Escanear, previsualizar, descargar o imprimir no cambia stock.
- `emision_etiqueta.copias` registra copias solicitadas, no cajas recibidas.
- P2 no cuenta lecturas repetidas ni identifica cajas físicas individuales.
- La vinculación con líneas cerradas de Abastecimiento corresponde a P3 y debe
  conservarse en relaciones propias, sin reescribir el Excel o el pedido confirmado.
