# PROMPT — Módulo de Abastecimiento e Importaciones (Pedido + Cotización)

## 1. Contexto y rol

Eres un experto en desarrollo de software encargado de implementar el módulo de Abastecimiento e Importaciones de un sistema para una empresa importadora pequeña de artículos de fiesta (desechables, globos, máscaras, decoración) en Bolivia. La dueña viaja a China 1-2 veces al año y cierra pedidos en persona con proveedores; entre viajes, coordina cotizaciones con un agente de compra intermediario en China. Prepara entre 6 y 12 pedidos en paralelo (uno por contenedor/mes) con meses de anticipación. Este documento cubre únicamente el ciclo de vida de pedido y cotización — la importación de Excel, recepción y reportes se detallan en documentos aparte.

## 2. Alcance (breve)

Creación y edición libre de pedidos mientras están en preparación. Consulta informal de precios de referencia con el agente (sin compromiso). Registro manual masivo de precios reales negociados en persona en China, al pasar el pedido a gestión con el agente. Ciclo formal de cotización con el agente (producto nuevo, aumento de cantidad, recotización) una vez que el pedido ya está en gestión con el agente. Ventana de 48 horas para anular líneas del armado original tras pasar a gestión con el agente. Separación visual entre lo armado originalmente y lo agregado después de ese paso.

## 3. Delimitación (breve)

- No se procesa el Excel de cierre del contenedor en este documento (va aparte).
- Quedan fuera del alcance de este módulo los pagos al proveedor, anticipos, saldos, gastos, aranceles, costeo y tipo de cambio.
- No hay conversión de moneda automática: los precios en RMB son los que informa el agente, tal cual. Los precios negociados en RMB y los precios FOB en USD se conservan como datos del pedido.
- No se automatiza la coordinación con el agente por WeChat o llamadas: el sistema registra la información y ofrece el formulario de respuesta descrito más adelante; la coordinación real es manual.
- No se permite modificar cantidades directamente sobre líneas del pedido en gestión con el agente — siempre vía cotización, sin excepción, ni dentro de las 48 horas.
- No hay recuperación de líneas anuladas o pedidos cancelados (no reversible).
- La identificación y el registro definitivo de productos se resuelven desde Catálogo. No se establece que el producto nazca en recepción.
- La definición detallada de unidades, presentaciones, empaques y conversiones queda pendiente del módulo de Catálogo; no se deben asumir equivalencias en este documento.

## 4. Flujo completo

### 4.1 Creación del pedido

Se crea con agente de compra + una nota de destino en texto libre (no fecha rígida). Nace en estado `en_preparacion`. Puede guardarse con 0 productos. No requiere proveedor para crearse ni para pasar a gestión con el agente.

### 4.2 Estado `en_preparacion` — edición libre

Se agregan/quitan/editan líneas sin restricción: cantidad, producto existente del catálogo o descripción provisional + foto opcional, aunque todavía no se conozcan las características exactas del producto.

Una línea puede representar una necesidad general que posteriormente se desglosa en varios productos. Registrar una descripción provisional no crea automáticamente un producto en Catálogo.

No requiere precio ni proveedor para guardarse.

Puede existir un campo opcional `etiqueta_avance` (`iniciado` / `avanzado` / `listo_para_viaje`) — es solo informativo para que la dueña se organice entre varios pedidos en paralelo, no dispara ninguna lógica del sistema.

**Consultar precio (opcional, informal):** sobre cualquier línea, puede pedir al agente un precio de referencia. La respuesta se guarda como dato informativo (precio + fecha + disponibilidad), sin generar ningún compromiso ni ronda de cotización formal. Este precio puede diferir del precio real que se cierre después en persona.

### 4.3 Viaje a China (fuera del sistema)

Cierra precios reales cara a cara con los proveedores. No hay ninguna interacción con el sistema durante este paso.

### 4.4 Pasar a gestión con el agente (registro manual masivo)

Al volver, la dueña repasa cada línea y registra el precio real negociado en persona. La acción y el botón se denominan **«Pasar a gestión con el agente»**. Esto:

- Genera, por cada línea, un registro de cotización tipo `registro_directo` ya aprobado (con fecha) — para mantener historial de precios en el tiempo.
- No espera respuesta de nadie: es una acción inmediata.
- No exige tener un proveedor vinculado. Si se conoce, se selecciona un proveedor existente o se registra manualmente; si solo se dispone de una referencia textual, se conserva sin crear un proveedor automáticamente.
- Dispara la generación de un PDF formal del pedido (para llevar/mostrar en gestiones posteriores).
- Cambia `pedido.estado` a `en_gestion_con_agente`.
- Fija `fecha_paso_gestion = ahora` y `fecha_limite_modificacion = ahora + 48 horas`.
- Todas las líneas existentes hasta este momento quedan marcadas como «armado original» (bloqueadas para edición directa) y agrupadas visualmente aparte de lo que se agregue después.

Esta acción no cambia el pedido a `confirmado`. Ese estado se alcanza exclusivamente al confirmar la importación del Excel en el paso 4.6.

### 4.5 Estado `en_gestion_con_agente`

**Ventana de 48 horas (solo sobre líneas del armado original):**

- Permite anular una línea completa (arrepentimiento). Se marca como `anulada`, nunca se borra físicamente.
- No permite aumentar cantidades ni editar precios directamente, ni dentro de esta ventana — eso siempre pasa por cotización (ver abajo).
- Pasadas las 48 horas, se bloquea también la anulación de líneas del armado original. El bloqueo se aplica en backend. Los procedimientos de cotización autorizados a continuación siguen disponibles mientras el pedido permanezca en `en_gestion_con_agente`.

**Sin límite de tiempo, disponible durante todo este estado:**

- **Cotizar producto nuevo:** se crea la línea nueva (sin precio), seleccionando un producto existente o registrando una descripción provisional, y se envía a cotizar con el agente. Al aprobarse, se completa el precio y, si está identificado, el proveedor sobre esa misma línea. Si solo se conoce una referencia del proveedor, se conserva en `proveedor_texto`.
- **Aumentar cantidad de una línea ya existente (armado original o agregada después):** se envía como solicitud al agente (porque implica coordinar más producción), indicando la cantidad adicional (no el nuevo total). Al aprobarse, se suma a la cantidad de la línea sin modificar su precio. Si la nueva compra tiene un precio diferente, se registra como una línea separada para conservar ambos costos.
- **Recotizar una línea ya existente:** se envía al agente para reconfirmar si el precio sigue vigente. Al aprobarse, genera una ronda nueva de cotización con el precio (igual o distinto) y su fecha, sin sobrescribir la ronda anterior.

Toda línea agregada después del paso 4.4 se identifica y se muestra separada del armado original. Los cambios autorizados sobre líneas originales quedan identificados en el historial, conservando su pertenencia al armado original, para que la dueña pueda comunicarle claramente al agente «esto es lo nuevo».

**Ciclo formal de cotización (aplica a los tres casos de arriba):**

- Se agrupan uno o varios ítems a cotizar y se envían: por PDF con QR + link de token único (el agente responde sin login), o por registro manual si responde por WeChat/otro medio.
- El agente responde precio en RMB + información de proveedor, cuando esté disponible, + foto, por cada ítem. La falta de un proveedor vinculado no impide registrar la respuesta; puede conservarse su referencia textual.
- La dueña aprueba o rechaza cada ítem individualmente (no en bloque).
- Si la cotización ya fue acordada fuera del formulario, la opción **Registrar cotización manual** registra respuesta, aprobación y cierre en una sola operación, sin generar un envío. Para una línea existente permite aumentar la cantidad conservando precio, unidad y proveedor; si alguna condición cambia, se registra una compra separada. Esa compra separada puede copiar la identidad de un producto existente del pedido o usar una descripción nueva. No se registra el canal de la conversación.
- Si el agente responde un aumento con un precio distinto al de la línea original, la interfaz permite **Registrar como compra separada**: conserva intacta la compra original, crea otra línea únicamente por la cantidad adicional y reutiliza la respuesta y su historial como respaldo del nuevo precio.
- Si rechaza, puede volver a cotizar el mismo ítem — se genera una ronda nueva, nunca se sobrescribe la anterior.
- El token queda inválido tras usarse una vez; también debe expirar automáticamente pasado un plazo fijo (ej. 72 horas) o si la solicitud se cancela.

### 4.6 Cierre real — llegada del Excel

Cuando el agente manda el archivo (Packing List + Invoice) al tener el contenedor listo, se importa (proceso detallado en otro documento). Al confirmar esa importación:

- `pedido.estado` pasa a `confirmado` (aquí sí es el cierre definitivo del pedido y sin vuelta atrás).
- Se registra `fecha_excel_confirmado`.
- Se crean el contenedor y su `recepcion_contenedor` en estado `pendiente`, junto con la confirmación del pedido.
- Las líneas resultantes reciben `precio_fob_usd` y `estado_cumplimiento` (`embarcada` / `en_bodega` / `no_entregada`), conforme al proceso de conciliación del Excel.
- Se conserva en `cantidad_pedida` la cantidad vigente antes de aplicar el Excel, incluidos los aumentos aprobados. Si una solicitud se desglosa en varias líneas, esa cantidad no debe duplicarse; la conservación de las relaciones y el desglose se detalla en el documento de importación de Excel.
- El pedido deja de aceptar líneas nuevas y modificaciones por cotización desde este punto.

`confirmado` es un estado del pedido; no significa que la mercadería haya sido recibida o ingresada al stock. Los estados de cumplimiento de las líneas y el estado de recepción son independientes del estado del pedido.

### 4.8 Cancelación

Un pedido puede cancelarse únicamente en `en_preparacion` o `en_gestion_con_agente`, sin condiciones relacionadas con pagos. Se conserva el registro con estado `cancelado`. Es un estado final, no reversible.

## 5. Modelo de datos (tablas normalizadas)

### `agente_compra`

| Campo | Tipo | Nota |
|---|---|---|
| id | PK | |
| nombre | texto | |
| empresa | texto | |
| telefono_wechat | texto | |
| email | texto | Obligatorio solo si se usa envío automático de PDF. |
| fecha_registro | fecha | |

### `proveedor`

| Campo | Tipo | Nota |
|---|---|---|
| id | PK | |
| codigo_tienda | texto | «Shop N°». |
| nombre | texto, opcional | |
| telefono | texto | |
| linea_producto | texto | |
| agente_compra_id | FK → agente_compra, opcional | |
| fecha_registro | fecha | |

La creación de proveedores es exclusivamente manual. No existe el campo `creado_automaticamente` ni se crean proveedores al importar Excel. El historial del proveedor se consulta desde las líneas de pedido vinculadas a él y sus cotizaciones.

### `pedido`

| Campo | Tipo | Nota |
|---|---|---|
| id | PK | |
| numero_pedido | texto | |
| agente_compra_id | FK → agente_compra | |
| nota_destino | texto libre | Ej. «Viaje de octubre». |
| etiqueta_avance | enum, opcional | `iniciado` / `avanzado` / `listo_para_viaje` — solo informativo, solo relevante en `en_preparacion`. |
| estado | enum | Exclusivamente `en_preparacion` / `en_gestion_con_agente` / `confirmado` / `cancelado`. |
| fecha_creacion | fecha y hora | |
| fecha_paso_gestion | fecha y hora, opcional | Momento del paso 4.4 (registro manual masivo y paso a gestión con el agente). |
| fecha_limite_modificacion | fecha y hora, opcional | `fecha_paso_gestion + 48 horas`; limita la anulación del armado original, no los procedimientos de cotización autorizados. |
| fecha_excel_confirmado | fecha y hora, opcional | Momento real de cierre y paso a `confirmado` (paso 4.6). |

### `linea_pedido`

| Campo | Tipo | Nota |
|---|---|---|
| id | PK | |
| pedido_id | FK → pedido | |
| producto_id | FK → producto (Catálogo), opcional | Se vincula si el producto está identificado. Puede quedar nulo para solicitudes provisionales; su identificación y registro definitivo se resuelven desde Catálogo. |
| descripcion_nueva | texto | Obligatoria si `producto_id` es nulo. Puede representar una descripción provisional o una necesidad general que posteriormente se desglosa. |
| proveedor_id | FK → proveedor, opcional | No se exige para preparar el pedido ni para pasar a gestión con el agente. Solo vincula proveedores existentes o creados manualmente. |
| proveedor_texto | texto, opcional | Referencia del proveedor cuando no existe una vinculación inequívoca con un registro de `proveedor`; no genera altas automáticas. |
| cantidad | numérico | Cantidad vigente de la línea; durante la gestión incorpora los aumentos aprobados. Su conciliación con el Excel se detalla en el documento correspondiente. |
| cantidad_pedida | numérico, opcional hasta aplicar el Excel | Cantidad vigente antes de aplicar el Excel, incluidos los aumentos aprobados. Se conserva sin duplicarla cuando una solicitud se divide en varias líneas, según las relaciones definidas en el prompt de importación de Excel. |
| precio_unitario_rmb | numérico, opcional | Precio real acordado (de la ronda aprobada más reciente que establece o reconfirma el precio). |
| precio_fob_usd | numérico, opcional | Se llena al importar Excel. |
| codigo_item_excel | texto, opcional | Referencia del proveedor para ese pedido; se llena al importar Excel. No es un identificador permanente del producto. |
| grupo_carton_id | FK → grupo_carton, opcional | Relaciona líneas con datos de cartones o volumen compartidos. La estructura del grupo se detalla en el prompt de importación de Excel. |
| cartones | numérico, opcional | Se llena al importar Excel. Queda nulo cuando el dato pertenece al grupo compartido. |
| cbm_total | numérico, opcional | Se llena al importar Excel. Queda nulo cuando el dato pertenece al grupo compartido. |
| estado_cumplimiento | enum, opcional | `embarcada` / `en_bodega` / `no_entregada` — se llena al importar Excel. No es el estado del pedido. |
| estado_linea | enum | `activa` / `anulada`. |
| agregada_post_gestion | booleano | `true` si se creó después de `fecha_paso_gestion`. |
| requiere_revision | booleano | |
| motivo_revision | texto, opcional | Obligatorio cuando `requiere_revision` es `true`; explica qué debe revisarse. |
| fecha_creacion | fecha | |

Los datos compartidos de cartones o volumen se conservan a nivel del grupo correspondiente, sin repetirse en cada línea. Un valor nulo no representa cero.

La vinculación de una solicitud general con varias líneas no identifica automáticamente sus productos. No se debe copiar `producto_id` a todos los detalles cuando representan productos diferentes; su identificación se resuelve desde Catálogo.

La definición detallada de unidades y empaques queda pendiente de Catálogo.

### `consulta_precio_referencia`

| Campo | Tipo | Nota |
|---|---|---|
| id | PK | |
| linea_pedido_id | FK → linea_pedido | |
| agente_compra_id | FK → agente_compra | |
| precio_referencia_rmb | numérico | |
| disponible | booleano | |
| nota | texto, opcional | |
| fecha_consulta | fecha | |

Tabla separada del ciclo formal de cotización: sin aprobación, sin rondas, puramente informativa.

### `solicitud_cotizacion`

| Campo | Tipo | Nota |
|---|---|---|
| id | PK | |
| pedido_id | FK → pedido | Siempre obligatorio (toda cotización nace desde un pedido). |
| agente_compra_id | FK → agente_compra | |
| estado | enum | `borrador` / `enviada` / `cotizada` / `cerrada`. |
| fecha_creacion | fecha | |

### `item_cotizacion`

| Campo | Tipo | Nota |
|---|---|---|
| id | PK | |
| solicitud_cotizacion_id | FK → solicitud_cotizacion, opcional | Nulo si es registro directo (paso a gestión con el agente mediante registro masivo, sin ciclo de envío formal). |
| linea_pedido_id | FK → linea_pedido | Siempre obligatorio (la línea ya existe, incluso para producto nuevo o descripción provisional). |
| tipo | enum | `nuevo_producto` / `aumento_cantidad` / `recotizacion` / `registro_directo`. |
| cantidad_adicional | numérico, opcional | Solo aplica a `aumento_cantidad`. |
| estado_item | enum | `pendiente` / `aprobado` / `rechazado`. |

### `ronda_cotizacion`

| Campo | Tipo | Nota |
|---|---|---|
| id | PK | |
| item_cotizacion_id | FK → item_cotizacion | |
| numero_ronda | entero | Nunca sobrescribe rondas anteriores. |
| proveedor_id | FK → proveedor, opcional | Solo si está identificado y registrado manualmente. |
| proveedor_texto | texto, opcional | Conserva la referencia informada si no hay proveedor vinculado. Al aprobarse la ronda, se refleja en la línea correspondiente. |
| precio_unitario_rmb | numérico | |
| foto_producto | archivo/url | |
| via_respuesta | enum | `formulario` / `manual` / `manual_directa`. |
| fecha_respuesta | fecha | |
| decision | enum | `aprobado` / `rechazado` / `pendiente`. |

### `envio_solicitud_cotizacion`

| Campo | Tipo | Nota |
|---|---|---|
| id | PK | |
| solicitud_cotizacion_id | FK → solicitud_cotizacion | |
| metodo | enum | `email` / `link_manual`. |
| fecha_envio | fecha | |
| pdf_url | texto | |
| token_formulario | texto, único | |
| estado_token | enum | `activo` / `usado` / `expirado`. |
| fecha_expiracion | fecha | Ej. `fecha_envio + 72 horas`. |

### `documento_pdf_pedido`

| Campo | Tipo | Nota |
|---|---|---|
| id | PK | |
| pedido_id | FK → pedido | |
| archivo_url | texto | |
| fecha_generacion | fecha | Generado al pasar a gestión con el agente (paso 4.4). |

### `historial_cambio_pedido`

| Campo | Tipo | Nota |
|---|---|---|
| id | PK | |
| pedido_id | FK → pedido | |
| descripcion_cambio | texto | |
| origen_cambio | enum | `ventana_48h` (anulación) / `cotizacion_posterior` (nuevo producto, aumento, recotización). |
| usuario_id | FK → usuario (Módulo Seguridad) | |
| fecha_cambio | fecha | |

## 6. Reglas transversales (aplican en todo el módulo)

- Ningún total derivable se guarda como campo fijo si puede calcularse desde las tablas de detalle. `cantidad_pedida` conserva un valor histórico previo al Excel y no debe recalcularse a partir de las cantidades resultantes.
- Toda validación de permisos se hace en backend, nunca solo ocultando en frontend.
- Nada se sobrescribe en silencio: cualquier cambio con impacto en precio o cantidad pide confirmación explícita.
- Anular no equivale a borrar físicamente: siempre se marca un estado, nunca se elimina el registro por anulación.
- Fuera de `en_preparacion`, se bloquea la edición directa de `linea_pedido`. Mientras el pedido esté en `en_gestion_con_agente`, siguen permitidas la anulación del armado original dentro de las 48 horas y las operaciones autorizadas de cotización de producto nuevo, aumento de cantidad y recotización. También se permite aplicar el proceso de importación de Excel definido en su documento específico.
- Una vez que el pedido está `confirmado` o `cancelado`, no se permiten nuevas operaciones del ciclo de preparación y cotización.
- Toda ronda de cotización queda registrada con fecha, incluso las aprobadas de forma directa — es la fuente del historial de precios en el tiempo.
- Los únicos estados del pedido son `en_preparacion`, `en_gestion_con_agente`, `confirmado` y `cancelado`. Solo la confirmación de la importación del Excel permite alcanzar `confirmado`.
- La creación de proveedores es exclusivamente manual; conservar `proveedor_texto` no equivale a crear o vincular un proveedor.
- El registro e identificación definitiva del producto se resuelven desde Catálogo. Las unidades y empaques se especificarán en ese módulo.
