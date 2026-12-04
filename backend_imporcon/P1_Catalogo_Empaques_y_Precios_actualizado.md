# P1 — Catálogo, empaques y precios

**Módulo del proyecto:** Gestión de Productos  
**Nombre en el menú:** Catálogo  
**Proyecto:** Sistema web para IMPORCON S.R.L.  
**Versión:** 0.4 — registro manual y coherencia con P2, sin carga masiva, 1 de octubre de 2026

Este documento consolida las decisiones acordadas para P1 y su conexión con P2 — Identificación, códigos de barras y etiquetas. La estructura de datos es una propuesta técnica que las implementa. Los asuntos pendientes se identifican al final; no deben convertirse en requisitos confirmados por suposición.

## 1. Contexto y rol

Eres un experto en desarrollo de software encargado de implementar la sección de Catálogo del Módulo de Gestión de Productos de IMPORCON S.R.L., importadora de artículos de fiesta de Santa Cruz, Bolivia.

La empresa vende principalmente al por mayor, por bolsitas, paquetes, docenas y cajas; también realiza algunas ventas de unidades sueltas. Los nombres y cantidades de los empaques dependen de cada producto. Todos se manejan mediante unidades contables, sin peso ni volumen como unidad de venta.

Implementa una solución proporcionada al proyecto de grado: formularios claros, cantidades numéricas y relaciones explícitas. No interpretes cantidades desde nombres, descripciones, comentarios ni abreviaturas ambiguas de documentos antiguos.

## 2. Objetivo y conceptos

Administrar la identidad, clasificación, presentaciones y precios de lista de los productos, incluyendo el registro anticipado de fichas sin necesidad de pedido, recepción ni mercadería física.

**Producto:** artículo identificado por sus características. Cada color, tamaño o diseño diferente tiene su propia ficha. No existe una estructura de producto padre con variantes.

**Presentación:** forma de contar, empacar y ofrecer un mismo producto. Tiene nombre y contenido definido; puede tener precio de lista y un código de barras vigente, o mantener estos datos pendientes. Una presentación es la unidad base y las demás se relacionan con otra presentación del mismo producto.

Ejemplo: una sola ficha «Peineta chica de 9 cm» puede tener pieza, paquete de 50 piezas, paquete de 100 piezas y caja de 10 paquetes de 100. Esas presentaciones comparten el producto; no se crean cuatro fichas.

El código de barras identifica la presentación. Todas las unidades físicas de la misma presentación comparten ese código. No se asigna un código distinto a cada caja física.

Según P2, se utiliza **EAN-13 con GTIN autorizado para presentaciones comerciales** y **Code 128 generado internamente para presentaciones de caja con contenido fijo de un mismo producto**. Las cajas mezcladas o parciales se operan por sus productos y cantidades, sin identificación individual de bultos.

## 3. Alcance

- Registrar, consultar, editar y desactivar productos.
- Gestionar categorías y subcategorías en una pantalla propia.
- Definir una unidad base de control y presentaciones por producto.
- Permitir cadenas de empaques y alternativas, sin una cantidad fija de niveles.
- Registrar precios de lista independientes por presentación, en bolivianos.
- Incorporar descripción, foto principal, galería opcional y etiquetas de ocasión o temporada.
- Consultar el catálogo mediante tarjetas, búsqueda, filtro por categoría y paginación.
- Mostrar en cada tarjeta el precio y código de barras de la presentación seleccionada, o sus respectivos mensajes de dato pendiente.
- Crear fichas antes de recibir mercadería, incluso sin pedido o recepción, aunque todavía falten precios, fotografías o códigos.
- Integrar las acciones de asignación de códigos de P2 en el formulario de cada presentación, sin exigir ir a otra sección para poder registrar la ficha.
- Registrar fichas manualmente. La usuaria puede consultar un pedido y seleccionar un detalle ya importado en Abastecimiento como referencia, mediante el flujo de P3; no vuelve a subir el Excel.

## 4. Límites y dependencias

- P1 no registra movimientos ni modifica stock, stock mínimo o ubicación. Esa información pertenece a Inventario.
- La interfaz de Catálogo podrá iniciar un ingreso de mercadería, pero ese procedimiento se define en P3 y utiliza la lógica de Inventario.
- P2 define la asignación y validación del EAN-13, generación del Code 128, imágenes, impresión, descarga, escaneo y protección de códigos. P1 define las presentaciones y sus contenidos, y consume esa funcionalidad.
- La sección «Códigos y etiquetas» se implementa en P2 dentro de Catálogo. No mantiene otro formulario de productos ni otra definición de empaques.
- No se gestionan envíos de etiquetas ni coordinación con el agente o proveedor; la propietaria descarga los archivos y coordina fuera del sistema.
- La búsqueda de pedidos y líneas «Por catalogar», su vinculación con fichas y el ingreso desde recepción se definen en P3.
- No existe importación masiva de productos desde Excel en Catálogo. La importación del Excel del agente permanece exclusivamente en Abastecimiento.
- No se conserva en Catálogo un historial de códigos del proveedor. Sus referencias permanecen en las líneas originales de Abastecimiento.
- No se calcula costo nacionalizado, costo promedio, gastos, aranceles, tipo de cambio ni pagos al proveedor.
- No se aplica descuento o regateo. Ventas registra el precio aplicado a cada operación.
- No se crean reglas automáticas de descuento por cantidad o monto.
- No se fusionan productos ni se asignan categorías automáticamente por parecido de descripciones.
- No se controla por separado cuántos paquetes están abiertos o cerrados. Una equivalencia de stock no demuestra que existan empaques cerrados disponibles.
- No se registran cajas físicas individuales ni sus contenidos cambiantes. Las cajas mezcladas no se convierten en una ficha de producto compuesta ni reciben un código para ingresar todo su contenido automáticamente.

## 5. Flujo de trabajo

### 5.1 Categorías y subcategorías

La usuaria crea y mantiene la clasificación desde una pantalla propia. Cada producto debe tener una categoría principal; puede incluir una subcategoría dependiente de ella. En el formulario de producto se seleccionan registros existentes, sin escribir libremente una categoría nueva.

La jerarquía se limita a dos niveles. No se borran categorías asociadas a productos: se desactivan. La desactivación conserva las asociaciones históricas y deja de ofrecer la categoría para nuevas asignaciones; no elimina los productos que ya la utilizaban.

### 5.2 Registro normal o anticipado

1. La usuaria indica un nombre que permita identificar el artículo concreto.
2. Selecciona categoría y, si corresponde, subcategoría.
3. Define la unidad base de control: por ejemplo, pieza, set completo o bolsita, según el manejo real del producto.
4. Puede añadir descripción, fotografías y etiquetas de ocasión.
5. Registra las presentaciones adicionales que ya conoce y sus precios, si están disponibles.
6. En el bloque de cada presentación puede registrar su GTIN autorizado para EAN-13, solicitar el Code 128 de caja conforme a P2 o dejar el código pendiente.
7. Guarda la ficha y sus presentaciones. Si asignó un código, se muestra su representación gráfica mediante P2.

El mínimo para crear la ficha es nombre, clasificación y unidad base. No se exige fotografía, precio definitivo, código de barras, pedido, recepción ni existencia física de mercadería. Guardar la ficha nunca genera una entrada de inventario.

IMPORCON todavía no dispone de numeración GS1, pero la propietaria confirmó que la gestionará. Hasta contar con un GTIN autorizado, la presentación comercial puede mantenerse con «Código pendiente». No se inventan números EAN-13 ni se obliga a crear códigos antes de registrar el producto.

Una anotación genérica como «globos variados» puede existir en la preparación de un pedido. Antes de generar etiquetas definitivas debe identificarse qué producto concreto y presentación representa cada código.

### 5.3 Configuración de presentaciones

Cada producto tiene exactamente una presentación base. Esta representa una unidad de control y no contiene otra presentación. Para las demás se registra:

- Nombre, por ejemplo «Paquete» o «Caja».
- Presentación del mismo producto que contiene.
- Cantidad entera positiva de esa presentación.
- Precio de lista en Bs, si ya se conoce.

Ejemplo de configuración para «Peineta chica de 9 cm»:

| Presentación | Contiene | Cantidad del contenido | Equivalencia en piezas | Identificación según P2 |
|---|---|---|---|---|
| Pieza | — | 1 | 1 | EAN-13 autorizado o código pendiente. |
| Paquete de 50 | Pieza | 50 | 50 | EAN-13 propio de esta presentación, o pendiente. |
| Paquete de 100 | Pieza | 100 | 100 | Otro EAN-13 autorizado, o pendiente. |
| Caja | Paquete de 100 | 10 | 1.000 | Code 128 interno de empaque, por ejemplo `IMP-E000001`. |

El Code 128 del ejemplo es ilustrativo. Las cifras comerciales EAN-13 se registran conforme a la numeración autorizada, no se generan a partir de este ejemplo.

«De 50» o «de 100» puede mostrarse como texto descriptivo, pero la conversión proviene siempre del campo numérico. Nunca se extrae del nombre.

Se admiten presentaciones alternativas: los paquetes de 50 y 100 pueden coexistir. Cada presentación adicional tiene una sola referencia de contenido; varias presentaciones pueden apuntar a la misma referencia. No se permiten ciclos ni vínculos entre productos diferentes.

La equivalencia a la unidad base se calcula multiplicando los factores de la cadena. No es necesario guardar un total actual duplicado en la ficha. P2 consulta estos datos al representar una etiqueta: no vuelve a pedir ni guarda otro contenido de la caja.

La cantidad de copias a imprimir es independiente de la cantidad que contiene la presentación.

### 5.4 Precios de lista

Cada presentación tiene un precio de lista independiente en Bs. No se obtiene obligatoriamente multiplicando el precio de la base ni aplicando un descuento automático.

Un precio pendiente se guarda como nulo; no se representa mediante un cero que aparente ser un precio real. Una presentación sin precio puede existir y tener etiquetas de identificación, pero queda pendiente de habilitar para venta.

Cambiar el precio actual no modifica ventas anteriores. Ventas conserva la presentación, cantidad, equivalencia y precio aplicados en cada operación, junto con la información de descuento que defina su propio prompt.

### 5.5 Consulta del catálogo

Cada tarjeta representa un producto y muestra foto principal, nombre, clasificación y un selector de presentación. El precio, resumen de contenido y código de barras corresponden siempre a la presentación seleccionada.

Si falta fotografía se muestra un marcador neutro. Si falta precio se indica «Precio pendiente». Si no existe código vigente, se indica «Código pendiente», con la acción de asignación disponible solo para la Administradora.

Las barras y su valor legible se obtienen de P2. No se sustituye la fotografía por el código ni se solicita cargar manualmente una imagen de barras. No se representa una conversión de stock como una cantidad confirmada de paquetes cerrados.

El detalle permite revisar datos generales, presentaciones, precios, fotos, etiquetas de ocasión y códigos. El historial de entradas se consulta desde Inventario en solo lectura; la ausencia de entradas no impide consultar la ficha.

El escaneo de P2 abre el producto con la presentación correspondiente. Un código desconocido muestra «Código no registrado en el sistema»; no crea una ficha. Un código de una presentación desactivada o retirado muestra esa condición sin habilitar operaciones comerciales automáticamente.

### 5.6 Cambio de contenido y conservación del historial

Cuando una presentación ya fue utilizada en una operación, no se cambia su contenido para darle otro significado al mismo código. Se registra otra presentación y se le asigna otro código mediante P2, cuando corresponda.

Ejemplo: el paquete de 100 sigue representando 100 piezas. Si se empieza a ofrecer uno de 50, se crea el paquete de 50; ambos pueden permanecer activos mientras se necesiten.

La protección también se aplica desde la primera descarga definitiva de la etiqueta o del SVG del código, o desde la solicitud de impresión, según P2. No es necesario esperar a que exista stock. La vista previa por sí sola no compromete la presentación ni bloquea sus correcciones permitidas.

La protección alcanza los cambios de una presentación de referencia que alterarían indirectamente el contenido de otra utilizada o con etiqueta emitida. Tampoco se redefine la unidad base cuando ya existen movimientos o cuando se alteraría el significado de presentaciones comprometidas. Las operaciones conservan su equivalencia original.

Sí pueden actualizarse precios, fotografías o correcciones de texto que no transformen la identidad ni la cantidad representada. Las características que determinan un producto diferente, como otro color o tamaño, requieren su propia ficha.

Los errores en la asignación de códigos antes de la emisión y sin operaciones asociadas se tratan mediante el procedimiento de corrección de P2, conservando los registros retirados. P1 no mantiene un mecanismo paralelo para reemplazar códigos.

### 5.7 Desactivación

Se puede desactivar el producto completo o una presentación. Se conservan referencias y operaciones anteriores. La desactivación impide nuevas selecciones comerciales, pero no borra ni pone en cero las existencias, ni elimina la posibilidad de corregir operaciones anteriores mediante los procedimientos autorizados.

Una presentación desactivada conserva su contenido y sus códigos para que las equivalencias históricas y las referencias desde otras presentaciones no se pierdan. Desactivar un producto o presentación no libera sus códigos para otros artículos.

### 5.8 Registro manual utilizando un pedido como referencia

La usuaria podrá iniciar desde Catálogo la acción «Desde pedido», buscar un pedido y seleccionar un detalle definitivo de los ya importados en Abastecimiento. La pantalla mostrará los datos originales como referencia; la usuaria confirmará o completará el nombre, categoría, subcategoría opcional, presentaciones y precios de la ficha. No se crea ni se fusiona un producto automáticamente.

- Si el producto es nuevo, se completa su ficha manualmente y se confirma la relación con la línea seleccionada.
- Si el producto ya existe, se selecciona su ficha y la presentación correspondiente, sin duplicar el producto. Para una nueva entrada no se obliga a reescribir su categoría o los datos que ya tiene.
- Las cantidades de la entrada se revisan en el procedimiento de P3. Crear o vincular una ficha por sí solo no aumenta el stock.

La consulta de un pedido y la catalogación pueden preceder a la finalización de su recepción. El registro manual independiente tampoco requiere que exista un pedido o recepción. El ingreso físico desde Abastecimiento sigue condicionado a la recepción finalizada y a cantidades identificadas en unidades compatibles. Una referencia a una línea `en_bodega` o `no_entregada` no habilita una entrada de ese contenedor.

P3 mostrará las cantidades esperadas, las incidencias y las piezas recuperadas utilizables para la revisión de la entrada. Las piezas recuperadas forman parte de la cantidad utilizable: no se suman otra vez si ya fueron incluidas. Si la recuperación se registra después de una entrada, se debe conciliar únicamente la diferencia pendiente, mediante P3 e Inventario.

Ejemplo para el contrato entre módulos: con 100 piezas esperadas, 20 afectadas y 5 recuperadas, la pérdida neta es 15 y la cantidad utilizable es 85. No corresponde ingresar 85 y volver a sumar las mismas 5 recuperadas. El ejemplo supone que las cantidades están identificadas, no hay otras incidencias y no existe una entrada anterior.

Las marcas automáticas por línea, visibles también en Abastecimiento, deben distinguir:

- **Catalogado:** existe una relación confirmada con una ficha, sea nueva o preexistente.
- **Stock ingresado:** se ha registrado la entrada correspondiente; se puede consultar cuánto fue ingresado.

No se marca stock ingresado por el simple hecho de guardar una ficha, asignar un código o imprimir etiquetas. Las marcas se consultan desde las relaciones y movimientos reales y no requieren editar las cantidades ni el estado del pedido cerrado. Si una corrección de Recepción deja cantidades por conciliar, no debe mantenerse una indicación engañosa de ingreso completo.

El escaneo puede seleccionar una presentación dentro del formulario de ingreso, pero la usuaria indica la cantidad y confirma la operación conforme a P3 e Inventario. No se registra stock automáticamente al leer o imprimir el código.

Este apartado fija la conexión aprobada. P3 e Inventario detallarán la confirmación de entradas, la prevención de duplicados y la conciliación de correcciones, sin incorporar una carga masiva.

### 5.9 Cajas mezcladas y parciales

Los productos que llegan juntos en una caja se registran o seleccionan por separado. No se crea una ficha compuesta por la mezcla ni se obliga a separarlos físicamente para poder catalogarlos.

La caja mezclada puede tener una identificación informativa de su contenido, pero no se implementa un código único para ingresar automáticamente todos sus productos. P3 e Inventario operan con cada producto, presentación y cantidad revisada. Los datos desconocidos quedan pendientes, sin inventar cantidades.

Una caja de un solo producto puede usar el Code 128 de una presentación existente únicamente si coincide con su contenido definido. Si contiene seis bolsas, no corresponde usar la etiqueta que representa diez. Para sobrantes ocasionales se selecciona la presentación Bolsa y se indica su cantidad; no se exige crear una presentación por cada caja parcial.

Reacomodar mercadería ya ingresada o pegar etiquetas no genera otra entrada. Recepción conserva su conteo físico y los grupos de cartones compartidos según sus propias reglas, sin duplicarlos por producto.

## 6. Cantidades sin interpretación de texto

En cada operación se selecciona la presentación y se escribe una cantidad numérica.

Ejemplo: «Paquete de 100 piezas», cantidad 20, equivale a 2.000 piezas. P1 mantiene la configuración; Inventario aplica la conversión al registrar el movimiento.

Las validaciones se limitan a las necesarias: datos numéricos válidos, factores enteros positivos, relaciones del mismo producto, ausencia de ciclos y unicidad de los códigos conforme a P2. No se intenta validar comentarios ni reconstruir cantidades desde descripciones del Excel o notas antiguas.

## 7. Modelo de datos propuesto

### `categoria`

| Campo | Tipo | Regla |
|---|---|---|
| id | PK | Identificador técnico. |
| nombre | Texto | Obligatorio. |
| categoria_padre_id | FK a categoria, opcional | Nulo para categoría principal; con valor para subcategoría. |
| activo | Booleano | Permite desactivar conservando referencias. |
| fecha_creacion | Fecha/hora | Registro de creación. |

Solo se permite un nivel de descendencia: una subcategoría no puede tener subcategorías. No se permiten ciclos.

### `producto`

| Campo | Tipo | Regla |
|---|---|---|
| id | PK | Identificador técnico de la ficha; no es un código de proveedor ni un código de barras. |
| nombre | Texto | Obligatorio; no se usa como identificador único. |
| categoria_id | FK a categoria | Obligatorio; apunta a la principal o a la subcategoría seleccionada. |
| descripcion | Texto, opcional | Sin interpretación automática de cantidades. |
| activo | Booleano | Conserva historial al desactivarse. |
| fecha_creacion | Fecha/hora | Creación de la ficha. |
| fecha_actualizacion | Fecha/hora | Última actualización. |

Si `categoria_id` apunta a una subcategoría, su categoría principal se obtiene desde la relación padre. No es necesario guardar ambas referencias y arriesgar combinaciones contradictorias. La unidad base se identifica mediante su presentación base, sin repetirla como otro campo independiente.

No se incluye `variante`, `costo_promedio`, `stock_actual` ni historial de códigos del proveedor en esta tabla.

### `presentacion_producto`

| Campo | Tipo | Regla |
|---|---|---|
| id | PK | Identificador técnico de la presentación. |
| producto_id | FK a producto | Obligatorio. |
| nombre | Texto | Nombre libre del tipo de presentación. |
| presentacion_contenida_id | FK a presentacion_producto, opcional | Nulo exclusivamente para la base; debe pertenecer al mismo producto. |
| cantidad_contenida | Entero positivo | 1 para la base; para las demás, cantidad de la presentación referenciada. |
| precio_lista_bs | Decimal, opcional | Nulo mientras esté pendiente. No usar números de coma flotante para dinero. |
| activo | Booleano | Habilitación de la presentación. |
| fecha_creacion | Fecha/hora | Creación. |
| fecha_actualizacion | Fecha/hora | Última actualización. |

Debe existir una sola base por producto. **Se retira el campo directo `codigo_barras` de esta tabla:** los códigos se gestionan mediante `codigo_presentacion`, definido en P2, con FK hacia esta presentación y máximo un código vigente por presentación.

El valor, simbología, origen autorizado o interno, registros retirados y primera emisión se conservan en P2. La ausencia de un código vigente determina «Código pendiente». No se guarda otro estado duplicado ni una segunda copia del código en la ficha. Tampoco se guarda la imagen como fuente de identificación: P2 la genera a partir del valor y la simbología.

El historial de emisiones se conserva en `emision_etiqueta`, también definido en P2. P1 consulta esas relaciones para mostrar el código vigente y aplicar la protección de contenido. No redefine ni duplica esas tablas.

### `producto_foto`

| Campo | Tipo | Regla |
|---|---|---|
| id | PK | Identificador. |
| producto_id | FK a producto | Producto al que pertenece. |
| archivo | Archivo o referencia | Fotografía. |
| es_principal | Booleano | Una sola principal cuando el producto tiene fotos. |
| orden | Entero | Orden de galería. |

### `etiqueta` y `producto_etiqueta`

- `etiqueta`: id y nombre, por ejemplo Carnaval, Halloween o Navidad.
- `producto_etiqueta`: producto_id y etiqueta_id; combinación única.

Estas son etiquetas de ocasión o temporada, no etiquetas impresas de códigos de barras. Un producto puede tener ninguna, una o varias. No se obliga a asignarlas ni se infieren del nombre.

## 8. Relación con otros prompts

| Prompt o módulo | Contrato con P1 |
|---|---|
| P2 — Códigos y etiquetas | Gestiona EAN-13 autorizado y Code 128 interno por presentación, consulta y escaneo, emisiones y protección. Se integra en el formulario y consume el contenido definido en P1. |
| P3 — Catalogación e ingreso | Permite buscar pedido y detalle importado desde Catálogo, registrar o seleccionar manualmente una ficha, revisar cantidades utilizables y solicitar entradas a Inventario. Expone marcas por línea de catalogación e ingreso. |
| Pedido y Cotización | Puede seleccionar una ficha conocida o conservar una descripción provisional; esta última no crea por sí sola un producto. |
| Importación de Excel | Conserva sus códigos de ítem. Si aparece un código de barras registrado, puede resolverse a una presentación mediante P2; no se presupone que exista esa columna. No interpreta textos para crear empaques. |
| Recepción | Proporciona cantidades e incidencias a P3. El pedido sigue `confirmado` y la recepción tiene su estado independiente. |
| Inventario | Usa producto y equivalencias para registrar cantidades. El control de existencias pertenece a Inventario aunque una acción se inicie desde Catálogo. |
| Ventas | Selecciona presentación, propone su precio vigente y conserva los datos efectivos de cada operación. |
| Seguridad | La Administradora gestiona el Catálogo; el Encargado consulta. Validar esta separación y los permisos específicos de P2 y P3 en backend. |

La vinculación de una ficha a mercadería de un pedido cerrado no debe introducir una modificación silenciosa de `linea_pedido`: P3 debe concretar dónde conserva esa relación, respetando el cierre de Abastecimiento. Las marcas de catalogación e ingreso en Abastecimiento se obtienen consultando estas relaciones y los movimientos; no reabren el pedido ni alteran el Excel confirmado.

## 9. Pantallas de esta sección

1. Catálogo: tarjetas, búsqueda, filtro y paginación.
2. Detalle de producto: ficha, presentaciones, fotos, etiquetas de ocasión, códigos e historial de entradas consultado desde Inventario.
3. Registro/edición: bloques de identidad, clasificación, imágenes, presentaciones, precios y acciones de asignación de códigos integradas desde P2.
4. Categorías: gestión de los dos niveles.

«Códigos y etiquetas» es una sección del mismo Catálogo desarrollada en P2 para búsqueda, asignación, vista previa, impresión y descarga. Su acción «Nuevo producto» abre el formulario existente de P1; no crea otro formulario ni un módulo adicional.

La acción «Desde pedido» y la búsqueda de líneas «Por catalogar» se detallan en P3. No existe pantalla de carga masiva ni pantallas adicionales para funciones que puedan resolverse dentro de estos formularios.

## 10. Reglas técnicas de consistencia

### Permisos confirmados

| Rol | Acciones en Catálogo |
|---|---|
| Administradora / dueña | Consulta, registro manual, edición y desactivación de productos, presentaciones, precios y clasificación. Gestión de códigos, impresión, reimpresión y descarga conforme a P2. |
| Encargado | Solo visualización: listado, búsqueda, escaneo de consulta y revisión de fichas, presentaciones, precios de lista y códigos. |

El Encargado no puede crear, modificar ni desactivar productos, presentaciones, precios, categorías, fotos o etiquetas de ocasión; tampoco asignar o corregir códigos, imprimir o descargar etiquetas, confirmar vinculaciones con pedidos ni iniciar ingresos de mercadería desde Catálogo. La aplicación rechaza esas acciones en backend aunque se intente invocarlas directamente.

El permiso de consulta de Catálogo no concede permisos operativos de Inventario o Ventas. Su participación en Abastecimiento se rige por los prompts de ese módulo; no se deduce ni se elimina por estos permisos de Catálogo. Las acciones de P3 deben respetar este límite.

### Consistencia

- Validar permisos y reglas en backend, además de facilitar la captura en frontend.
- Usar claves foráneas y restricciones de unicidad donde corresponde.
- Guardar la ficha y su base de forma consistente: no debe quedar un producto sin base por un fallo parcial.
- No eliminar productos o presentaciones utilizados; conservar referencias mediante desactivación.
- No reutilizar un código para otra presentación; aplicar las reglas de P2 incluso si el código fue retirado.
- No alterar equivalencias históricas ni el significado de etiquetas ya emitidas, incluidos los cambios indirectos de contenido.
- No crear movimientos por registrar o editar fichas y precios, asignar códigos o imprimir etiquetas.
- Mantener una definición única de las tablas: P1 define Catálogo y P2 define códigos y emisiones; los otros módulos las referencian.

## 11. Criterios de aceptación de esta versión

1. Se puede crear un producto identificado y clasificado, con unidad base, sin foto, precio, código, pedido, recepción ni stock.
2. Ese registro y la posterior asignación o impresión de códigos no generan movimientos de Inventario.
3. Un producto admite paquetes de 50 y 100, además de una caja vinculada a uno de ellos.
4. Las presentaciones tienen precios independientes; modificar uno no recalcula obligatoriamente los demás.
5. Una presentación sin precio se muestra como pendiente y no se ofrece para una nueva venta hasta completar el dato.
6. La tarjeta cambia conjuntamente presentación, precio y código al seleccionar otra opción; muestra «Código pendiente» cuando corresponda.
7. La equivalencia de 20 paquetes de 100 se obtiene de los campos numéricos; modificar un comentario no cambia ese resultado.
8. No se permiten ciclos, factores no positivos ni presentaciones de otro producto como contenido.
9. Una presentación utilizada o con etiqueta definitiva emitida conserva su contenido; un contenido comercial nuevo se registra como otra presentación. La protección incluye sus relaciones indirectas.
10. Cambiar precios o desactivar productos no modifica ventas ni movimientos anteriores.
11. Catálogo no guarda un historial paralelo de códigos del proveedor.
12. Las imágenes, etiquetas y búsqueda por escaneo se integran según P2, sin exigir un código nuevo por cada caja física ni crear fichas por códigos desconocidos.
13. El Encargado puede visualizar el Catálogo, pero cualquier intento de modificarlo, gestionar o imprimir códigos, confirmar vinculaciones o ingresar mercadería se rechaza en backend.
14. No existe carga masiva de fichas ni se solicita subir de nuevo el Excel del agente desde Catálogo.
15. El flujo «Desde pedido» permite registrar una ficha nueva o seleccionar una existente; guardar la relación marca la catalogación, sin generar por sí solo existencias.
16. La información que consumirá P3 distingue mercadería recuperada ya incluida en una entrada de cantidades todavía pendientes; la misma recuperación no puede aumentar dos veces el stock.
17. El formulario permite asignar el código mediante P2 o dejarlo pendiente, sin obligar a abandonar el registro para conseguirlo.
18. El código vigente se consulta desde `codigo_presentacion`; no se almacena otra copia en `presentacion_producto`.
19. Las cajas mezcladas se tratan por producto. Una caja parcial no utiliza una etiqueta que represente una cantidad superior y no exige una ficha nueva por cada sobrante.

Los criterios de ingreso, vinculaciones y recuperaciones son criterios de integración con P3 e Inventario. P1 define la ficha y este contrato; no implementa por sí solo los movimientos.

## 12. Pendientes explícitos para completar el alcance

- **P3 e Inventario:** concretar el registro manual «Desde pedido», las unidades de las cantidades recibidas, la relación con detalles cerrados, las marcas de catalogación e ingreso, cantidades ingresadas y tratamiento de recepciones reabiertas o recuperaciones posteriores.
- **Implementación de P2:** completar el diseño definitivo y dimensiones de etiquetas, y seleccionar/verificar la impresora y el lector. Mientras tanto se utiliza la plantilla provisional. La numeración GS1 debe estar disponible para asignar EAN-13 comerciales definitivos; su ausencia no bloquea el registro de fichas.

La elección de EAN-13 y Code 128, la consulta de códigos desde su relación con la presentación, los permisos y la protección tras emisión ya están definidos en P2; no se reabren como decisiones pendientes.

Estos pendientes no cambian las decisiones sobre productos independientes, presentaciones, precios propios por presentación, registro anticipado y ausencia de historial de códigos del proveedor o carga masiva en Catálogo.
