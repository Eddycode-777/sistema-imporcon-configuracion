# PROMPT — Importación de Excel (Packing List + Invoice) al confirmar el Pedido

## 1. Contexto y rol

Eres un experto en desarrollo de software implementando la función de importación de Excel dentro del módulo de Abastecimiento e Importaciones de un sistema para una importadora de artículos de fiesta en Bolivia. Este proceso ocurre cuando el agente de compra en China manda el archivo Excel (Packing List + Invoice) al tener el contenedor listo para cargar. Solo al confirmar expresamente la importación revisada, el pedido pasa de `en_gestion_con_agente` a `confirmado` — un estado final del pedido, sin vuelta atrás. Este documento asume ya conocido el modelo de `pedido` / `linea_pedido` definido previamente (documento de flujo de Pedido y Cotización).

## 2. Alcance (breve)

Leer un único archivo Excel con varias pestañas: una lista interna con precios en RMB (ej. «2026-G1»), Packing List, Invoice, y una o más pestañas de estado (ej. «queda en bodega», «NO ENTREGA»). Clasificar las pestañas por estructura de columnas, no por nombre literal. Extraer datos del encabezado (una sola vez, primera aparición) y de cada línea de producto. Tolerar filas incompletas y estructuras reales del archivo (grupos de cartones compartidos, códigos repetidos) sin romper el proceso. Conciliar mediante revisión manual con sugerencias, conservando cada detalle por separado. Mostrar una pantalla de comparación antes de aplicar cualquier cambio permanente. Al confirmar, completar el pedido, crear el contenedor y su recepción pendiente, y dejar el pedido en estado terminal.

## 3. Límites (breve)

- No se extraen fotografías, descripción en inglés, columna «Deposit», ni datos del consignatario (son fijos de la empresa, no del pedido).
- No se crea proveedor automáticamente. `Shop N°` solo se vincula cuando coincide inequívocamente con un proveedor existente; en otro caso, se conserva como texto de referencia, sin generar una entidad nueva.
- No se extrae peso (bruto ni neto) — no alimenta ningún cálculo del sistema hoy.
- No se confía en ningún total del archivo (subtotales, totales generales): se recalcula desde los detalles conciliados, contando una sola vez los datos complementarios de Packing List e Invoice y los grupos de cartones compartidos. Un dato faltante no se interpreta como cero.
- Quedan fuera del alcance pagos, anticipos, saldos, gastos, aranceles, tipo de cambio, prorrateo de gastos y costo nacionalizado. Se mantienen los precios negociados en RMB y FOB en USD como datos del pedido.
- No se automatiza ningún seguimiento posterior del contenedor (eso vive en otra sección, fuera de este documento).
- No hay reimportación una vez que el pedido pasó a `confirmado` — es un estado terminal, sin excepciones para este proceso.
- La identificación definitiva de productos y la definición de unidades, empaques y conversiones se resuelven desde Catálogo. La vinculación con una solicitud no sustituye esa identificación.

## 4. Flujo

### 4.1 Disponibilidad del botón

«Importar Excel» solo está disponible cuando `pedido.estado = en_gestion_con_agente`. La condición se valida también en backend al confirmar la importación.

### 4.2 Selección de archivo y clasificación de pestañas

La dueña sube el archivo `.xlsx`. En este análisis inicial no se modifican datos definitivos del pedido. Las filas que se procesen después pueden conservarse en el staging temporal descrito en la sección 5.

El sistema clasifica cada pestaña por la firma de sus columnas (no por su nombre):

- Trae `Unit Price RMB` sin columna de precio en USD → cotización interna (RMB).
- Trae `CTNS`, `CBM`, `G.W.` sin precio en USD → Packing List. La columna de peso solo ayuda a reconocer la estructura; no se extraen sus valores.
- Mismos campos que Packing List, más `Price (FOB US$)` → Invoice.
- Estructura igual a la cotización interna, pero es una pestaña adicional (no la principal) → pestaña de estado; su categoría (`en_bodega` / `no_entregada`) se determina comparando el nombre de la pestaña (normalizado: minúsculas, sin tildes, sin espacios extra) contra un conjunto de alias mantenible para cada categoría.
- Toda pestaña que no calce con una firma reconocida o cuya categoría sea ambigua se marca como ambigua. Se le pregunta explícitamente a la dueña si se incluye como parte de este pedido o se ignora — nunca se asume nada por defecto. Si se incluye, debe quedar definida su categoría antes de procesarla. El botón para continuar solo se habilita cuando toda pestaña ambigua tiene una decisión tomada.

### 4.3 Extracción del encabezado (una sola vez por archivo)

Los siguientes datos aparecen repetidos varias veces en el archivo por paginación (una vez por cada bloque de páginas de detalle). Se toma siempre la primera aparición, ignorando las repeticiones:

- Código de contenedor + número de sello (vienen juntos, separados por «/»). El texto puede traer 2 o 3 partes separadas por «/»: contenedor, precinto, y opcionalmente tipo de contenedor (ej. «40HQ»). Si aparece la tercera parte, se guarda como dato adicional; si no aparece, no es un error.
- Buque/viaje.
- Puerto de carga (origen).
- Puerto de descarga (destino).
- Número de Invoice (usado para trazabilidad; no se permite reimportar tras `confirmado`, pero sigue siendo un dato útil de referencia del pedido).

Se extraen solo de las pestañas de Packing List o Invoice (nunca de la cotización interna, que no trae este bloque con formato reconocible).

Fecha de partida y fecha estimada de llegada: se buscan en el encabezado con las etiquetas habituales (`ETD`, `ETA`, fecha de embarque, fecha estimada de llegada). Si el archivo no las trae con un formato de fecha reconocible (puede venir mezclado con el número de factura como texto libre, ej. «Jan 2026» dentro del campo de Invoice — eso no se interpreta como fecha), el campo queda vacío y la dueña lo completa manualmente después en el contenedor. Nunca se infiere una fecha a partir de texto ambiguo.

### 4.4 Extracción por línea de producto

Por cada fila válida de las pestañas ya clasificadas (cotización interna, Packing List, Invoice y las de estado):

**Qué hace que una fila sea válida (no ruido):**

Se reconoce como línea de producto solo si el código de ítem tiene un formato reconocible (contiene un guion, con la parte antes del guion numérica, ej. «1848-1»). Cualquier otra fila (encabezados repetidos por salto de página, filas de «Total» / «SubTotal», bloques de datos de contenedor) se descarta sin generar advertencia — es ruido esperado del formato de impresión, no un error.

Nunca se inventa un código de ítem para una fila sin código. En el formato previsto, los productos reales traen su propio código escrito en cada fila; una fila sin código o sin formato reconocible se descarta, y nunca hereda el código de la fila anterior.

**Códigos repetidos e identificación:**

`codigo_item_excel` es una referencia del proveedor para ese pedido; no es un identificador permanente ni necesariamente único del producto. Un mismo código repetido no demuestra que todas sus filas representen el mismo producto.

Cada fila de detalle se conserva por separado, aunque repita código y estado. No se permite sumar o fusionar filas por compartir esos valores. Una suma para comparar cantidades no elimina ni combina los registros individuales.

El código de barras puede servir como medio de identificación estable cuando esté disponible y corresponda al producto o presentación. No se presupone que el Excel incluya esa columna: puede proceder del Catálogo o de una identificación posterior. Nunca se sustituye por el código de ítem del proveedor ni se inventa a partir de él.

**Cartones compartidos entre varios productos:**

El archivo real puede traer varios códigos de producto distintos en filas consecutivas, donde las columnas de cartones y CBM están vacías en todas menos en la primera fila del grupo — porque esos productos van físicamente empacados juntos y ese dato pertenece al grupo, no a cada producto individual.

Esto se detecta leyendo los rangos de celdas combinadas de la hoja de cálculo directamente, no infiriendo por celdas vacías. El archivo Excel guarda explícitamente qué celdas están fusionadas y cuál rango de filas cubre cada fusión. Los rangos combinados en las columnas de cartones y CBM permiten identificar las filas del grupo; si los rangos son incompatibles, se marca para revisión en lugar de asumir una agrupación.

Dentro de un grupo compartido, los cartones y el CBM se cuentan una sola vez por grupo. La cantidad y el precio son individuales por línea: nunca se heredan desde la fila anterior por celdas vacías.

Los datos compartidos se guardan en `grupo_carton`; en las líneas vinculadas, `cartones` y `cbm_total` quedan nulos cuando sus valores pertenecen al grupo. Si una línea tiene datos propios, se guardan en esa línea.

Al calcular el total de CBM del contenedor se incluyen solo los detalles embarcados, sumando cada grupo compartido una sola vez. Si Packing List e Invoice describen el mismo grupo, sus datos complementarios no crean dos grupos físicos ni duplican su volumen.

**Estado de cumplimiento:**

Se determina por la pestaña de origen: `embarcada` si viene de Packing List / Invoice, `en_bodega` o `no_entregada` según la pestaña de estado correspondiente. Nunca se obtiene de una columna de estado dentro de la fila, porque esa columna no existe en el formato previsto.

La cotización interna aporta información comercial; por sí sola no demuestra que una línea esté embarcada. Sus filas se relacionan con los detalles de destino mediante revisión. Una fila que solo aparece allí queda pendiente de definir su destino, sin crear automáticamente una línea embarcada.

Un mismo código puede repartirse entre distintos estados. Esas filas permanecen independientes, cada una con su cantidad y estado, sin asumir por el código que representan necesariamente el mismo producto.

**Conciliación de datos entre pestañas:**

Packing List e Invoice aportan datos complementarios de los detalles embarcados. Relacionar sus filas significa completar un mismo detalle, no sumar ambas cantidades ni crear dos líneas por la misma mercadería.

La relación se revisa manualmente, con sugerencias cuando exista una candidata inequívoca según los datos disponibles y comparables. El código de ítem por sí solo nunca confirma la relación. Se conservan las referencias a todas las filas fuente utilizadas.

Si existen varias filas candidatas, diferencias o datos insuficientes, no se aplica una unión automática; la dueña debe decidir la correspondencia antes de confirmar. Las filas repetidas dentro de una misma pestaña permanecen como detalles separados.

**Precio en RMB:**

Se extrae de la cotización interna o de la pestaña de estado que lo contenga, después de revisar su correspondencia con el detalle.

Si la solicitud ya tenía un precio en RMB cargado desde la cotización previa o el registro manual al pasar a gestión con el agente, el Excel no sobrescribe ese valor: sirve para validación cruzada. El precio previo solo se utiliza en el detalle cuando corresponde al mismo producto y unidad de precio; relacionar una solicitud genérica con varios productos no autoriza a copiar su precio indiscriminadamente.

Si el detalle no tenía un precio previo aplicable, puede tomar el del Excel conciliado. Las diferencias se muestran para revisión, conservando el precio negociado anterior en la solicitud y su historial.

**Precio FOB en USD:**

Se extrae de Invoice y se incorpora al detalle después de aceptar su correspondencia con Packing List. No se cruza automáticamente solo por código de ítem. Es un dato nuevo del detalle importado; si falta, queda nulo y se señala para revisión cuando corresponda.

**Proveedor:**

Si `Shop N°` coincide inequívocamente con un único proveedor existente, se vincula ese proveedor. Si no hay coincidencia o existen varias candidatas, se conserva el texto tal como vino en `proveedor_texto`, sin crear proveedores ni escoger uno arbitrariamente. La creación de proveedores sigue siendo exclusivamente manual.

### 4.5 Conciliación manual contra la lista formal

Primero se establece qué filas de las distintas pestañas describen un mismo detalle importado. Después, la usuaria compara esos detalles con la lista formal impresa y marca manualmente cada grupo como `conciliada` o `no_conciliada`. Mientras no tome una decisión permanece `pendiente` y no se permite confirmar.

La conciliación es una constancia de revisión, no una correspondencia fila por fila. Por ello no se crea una relación entre una línea planificada y una línea importada, ni se generan sugerencias automáticas. Ambas listas pertenecen al mismo pedido y se conservan de forma independiente:

```text
PEDIDO
 ├── LÍNEAS PLANIFICADAS
 └── LÍNEAS IMPORTADAS DEL EXCEL
       └── Estado de conciliación manual
```

Antes de aplicar el Excel se conserva en `cantidad_pedida` la cantidad vigente de cada línea planificada activa, incluidos los aumentos aprobados. Los detalles importados guardan su propia cantidad y no copian `cantidad_pedida`. `es_detalle_excel` distingue ambos conjuntos.

Una línea `no_conciliada` puede importarse para no perder información recibida del agente, pero queda marcada con `requiere_revision` y un motivo. La identificación definitiva con productos y presentaciones se realiza posteriormente en Catálogo y no forma parte de esta conciliación.

### 4.6 Pantalla de comparación (antes de aplicar)

Se muestra siempre antes de escribir cualquier cambio definitivo. Presenta los detalles leídos del archivo, separados según destino final: **En contenedor (`embarcada`), En bodega en China y No entregados**. La lista planificada puede descargarse e imprimirse para realizar la comparación manual.

Para cada detalle se muestra su procedencia, los datos complementarios agrupados y el selector de conciliación manual. No se solicita elegir una línea planificada correspondiente.

Cada fila puede quedar marcada para revisión si:

- Falta algún dato necesario según su destino: por ejemplo, cantidad; o cartones, CBM o precio FOB para un detalle embarcado cuando correspondan. No se exige información de embarque a una línea que no fue entregada.
- Fue marcada como `no_conciliada` con la lista formal.
- Hay diferencias de cantidades, precios o datos de origen.
- No puede comprobarse la compatibilidad de unidades o la identificación del producto queda pendiente de Catálogo.

La dueña puede revisar los valores antes de confirmar o desmarcar una fila para dejarla fuera de esta importación. Excluir una fuente complementaria no debe generar por sí mismo otro detalle incoherente.

Las ambigüedades entre documentos y el estado manual de cada detalle deben quedar resueltos explícitamente. Los detalles no conciliados conservan `requiere_revision` y `motivo_revision`. Nada se aplica sin pulsar el botón de confirmación explícita.

### 4.7 Al confirmar la importación

- Se comprueba nuevamente que el pedido está en `en_gestion_con_agente` y que lo revisado sigue correspondiendo a sus cantidades y cotizaciones vigentes. Si hubo cambios durante la revisión, se actualiza la comparación antes de confirmar.
- Se conserva `cantidad_pedida` en las líneas planificadas y se guardan los detalles importados con su estado de conciliación, cantidades, precios, estado de cumplimiento, proveedor cuando corresponda y procedencia. Las líneas planificadas no se suman como mercadería junto a los detalles importados.
- Se crean los grupos de cartones compartidos. Los datos propios se guardan en cada detalle y los compartidos en su grupo; no se duplican en ambos niveles.
- Se crea el contenedor con los datos de encabezado extraídos: código, precinto, tipo si vino, buque, puertos y fechas de partida/llegada si el archivo las trajo.
- Se crea su `recepcion_contenedor` en estado `pendiente`, según el modelo del documento de Recepción e Incidencias.
- `pedido.estado` pasa a `confirmado` y se registra `fecha_excel_confirmado`. Desde este momento se bloquean la edición directa del pedido y las modificaciones de sus datos comerciales mediante este proceso; no hay ventana de corrección ni reimportación del Excel. Las operaciones posteriores de Catálogo y Recepción se rigen por sus respectivos documentos.
- La confirmación del pedido, los detalles, los grupos, el contenedor y la recepción pendiente se guardan en una sola transacción. Si falla una parte, no se confirma parcialmente. Repetir la petición no debe crear duplicados.
- Solo después de conservar los datos definitivos y su procedencia se eliminan las filas del staging de esa sesión. Si falla la confirmación, la sesión se conserva para corregir el problema.

## 5. Modelo de datos

### `contenedor`

| Campo | Tipo | Nota |
|---|---|---|
| id | PK | |
| pedido_id | FK → pedido | Relación 1:1. |
| codigo_contenedor | texto | |
| numero_sello | texto | |
| tipo_contenedor | texto, opcional | Ej. «40HQ», solo si el archivo lo trajo. |
| buque | texto | |
| puerto_origen | texto | |
| puerto_destino | texto | |
| numero_invoice | texto, opcional | Referencia. |
| fecha_partida | fecha, opcional | Vacío si el archivo no la trae; puede completarse manualmente después. |
| fecha_estimada_llegada | fecha, opcional | Vacío si el archivo no la trae; puede completarse manualmente después. |
| fecha_creacion | fecha | Momento de la importación confirmada. |

### `grupo_carton` (resuelve el caso de cartones compartidos)

| Campo | Tipo | Nota |
|---|---|---|
| id | PK | |
| pedido_id | FK → pedido | |
| cartones | numérico, opcional si falta | Valor único del grupo, nunca multiplicado. |
| cbm_total | numérico, opcional si falta | Valor único del grupo. |
| pestaña_origen | texto | Referencia principal del grupo; las demás fuentes se conservan mediante los detalles asociados. |

No se guardan pesos. Los datos faltantes quedan nulos y generan revisión cuando corresponda; no se convierten en cero. Las copias del mismo grupo en Packing List e Invoice deben relacionarse con un único grupo definitivo después de su conciliación.

### `linea_pedido` (campos relevantes, extendiendo la tabla ya definida)

| Campo | Tipo | Nota |
|---|---|---|
| es_detalle_excel | booleano, default false | `false` para la línea solicitada; `true` para cada detalle definitivo conciliado del Excel. |
| estado_conciliacion | enum, opcional | Nulo en líneas planificadas. En una línea importada conserva `conciliada` o `no_conciliada`; `pendiente` solo existe durante la revisión temporal. |
| cantidad | numérico, opcional solo para detalles incompletos en revisión | En la solicitud, cantidad vigente previa al Excel; en el detalle, cantidad informada para su estado. No se suman ambos niveles. |
| cantidad_pedida | numérico, opcional | Se fija en la línea planificada al confirmar la importación, incluidos los aumentos aprobados. Es nulo en los detalles importados. |
| unidad_texto | texto, opcional | Unidad informada para la cantidad, cuando esté disponible. Conserva el contexto del cuadre sin definir conversiones; su normalización queda para Catálogo. |
| producto_id | FK → producto, opcional | Identificación definitiva desde Catálogo. No se hereda automáticamente por vincular una solicitud genérica. |
| grupo_carton_id | FK → grupo_carton, opcional | Nulo si el detalle tiene datos propios; con valor si pertenece a un grupo compartido. |
| cartones | numérico, opcional | Nulo cuando el dato corresponde al grupo. |
| cbm_total | numérico, opcional | Nulo cuando el dato corresponde al grupo. |
| codigo_item_excel | texto, opcional | Referencia del proveedor para ese pedido; puede repetirse y no identifica permanentemente un producto. |
| precio_fob_usd | numérico, opcional | Dato de Invoice aplicado al detalle conciliado; nulo si no se dispone de él. |
| precio_unitario_rmb | numérico, opcional | Se respeta el precio negociado previo cuando sea aplicable al mismo producto y unidad; si no existe uno aplicable, se usa el Excel conciliado. |
| estado_cumplimiento | enum, opcional | `embarcada` / `en_bodega` / `no_entregada` en detalles; también permite marcar una solicitud sin respuesta como `no_entregada` por decisión explícita. No se asigna un único estado a una solicitud con detalles de distintos estados. |
| proveedor_id | FK → proveedor, opcional | Solo si la coincidencia es inequívoca con un proveedor existente. |
| proveedor_texto | texto, opcional | `Shop N°` tal como vino si no hubo vinculación inequívoca. |
| requiere_revision | booleano | |
| motivo_revision | texto, opcional | Obligatorio cuando `requiere_revision` es `true`. |

Las líneas planificadas conservan sus cotizaciones y su historial. Los detalles finales conservan su origen sin borrar ni sobrescribir la planificación. El indicador `es_detalle_excel` distingue ambos conjuntos y `estado_conciliacion` registra la revisión manual, sin relacionarlos entre sí. Los informes de mercadería y la recepción usan los detalles importados, no la suma de ambos conjuntos.

### `origen_linea_excel` (procedencia permanente del detalle conciliado)

| Campo | Tipo | Nota |
|---|---|---|
| id | PK | |
| linea_pedido_id | FK → linea_pedido | Detalle definitivo con `es_detalle_excel = true`. |
| sesion_importacion_id | UUID | Identifica la carga de origen aun después de eliminar el staging. |
| pestaña_origen | texto | Nombre de la pestaña fuente. |
| numero_fila_origen | entero | Número real de fila en el Excel. |
| tipo_fuente | enum | `cotizacion_interna` / `packing_list` / `invoice` / `estado`. |
| codigo_item_excel | texto | Referencia tal como aparece en esa fila fuente. |

Un detalle puede tener varias referencias complementarias, por ejemplo una de Packing List y otra de Invoice. Una misma fila fuente de una sesión no se utiliza para crear dos detalles definitivos diferentes. Se conserva así la procedencia sin contar dos veces la mercadería ni depender del staging.

### `recepcion_contenedor` (integración)

Al confirmar, se crea una recepción vinculada al contenedor con `estado = pendiente`. Sus campos restantes, permisos, conteos e incidencias se definen en el prompt de Recepción e Incidencias. Confirmar el Excel no registra conteos físicos ni ingresa stock.

### `importacion_excel_staging` (tabla temporal entre «subir archivo» y «confirmar»)

| Campo | Tipo | Nota |
|---|---|---|
| id | PK | |
| pedido_id | FK → pedido | |
| sesion_importacion_id | UUID | Agrupa todas las filas de una misma carga. |
| pestaña_origen | texto | |
| numero_fila_origen | entero | Permite distinguir filas con códigos repetidos. |
| tipo_fuente | enum | `cotizacion_interna` / `packing_list` / `invoice` / `estado`. |
| detalle_conciliado_id_temporal | texto, opcional | Agrupa exclusivamente las filas fuente complementarias aceptadas para un mismo detalle; no agrupa por código automáticamente. |
| codigo_item_excel | texto | Referencia del proveedor. |
| descripcion | texto, opcional | |
| estado_cumplimiento_detectado | enum, opcional | `embarcada` / `en_bodega` / `no_entregada`. La cotización interna sola no determina destino. |
| cantidad | numérico, opcional si falta | No se reemplaza un dato desconocido por cero. |
| unidad_texto | texto, opcional | Unidad tal como se informa, si está disponible; no define conversiones. Se conserva con el detalle cuando sea necesaria para explicar el cuadre, hasta integrarse con la definición de Catálogo. |
| cartones | numérico, opcional | Dato propio de la fila o referencia al valor único del grupo temporal, sin duplicarlo en cálculos. |
| cbm_total | numérico, opcional | Dato propio de la fila o referencia al valor único del grupo temporal. |
| grupo_carton_id_temporal | texto, opcional | Identificador del grupo dentro de la sesión, antes de crear el grupo real. |
| precio_fob_usd | numérico, opcional | |
| precio_unitario_rmb | numérico, opcional | |
| proveedor_texto | texto, opcional | |
| decision_conciliacion | enum | `pendiente` / `conciliada` / `no_conciliada`; registra exclusivamente la comparación manual con la lista formal. |
| motivo_revision | texto, opcional | |
| incluir_en_importacion | booleano, default true | Solo selección de inclusión; no equivale a aceptar vinculaciones o decisiones pendientes. |

Cada fila fuente tiene su registro temporal. La agrupación de fuentes complementarias, los valores únicos de los grupos temporales y la decisión manual forman parte de la sesión de trabajo. El sistema debe conservarlos durante la revisión y validar su coherencia antes de confirmar.

Al confirmar correctamente, el estado de conciliación y las referencias de procedencia se copian a los registros definitivos. La sesión y su staging pueden conservarse como evidencia técnica de la importación, pero no sustituyen el historial permanente de `linea_pedido` y `origen_linea_excel`.

### Contenedor auxiliar para pestañas detectadas (no requiere tabla)

La clasificación de pestañas y la resolución de ambigüedades (paso 4.2) viajan como información temporal de la sesión de importación; no requieren una tabla permanente. Las pestañas efectivamente utilizadas quedan identificadas en la procedencia de los detalles definitivos.
