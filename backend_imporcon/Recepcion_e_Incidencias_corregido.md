# PROMPT — Sección de Recepción e Incidencias (control de mercadería que llega)

## Regla vigente de cierre definitivo — 13 de octubre de 2026

Esta regla reemplaza cualquier referencia posterior a reabrir y volver a finalizar una recepción:

- Antes de finalizar pueden corregirse el conteo y las incidencias, y retirarse registros erróneos con historial.
- Finalizar exige confirmar que el conteo y las incidencias fueron revisados.
- Una recepción finalizada no se reabre, no admite incidencias nuevas y no permite cambiar el conteo.
- La Administradora puede rectificar una incidencia existente, con motivo e historial, solamente si la línea todavía no generó un ingreso de Inventario. La recepción permanece `finalizada` y P3 vuelve a `en_revision` si ya existía una identificación.
- Si la línea ya ingresó al stock, el error se compensa desde **Inventario → Correcciones**, vinculado al movimiento original.
- Los daños descubiertos después del cierre se registran en **Inventario → Pérdidas y daños**.

## Ajuste simplificado acordado — 8 de octubre de 2026

Este ajuste reemplaza, para la interfaz y el flujo vigente, las reglas más complejas de seguimiento de incidencias descritas más adelante:

- La usuaria ve únicamente `Pendiente` y `Finalizada`. El valor técnico `en_proceso` puede conservarse por compatibilidad, pero se presenta como `Pendiente`.
- Cada daño o faltante identifica un detalle embarcado y registra unidades afectadas, unidades recuperadas, descripción y fotografía opcional. Las unidades no utilizables se calculan como afectadas menos recuperadas.
- No se descuentan ni modifican las filas originales del Excel. Catálogo consulta las pérdidas vigentes para determinar posteriormente la cantidad utilizable.
- No existe seguimiento visible con estados `pendiente`, `resuelto` o `asumido_perdida`. La comunicación comercial continúa fuera del sistema.
- Antes de finalizar se puede editar un registro. Un registro incorrecto se quita de los cálculos sin borrarlo físicamente y queda en auditoría.
- Después de finalizar, la Administradora puede usar `Corregir recepción`, indicar un motivo breve, realizar los cambios y finalizar nuevamente.
- Usuario, fecha y valores anteriores/nuevos se guardan automáticamente. La pantalla muestra solamente un historial resumido.
- El conteo de cajas se mantiene separado. No se solicita el número de cajas afectadas al registrar un producto dañado.

## 1. Contexto y rol

Eres un experto en desarrollo de software implementando la sección de Recepción del módulo de Abastecimiento e Importaciones, para una importadora de artículos de fiesta en Bolivia. Esta sección empieza donde terminan el documento de Pedido y Cotización y el de Importación de Excel: el pedido ya está confirmado y ya existen su contenedor y su recepción en estado `pendiente`.

**Cómo trabaja la empresa en la práctica:**

El contenedor se descarga en otro lugar y la carga llega al galpón en varios camiones. Cada persona que descarga cuenta las cajas que baja, y la dueña anota. Al terminar el último camión, la dueña compara el total de cajas contadas contra el total esperado según el Excel. Solo se abre una caja cuando se ve dañada, mojada o rota. En ese caso aparta el producto, recupera lo que se salva y registra la incidencia. No se revisa el contenido de todas las cajas.

El sistema debe reflejar este proceso real, sin imponer uno más pesado. Esta sección es independiente del pedido: nunca modifica `pedido` ni `linea_pedido`. Reabrir una recepción no reabre el pedido ni permite reimportar el Excel.

## 2. Alcance (breve)

Una recepción por contenedor, con estado propio. Conteo final de cajas por contenedor, comparado contra las cajas esperadas. Registro de incidencias (`dañado` / `faltante`) con foto, cajas afectadas cuando se conozcan, piezas afectadas y piezas recuperadas cuando puedan identificarse. Visualización informativa de las líneas `en_bodega` y `no_entregada`. Indicador calculado de días restantes para la llegada, mientras la recepción esté pendiente. Finalización manual, reapertura autorizada para corregir y nueva finalización. Resolución posterior de incidencias y anulación justificada de registros erróneos, conservando su historial.

## 3. Límites (breve)

- No se registran camiones ni tandas de descarga. Hay un solo conteo vigente por contenedor; sus correcciones quedan en el historial.
- No se exige revisar el contenido de todas las cajas, solo se registran las excepciones. No hay verificación pieza por pieza.
- No se crean ni se modifican productos, precios de Catálogo ni stock desde esta sección. El registro de productos, la actualización de precios y las acciones de ingreso de stock se realizan desde Catálogo, dentro del módulo de Productos, definido en otro documento. Recepción entrega la información necesaria.
- No hay flujo de reclamos ni aprobaciones de incidencias. El seguimiento con el agente es por WeChat, fuera del sistema. Solo se registran el estado de resolución y las notas correspondientes.
- No hay seguimiento de aduana ni estados de tránsito guardados. «En tránsito» es solo un texto calculado.
- No se mueven automáticamente las líneas `en_bodega` / `no_entregada` a otros pedidos.
- Queda pendiente de Catálogo la definición del efecto sobre stock cuando se corrige una recepción cuya mercadería ya fue ingresada. Este documento no establece ajustes, reversos ni nuevos ingresos automáticos por reabrir o volver a finalizar.

## 4. Flujo

### 4.1 Nacimiento de la recepción

Se crea automáticamente, con estado `pendiente`, al crearse el contenedor durante la confirmación de la importación del Excel. Existe exactamente una recepción por contenedor. Reabrirla no crea otra recepción.

### 4.2 Pantalla de recepción

Muestra, para el contenedor:

- Datos del contenedor: código, buque, puertos, fechas de partida y llegada estimada (solo lectura en esta sección).
- Indicador de tiempo, mientras la recepción esté `pendiente`:
  - Si hay fecha estimada de llegada futura: «En tránsito · faltan N días».
  - Si la fecha es hoy: «Llegada estimada hoy».
  - Si la fecha ya pasó: «En tránsito · atrasado N días».
  - Si no hay fecha estimada: «Sin fecha estimada de llegada».
- Cajas esperadas (calculado, ver 4.3), cajas contadas y diferencia.
- Lista de incidencias, distinguiendo las vigentes de las anuladas y señalando los datos pendientes de identificar.
- Bloque informativo aparte con las líneas `en_bodega` y `no_entregada`.
- Acciones de finalizar o reabrir, según estado y permisos, e historial de correcciones.

El indicador de tiempo se calcula al vuelo al cargar la pantalla. No se guarda ningún campo ni estado por esto.

### 4.3 Cajas esperadas (cálculo al vuelo, nunca guardado)

Las líneas `en_bodega` y `no_entregada` nunca cuentan, porque no vienen físicamente en este contenedor. Solo cuentan los detalles definitivos del Excel con `es_detalle_excel = true` y `estado_cumplimiento = embarcada`, según el modelo del documento de Importación de Excel. Las solicitudes originales no se suman otra vez.

El cálculo es:

`cajas_esperadas = suma de cartones propios de detalles embarcados sin grupo + suma de cartones de cada grupo asociado a detalles embarcados`.

Varios productos pueden compartir un mismo cartón físico (`grupo_carton`, creado en la importación). Cada grupo se cuenta una sola vez, nunca una vez por producto. La suma de grupos se obtiene desde `grupo_carton`, seleccionando cada grupo una sola vez por su relación con los detalles embarcados. No se deben duplicar sus filas mediante un JOIN ni usar `SUM(DISTINCT cartones)`, porque dos grupos distintos pueden tener la misma cantidad de cajas y ambos deben contar.

En `linea_pedido`, los detalles con cartón propio conservan `cartones` y `cbm_total`. Los que comparten cartón dejan esos campos en nulo cuando el dato vive en `grupo_carton`.

Si falta un dato de cartones necesario, el total esperado se muestra como incompleto. Un dato desconocido no se convierte en cero y no se presenta una diferencia definitiva hasta disponer de un total esperado completo.

### 4.4 Cambios de estado de la recepción

| Estado actual | Acción | Estado resultante |
|---|---|---|
| `pendiente` | Registrar el primer conteo o incidencia | `en_proceso` |
| `en_proceso` | «Finalizar recepción», por la Administradora | `finalizada` |
| `finalizada` | «Reabrir recepción», por la Administradora, con motivo | `en_proceso` |

- `pendiente`: creada, todavía sin ningún dato registrado.
- `en_proceso`: se están registrando datos o se reabrió para corregirlos.
- `finalizada`: la Administradora ejecutó la finalización manual.

Después de reabrir, es obligatorio ejecutar nuevamente «Finalizar recepción» para volver a `finalizada`. No hay finalización automática por guardar una corrección.

### 4.5 Conteo final de cajas

Es un único campo por contenedor (`cajas_contadas`), que la dueña o el Encargado autorizado anota al terminar de contar. Es un entero mayor o igual a cero; nulo significa que todavía no fue registrado.

Es editable mientras la recepción no esté `finalizada`. Para corregirlo después de finalizar, la Administradora debe reabrir la recepción. La corrección conserva valor anterior, valor nuevo, responsable, fecha y motivo.

La diferencia se calcula al vuelo cuando ambos datos están disponibles: `cajas_contadas - cajas_esperadas`.

- Si es negativa, se muestra una advertencia visible: faltan cajas.
- Si es positiva, también se advierte: sobran cajas.
- Las diferencias no bloquean por sí solas la finalización.

Una caja dañada cuenta como caja recibida, porque llegó. La incidencia trata sobre su contenido, no resta la caja del conteo. El registro de incidencias tampoco cambia automáticamente `cajas_contadas`.

### 4.6 Registro de incidencias

Se registra por excepción, cuando una caja se ve mal o cuando el conteo revela un faltante.

**Campos que captura la persona autorizada:** tipo (`dañado` o `faltante`), línea de producto afectada (opcional), cajas afectadas (si se conocen), piezas afectadas y recuperadas (si se conocen), foto de evidencia y nota.

**Cantidades conocidas y datos pendientes:**

- Se permite registrar, por ejemplo, una caja faltante con `cajas_afectadas = 1`, sin vincular un producto ni inventar cuántas piezas contenía. `linea_pedido_id` y `piezas_afectadas` quedan nulos hasta identificarlos.
- Los datos desconocidos se muestran como pendientes; nunca se interpretan como cero. No se deduce el número de piezas a partir del número de cajas mientras no exista una identificación y conversión válida definida por Catálogo.
- `piezas_perdidas` se calcula al vuelo como `piezas_afectadas - piezas_recuperadas` solo cuando ambos valores se conocen. No se guarda. Si falta alguno, la pérdida en piezas queda pendiente de determinar.
- Las cantidades conocidas no pueden ser negativas. `piezas_recuperadas` no puede ser mayor que `piezas_afectadas` cuando ambas están informadas.
- En incidencias de tipo `faltante`, `piezas_recuperadas = 0` por definición del faltante registrado. Esto no convierte una cantidad desconocida de piezas afectadas en cero: si `piezas_afectadas` es nulo, `piezas_perdidas` sigue siendo desconocido.
- El vínculo con una línea es opcional: con el conteo agregado puede saberse que falta una caja sin conocer su producto. Si se vincula, debe ser un detalle del Excel perteneciente al pedido de este contenedor, con `es_detalle_excel = true` y `estado_cumplimiento = embarcada`.
- No se permiten incidencias sobre líneas `en_bodega` / `no_entregada` ni sobre las solicitudes originales en lugar de sus detalles.
- Al identificar posteriormente el contenido de un faltante, se completa o corrige su registro, conservando el historial; no se vuelve a contabilizar el mismo hecho como otra pérdida adicional.

**Estado de resolución:**

`pendiente` / `resuelto` / `asumido_perdida`.

No hay flujo de aprobaciones de incidencias. El estado indica cómo se atendió el problema; no elimina el hecho registrado ni modifica por sí mismo sus cantidades. Marcar `resuelto` no equivale a recuperar físicamente las piezas ni a anular la incidencia.

**Incidencias registradas por error:**

Nunca se borran. Se utiliza la acción **«Anular incidencia»**, con justificación obligatoria. La incidencia queda con `estado_registro = anulada`, conservando sus datos, responsable, fecha, motivo e historial.

Las incidencias anuladas se excluyen del cálculo de pérdidas y del conteo de incidencias pendientes vigentes. Se mantienen visibles en el historial. `estado_registro` es independiente de `estado_resolucion`; no se usa `resuelto` para ocultar un error de registro.

Como anular cambia las pérdidas computadas, si la recepción está finalizada debe reabrirse antes de anular. Lo mismo se aplica a cambiar cantidades, tipo o línea vinculada, o a registrar una incidencia nueva.

### 4.7 Finalizar, reabrir y volver a finalizar la recepción

**Condiciones para finalizar:**

- Es obligatorio haber registrado `cajas_contadas`. Sin ese dato, el botón está deshabilitado. Un conteo explícito de cero es válido; no equivale a un campo vacío.
- Las incidencias vigentes con resolución `pendiente` no bloquean la finalización. Se muestra una advertencia con su número, porque un reclamo al agente puede tardar semanas y no debe frenar el resto del proceso.
- Si hay incidencias con producto o cantidades desconocidos, se advierte también que existen datos pendientes y que las pérdidas todavía no están completamente determinadas.
- Se muestran las diferencias o datos incompletos del conteo esperado, cuando existan.
- Se pide confirmación explícita a la Administradora.

**Al finalizar:**

- Se establece `estado = finalizada` y se guardan `fecha_finalizacion` y `usuario_finalizacion_id`.
- Se bloquean el conteo, el registro de incidencias nuevas y las modificaciones que cambien cantidades o su atribución. Para corregirlos se requiere «Reabrir recepción».
- Se permite actualizar `estado_resolucion` y `nota` de las incidencias vigentes sin reabrir, siempre que no cambien sus cantidades, tipo, línea vinculada ni su condición de vigente/anulada. La actualización conserva responsable, fecha e historial.

**Acción «Reabrir recepción»:**

- Disponible exclusivamente para la Administradora cuando la recepción está `finalizada`.
- Exige un motivo y confirmación explícita.
- Registra responsable, fecha y motivo, conservando la finalización anterior en el historial.
- Cambia el estado a `en_proceso` y deja vacíos los campos de finalización vigente. Los datos anteriores no se pierden: quedan en el historial.
- Permite corregir conteos y registrar, corregir o anular incidencias conforme a los permisos de edición de una recepción en proceso.
- Cada corrección conserva su responsable, fecha, motivo y valores anteriores y nuevos. El motivo general de reapertura no sustituye el detalle de lo corregido.
- Requiere nuevamente la acción «Finalizar recepción», con las mismas validaciones y advertencias. La nueva finalización también queda registrada; no reemplaza el historial de las anteriores.

**Información para Catálogo:**

La recepción expone, en solo lectura, su estado y, por detalle embarcado, la cantidad esperada con su unidad informada y las piezas perdidas conocidas, calculadas desde incidencias vigentes vinculadas. Si hay cantidades desconocidas, se informa que el resultado es parcial; no se presenta la suma conocida como pérdida total definitiva. Las incidencias sin producto identificado se exponen aparte como pendientes de asignación.

La cantidad esperada procede del detalle definitivo del Excel, no de `cantidad_pedida` de la solicitud original. No se restan piezas de cantidades expresadas en otra unidad sin una conversión definida por Catálogo.

El registro de productos, la actualización de precios y las acciones de ingreso de stock se realizan desde Catálogo. Se mantiene la condición de que los nuevos ingresos requieren una recepción `finalizada`; las reglas para tratar las incidencias y los datos pendientes se definen en ese módulo.

**Dependencia pendiente:** Catálogo debe definir el efecto de corregir conteos, cantidades o incidencias cuando ya se ingresó mercadería al stock. Reabrir o volver a finalizar no autoriza a repetir un ingreso ni establece por sí mismo un ajuste de existencias. La integración de ese escenario queda pendiente hasta definir el procedimiento correspondiente.

### 4.8 Bloque informativo (en bodega / no entregados)

Se muestra en un bloque aparte, etiquetado **«Informativo: no vienen en este contenedor»**. Muestra código de ítem, descripción, cantidad y estado. No participa del conteo de cajas, no admite incidencias y no tiene acciones.

Se muestran los detalles definitivos `en_bodega` y `no_entregada`. Las solicitudes sin respuesta marcadas expresamente `no_entregada` durante la importación también pueden consultarse aquí, identificadas como solicitudes sin respuesta, con su cantidad pedida y sin inventar un código de ítem. No se duplican solicitudes y detalles de una misma entrega.

### 4.9 Permisos y auditoría

Toda validación de permisos se hace en backend. Se reutiliza la estructura de roles del Módulo de Seguridad. La dueña utiliza el rol Administrador existente (Administradora en la descripción de este flujo); no se crea un rol adicional.

| Acción | Administradora (dueña) | Encargado |
|---|---|---|
| Consultar recepción, conteos e incidencias | Sí | Sí |
| Registrar y corregir conteos e incidencias mientras no esté finalizada | Sí | Sí |
| Anular una incidencia errónea, con justificación, mientras no esté finalizada | Sí | Sí |
| Actualizar resolución y nota sin cambiar cantidades ni atribución, incluso después de finalizar | Sí | Sí |
| Finalizar o volver a finalizar la recepción | Sí | No |
| Reabrir una recepción finalizada | Sí | No |

La Administradora puede registrar y revisar personalmente los conteos e incidencias; no depende de que el Encargado los registre primero.

El Encargado nunca ve precios ni costos en esta sección, tampoco en las respuestas de la API que consume: solo información operativa y cantidades.

Todo registro, modificación de conteo o incidencia, cambio de resolución, anulación, finalización y reapertura conserva usuario y fecha. Las correcciones, reaperturas y anulaciones exigen motivo. El historial conserva los cambios sin sobrescribir silenciosamente los valores anteriores.

## 5. Modelo de datos

### `recepcion_contenedor`

| Campo | Tipo | Nota |
|---|---|---|
| id | PK | |
| contenedor_id | FK → contenedor, único | Relación 1:1. |
| estado | enum | `pendiente` / `en_proceso` / `finalizada`. |
| cajas_contadas | entero, opcional | Único conteo vigente por contenedor, mayor o igual a cero. Editable si no está finalizada; para corregir después de finalizar se requiere reapertura. |
| fecha_creacion | fecha y hora | Igual a la creación del contenedor. |
| fecha_finalizacion | fecha y hora, opcional | Finalización vigente. Se vacía al reabrir, conservando la anterior en el historial. |
| usuario_finalizacion_id | FK → usuario, opcional | Responsable de la finalización vigente. Se vacía al reabrir, conservando el anterior en el historial. |

### `incidencia_recepcion`

| Campo | Tipo | Nota |
|---|---|---|
| id | PK | |
| recepcion_contenedor_id | FK → recepcion_contenedor | |
| linea_pedido_id | FK → linea_pedido, opcional | Debe ser un detalle embarcado del Excel del mismo pedido, no una solicitud original. Nulo cuando aún no se identifica el producto afectado. |
| tipo | enum | `dañado` / `faltante`. |
| cajas_afectadas | entero, opcional | Mayor que cero cuando se informa. Permite registrar cajas afectadas sin conocer sus productos o piezas; no modifica el conteo del contenedor. |
| piezas_afectadas | numérico, opcional | Nulo si se desconoce; nunca se completa con cero para representar un dato pendiente. |
| piezas_recuperadas | numérico, opcional | Cero en faltantes; en daños puede quedar nulo si se desconoce. No puede superar las afectadas cuando ambas son conocidas. |
| foto_evidencia | archivo/url, opcional | |
| nota | texto, opcional | |
| estado_resolucion | enum | `pendiente` / `resuelto` / `asumido_perdida`. |
| estado_registro | enum, default vigente | `vigente` / `anulada`; separado del estado de resolución. |
| motivo_anulacion | texto, opcional | Obligatorio al anular. |
| usuario_anulacion_id | FK → usuario, opcional | Obligatorio al anular. |
| fecha_anulacion | fecha y hora, opcional | Obligatoria al anular. |
| usuario_id | FK → usuario | Quién la registró. |
| fecha_registro | fecha y hora | |

### `historial_recepcion`

Registro de auditoría para conservar las reaperturas, finalizaciones y modificaciones requeridas por este flujo.

| Campo | Tipo | Nota |
|---|---|---|
| id | PK | |
| recepcion_contenedor_id | FK → recepcion_contenedor | |
| incidencia_recepcion_id | FK → incidencia_recepcion, opcional | Si la acción corresponde a una incidencia. |
| accion | enum | `registro_conteo` / `correccion_conteo` / `registro_incidencia` / `correccion_incidencia` / `actualizacion_resolucion_nota` / `anulacion_incidencia` / `finalizacion` / `reapertura`. |
| valores_anteriores | JSON, opcional | Datos previos relevantes, incluidas las fechas y responsables de finalizaciones anteriores cuando se reabre. |
| valores_nuevos | JSON, opcional | Datos resultantes de la acción. |
| motivo | texto, opcional | Obligatorio en correcciones, reaperturas y anulaciones. |
| usuario_id | FK → usuario | Responsable de la acción. |
| fecha | fecha y hora | |

El historial no se edita ni se elimina desde este flujo. Cada modificación y su registro de auditoría se guardan juntos; si falla uno, no se aplica parcialmente el otro.

### Datos que no se guardan (siempre calculados al vuelo)

- Cajas esperadas y diferencia de cajas, indicando cuando el cálculo está incompleto.
- Piezas perdidas de cada incidencia y suma de pérdidas conocidas por línea, excluyendo incidencias anuladas e indicando si existen datos pendientes.
- Días restantes de llegada.

### Tablas de otros documentos que esta sección consulta, sin modificarlas

`contenedor`, `pedido`, `linea_pedido`, `grupo_carton`, definidos en los documentos anteriores del módulo.

Esta sección reemplaza a las antiguas `recepcion_mercaderia` y `cajas_recibidas_acumulado` de los primeros documentos. Las tablas de estados de tránsito o aduana no existen en este módulo.

## 6. Reglas transversales

- Ningún total ni diferencia derivable se guarda como campo fijo. El historial conserva los valores registrados que fueron corregidos y los eventos ocurridos.
- Esta sección nunca escribe sobre `pedido` ni `linea_pedido`, ni modifica productos, precios o stock.
- Nada se borra: una incidencia errónea se anula con justificación e historial. `Resuelto` no equivale a `anulado` y no elimina pérdidas del cálculo.
- Los datos desconocidos permanecen pendientes. Un total parcial no se presenta como completo ni un nulo se interpreta como cero.
- Toda validación de permisos y de estado se hace en backend.
- La recepción finalizada permite cambios de resolución y nota sin modificar cantidades o su atribución. Las demás correcciones requieren reapertura por la Administradora y una nueva finalización.
- Los estados cambian por las acciones descritas, salvo `pendiente → en_proceso`, que ocurre automáticamente con el primer registro de datos.
- Finalizar con incidencias pendientes está permitido, mostrando advertencias. La finalización no significa que todas las incidencias estén resueltas ni que todas las pérdidas estén cuantificadas.
- La integración con Catálogo debe definir cómo tratar las correcciones posteriores a un ingreso de stock. Este prompt no resuelve ni ejecuta automáticamente ese efecto.
