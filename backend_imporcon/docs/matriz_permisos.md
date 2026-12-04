# Matriz de permisos de IMPORCON

## Regla general

La autorización del backend es la fuente de verdad. Angular puede ocultar botones y
proteger rutas, pero nunca sustituye la verificación del servidor. El rol
`ADMINISTRADOR` solo se aprovisiona mediante el comando de gestión y no se asigna
desde la API web.

| Módulo / operación | Administrador | Encargado | Auxiliar |
|---|:---:|:---:|:---:|
| Seguridad: administrar usuarios, roles y políticas | Sí | No | No |
| Seguridad: consultar y editar el perfil propio | Sí | Sí | Sí |
| Seguridad: consultar y revocar sesiones propias | Sí | Sí | Sí |
| Seguridad: consultar auditoría | Sí | No | No |
| Catálogo: consultar productos, presentaciones, precios y códigos | Sí | Sí | No directo |
| Catálogo: crear o modificar productos, precios y códigos | Sí | No | No |
| Abastecimiento: agentes, proveedores, pedidos y cotizaciones | Sí | No | No |
| Abastecimiento: importar y confirmar Excel | Sí | No | No |
| Recepción: consultar, contar y registrar incidencias antes de finalizar | Sí | Sí | No |
| Recepción: finalizar, rectificar después del cierre | Sí | No | No |
| Inventario: consultar existencias y casos | Sí | Sí | No directo |
| Inventario: reportar pérdida o daño | Sí | Sí | No |
| Inventario: confirmar pérdida, ajuste, aumento o corrección | Sí | No | No |
| Clientes: consultar y administrar | Sí | No | No |
| Pedidos de venta: crear, modificar, confirmar o cancelar | Sí | No | No |
| Pedidos de venta: consultar pedidos | Sí | Sí | Sí |
| Preparación: tomar/liberar producto, escanear, contar y reportar faltante | Sí | Sí | Sí |
| Preparación: finalizar pedido listo | Sí | Sí | Sí |
| Ventas confirmadas: consultar, incluido precio de venta | Sí | Sí | No |
| Ventas: confirmar, convertir pedido o crear plan de pago | Sí | No | No |
| Pagos: registrar o anular | Sí | No | No |
| Notificaciones administrativas | Sí | No | No |
| Reportes, exportaciones y Dashboard administrativo | Sí | No | No |

## Alcance a nivel de objeto

- Cada usuario solo consulta o revoca sus propias sesiones.
- El Administrador puede consultar perfiles de otros usuarios y realizar revocaciones administrativas auditadas.
- Encargado y Auxiliar trabajan sobre pedidos visibles en la bandeja de preparación y las asignaciones se validan en los casos de uso.
- Ningún rol operativo puede confirmar su propio reporte de pérdida o daño.
- Los enlaces públicos de cotización no conceden un rol: solo autorizan la solicitud identificada por su token temporal.

## Decisiones de mínimo privilegio

- Los precios de compra, proveedores y decisiones de cotización quedan bajo el Administrador.
- El Encargado puede registrar la evidencia física de recepción, pero no cerrar la recepción.
- El Auxiliar accede al catálogo únicamente mediante las consultas necesarias para preparar un pedido, no mediante el módulo administrativo de Catálogo.
- Las acciones financieras y las exportaciones se reservan al Administrador.

Todo cambio posterior de esta matriz debe modificar conjuntamente permisos del
backend, guards/visibilidad de Angular y pruebas de autorización.
