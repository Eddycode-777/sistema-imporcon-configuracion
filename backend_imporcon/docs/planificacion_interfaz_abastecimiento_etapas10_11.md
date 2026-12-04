# Etapas 10 y 11: interfaz e integración con Abastecimiento

## Pantalla

La ruta protegida `/dashboard/analitica` contiene la pantalla **Análisis
Predictivo → Planificación de compras**. Solo está habilitada para la
administradora.

Permite:

- indicar fecha estimada de llegada y semanas de cobertura;
- seleccionar una o varias familias predictivas;
- elegir un escenario de visualización;
- generar el análisis sin seleccionar festividades manualmente;
- revisar stock, reservas, tránsito, demanda y necesidad;
- editar las participaciones por producto y validarlas al 100 %;
- guardar una planificación;
- crear un borrador de pedido en Abastecimiento.

Cuando la base todavía no contiene productos clasificados o aperturas de
inventario, la pantalla presenta `sin_productos` o `datos_incompletos`. No inventa
stock ni cantidades para ocultar la falta de datos.

## Persistencia normalizada

La planificación utiliza tres niveles:

```text
planificacion_compra_predictiva
  └─ planificacion_compra_familia
       └─ planificacion_compra_producto
```

La cabecera conserva fechas, cobertura, escenario, autora y vínculo opcional con
el pedido. El segundo nivel guarda el snapshot comercial por familia. El tercero
guarda la distribución por producto y la presentación utilizada.

No se duplican las entidades de Catálogo, productos, presentaciones, usuarios ni
pedidos: se referencian mediante claves foráneas. Los valores calculados son
snapshots deliberados porque deben conservar lo que la propietaria vio, aunque el
inventario cambie después.

## API

```http
POST /api/forecasting/planificaciones/
GET  /api/forecasting/planificaciones/
GET  /api/forecasting/planificaciones/{id}/
POST /api/forecasting/planificaciones/{id}/crear-borrador-pedido/
```

La creación del borrador requiere:

```json
{
  "agente_compra_id": 3,
  "clave_idempotencia": "uuid-generado-por-la-interfaz"
}
```

## Integración con Abastecimiento

El adaptador usa el caso de uso existente de pedidos. El pedido creado tiene:

- estado `en_preparacion`;
- origen `planificacion_predictiva`;
- nota con la planificación y la fecha estimada de llegada;
- una línea por producto cuya cantidad recomendada sea mayor a cero;
- cantidad expresada en presentaciones de compra;
- presentación/unidad sugerida;
- equivalencia en piezas dentro de las instrucciones;
- proveedor y precio pendientes de revisión.

La propietaria puede editar producto, cantidad, presentación, proveedor, precio e
instrucciones desde la pantalla normal de Abastecimiento.

También puede eliminar una línea mientras el pedido permanezca en preparación.
La eliminación deja en `NULL` el vínculo con la línea, pero conserva el snapshot
del producto y de las cantidades en la planificación predictiva para auditoría.

La operación es idempotente. La planificación se bloquea durante la creación y
queda enlazada mediante relación uno a uno con el pedido. Repetir el botón o la
misma solicitud devuelve el pedido existente sin crear otro ni duplicar líneas.

La predicción nunca cambia el pedido a `en_gestion_con_agente` ni `confirmado`.
Esos estados continúan sujetos al flujo normal de Abastecimiento.
