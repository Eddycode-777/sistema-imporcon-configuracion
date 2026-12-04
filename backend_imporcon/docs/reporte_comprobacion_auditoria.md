# Reporte breve de comprobación del registro de auditoría

Fecha de ejecución: 30 de noviembre de 2026.  
Ambiente: pruebas automatizadas de Django con base de datos temporal; no se usaron
datos empresariales ni producción.

## Resultados solicitados

| N.º | Comprobación | Evidencia ejecutada | Resultado real |
|---:|---|---|---|
| 1 | Registrar operaciones de negocio y localizar actor y objeto | Creación, modificación y desactivación de producto; recepción y rectificación; pérdida y recuperación de inventario; confirmación de venta; registro y anulación de cobro | Correcto. Se localizaron los eventos esperados con tipo, módulo, actor y objeto correspondientes. |
| 2 | Comprobar valores anteriores y posteriores | Cambio de rol por API y cambios auditables de productos/cobros | Correcto. El cambio de rol conservó el identificador anterior y el nuevo; la anulación de cobro registró `activo/anulado` y su motivo. |
| 3 | Provocar una reversión controlada | Evento estricto creado dentro de `transaction.atomic()` seguido de una excepción intencional | Correcto. Después del rollback quedaron 0 eventos de éxito para el objeto de prueba. |
| 4 | Consultar como Encargado o Auxiliar | Solicitudes `GET /api/security/auditoria/` autenticadas con ambos roles | Correcto. Encargado: HTTP 403. Auxiliar: HTTP 403. Administrador: HTTP 200. |
| 5 | Crear, modificar o eliminar eventos por API | Solicitudes POST, PUT, PATCH y DELETE al endpoint de auditoría | Correcto. Los cuatro métodos devolvieron HTTP 405; el endpoint ordinario es de solo lectura. |
| 6 | Ausencia de secretos y duplicados | Datos de prueba con `password` y `codigo_otp`; repetición de una pérdida con la misma clave idempotente | Correcto. Los secretos no fueron persistidos y la repetición conservó exactamente 1 evento. |
| 7 | Filtros, fechas y eventos anteriores | Filtros por módulo, objeto, página y tamaño; rango entre fecha inicial/final; consulta de evento con estructura histórica | Correcto. El rango devolvió solo el evento reciente, el evento antiguo siguió almacenado y los registros anteriores continuaron siendo consultables. |

Los mensajes `Forbidden` y `Method Not Allowed` que aparecen durante las pruebas
son respuestas esperadas de los casos 4 y 5, no errores de la suite.

## Ejecuciones realizadas

Matriz focalizada:

```powershell
python manage.py test `
  apps.security.tests.test_auditoria_ampliada `
  apps.security.tests.test_application.RolServiceTests `
  apps.catalog.tests.test_p1_catalogo.TestProductosYPresentacionesP1.test_auditoria_producto_registra_actor_objeto_y_cambios_sin_duplicar `
  apps.supply.tests.test_recepcion.TestRecepcion.test_finalizacion_y_rectificacion_generan_auditoria_transaccional `
  apps.inventory.tests.test_i2_ajustes.TestAjustesInventarioI2.test_perdida_y_recuperacion_referencian_la_accion_sin_duplicar_movimientos `
  apps.sales.tests.test_ventas_pagos.TestVentasPagos.test_venta_y_cobro_se_auditan_en_la_misma_operacion `
  apps.sales.tests.test_ventas_pagos.TestVentasPagos.test_anular_abono_restaura_saldo_sin_borrarlo `
  --settings=config.settings.dev
```

Resultado: **13 pruebas ejecutadas, 13 satisfactorias, 0 fallas**.

Regresión de los módulos afectados:

```powershell
python manage.py test apps.security apps.catalog apps.inventory apps.supply apps.sales --settings=config.settings.dev
```

Resultado: **334 pruebas ejecutadas; 323 satisfactorias, 11 omitidas previstas y
0 fallas**.

## KPI de registro correcto

Para el KPI se definió “evento registrado correctamente” como:

1. evento presente;
2. tipo, módulo, actor y objeto correctos;
3. resultado coherente;
4. cambios o referencia correctos cuando corresponden; y
5. ausencia de duplicados involuntarios.

La matriz persistente esperaba 11 eventos:

- cambio de rol: 1;
- productos: 3;
- recepción: 2;
- inventario: 2;
- confirmación de venta y cobro: 2;
- anulación de cobro: 1.

Los 11 eventos cumplieron la definición.

```text
Registro correcto de eventos = 11 / 11 × 100 = 100 %
```

Este porcentaje corresponde únicamente a los escenarios automatizados enumerados;
no representa toda acción posible del sistema. La reversión se evaluó por separado:
se esperaban 0 eventos de éxito después del rollback y se encontraron 0.

## Limitaciones comprobadas

- No se evaluó anulación de ventas porque esa operación no existe actualmente.
- La modificación de permisos se comprobó en el servicio interno; no existe una
  ruta de escritura de permisos que deba exponerse solo para realizar la prueba.
- Las restricciones corresponden a la API y a la interfaz. Un administrador con
  acceso directo a PostgreSQL permanece fuera de este control aplicativo.
