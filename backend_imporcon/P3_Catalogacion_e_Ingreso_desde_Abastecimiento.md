# P3 — Catalogación e ingreso desde Abastecimiento

> **Regla vigente (13 de octubre de 2026):** Recepción queda cerrada al finalizar y no se reabre. Una rectificación administrativa anterior al ingreso devuelve la catalogación relacionada a `en_revision`; después del ingreso, el error se compensa desde Inventario sin modificar Recepción. Esta regla reemplaza las referencias posteriores a recepciones reabiertas.

**Módulo del proyecto:** Gestión de Productos  
**Nombre en el menú:** Catálogo  
**Proyecto:** Sistema web para IMPORCON S.R.L.  
**Versión:** 1.0 — Documento para revisión, 1 de octubre de 2026

Este documento consolida el flujo acordado. Las tablas son una propuesta técnica; deben integrarse con P1, P2, I1 y los tres prompts de Abastecimiento, sin duplicar sus modelos. La forma exacta de las filas de productos agrupados debe contrastarse con una muestra real del Excel; no inventar columnas ni interpretar descripciones automáticamente.

## 1. Contexto y rol

Eres un experto en desarrollo de software encargado de implementar la conexión entre Catálogo, Abastecimiento e Inventario de IMPORCON S.R.L., importadora de artículos de fiesta de Santa Cruz, Bolivia.

Utiliza Django, Django REST Framework, PostgreSQL y Angular con TypeScript y Tailwind CSS, respetando el módulo de seguridad y las convenciones existentes. Mantén una solución manejable para un proyecto de grado individual.

La empresa recibe el Excel del agente cuando la mercadería está por embarcar o ya sale de China. Los detalles definitivos se importan exclusivamente en Abastecimiento. Catálogo consulta esos registros; no vuelve a subir el archivo.

La dueña identifica y registra los productos manualmente. Puede crear fichas antes de recibir la mercadería, incluso sin código de barras. Las entradas de stock se confirman después de finalizar la recepción y corresponden solamente a cantidades utilizables.

## 2. Objetivo

Permitir que la Administradora busque un pedido desde Catálogo, consulte sus detalles y su recepción como referencia, cree o seleccione los productos correspondientes y confirme el ingreso de cantidades sanas mediante Inventario.

Distinguir dos acciones:

- **Catalogar:** confirmar qué ficha y presentación representan la mercadería del detalle importado. No modifica stock.
- **Ingresar stock:** confirmar la cantidad utilizable y solicitar una entrada a I1. No crea automáticamente una ficha.

Las marcas resultantes deben verse también en Abastecimiento, sin editar los datos originales del Excel ni cambiar el estado del pedido.

## 3. Alcance y límites

### Incluye

- Acceso «Desde pedido» en Catálogo; búsqueda de pedidos y sus detalles definitivos.
- Consulta de datos originales, recepción, conteos e incidencias.
- Vinculación manual con productos existentes y creación manual de fichas mediante P1.
- Identificación del producto; para detalles `PCS`, el sistema toma automáticamente
  su presentación base y aplica la relación `1 PCS = 1 unidad base`.
- Identificación individual de productos transportados en cajas compartidas.
- Desglose manual cuando un detalle represente realmente varios productos.
- Un ingreso normal por producto vinculado al detalle y recepción, con su cantidad utilizable completa.
- Marcas de catalogación e ingreso, historial y prevención de duplicados.

### No incluye

- Autocompletar nombre, categoría, presentaciones o precios desde descripciones del pedido.
- Crear, fusionar o identificar definitivamente productos por parecido de texto o por código del proveedor.
- Otro importador de Excel o carga masiva de fichas.
- Crear productos al registrar daños o al finalizar Recepción.
- Un formulario paralelo para registrar daños o una lista independiente de «productos sanos».
- Costeo, pagos, tipo de cambio, compras nacionales o envío de documentos al agente.
- Seguimiento de cada caja física, productos compuestos para cajas mixtas ni obligación de reempacar.
- División voluntaria del ingreso de un mismo vínculo en varias entregas parciales.
- Ventas, despachos, reservas ni formularios de ajustes de I2.

## 4. Buscar un pedido y consultar sus detalles

Desde Catálogo, la Administradora pulsa **«Desde pedido»**, busca por la referencia disponible del pedido y lo selecciona. Esta bandeja muestra únicamente los detalles **«Por catalogar»**. Después de confirmar la relación, el detalle sale de esta bandeja y se informa **«Producto registrado correctamente»**.

Los productos ya registrados que todavía no modificaron existencias se consultan en **Inventario → Pendientes de ingreso**. Esta separación evita presentar una ficha registrada como si su mercadería ya hubiera ingresado físicamente al inventario.

Mostrar cada detalle definitivo importado por separado. No fusionar filas por compartir código del proveedor, producto o presentación. Conservar el acceso a su procedencia y a la solicitud original, sin sumar ambas como mercadería.

La lista utiliza `linea_pedido.es_detalle_excel = true`. Las solicitudes originales son contexto; no crean otra oportunidad de ingreso. Las solicitudes sin respuesta pueden consultarse como informativas, sin inventarles un detalle importado.

Al seleccionar un detalle, mostrar un bloque de solo lectura con los datos disponibles:

- Pedido y descripción original.
- Código de ítem del proveedor y proveedor identificado o texto original.
- Cantidad informada y su unidad original.
- Estado de cumplimiento: `embarcada`, `en_bodega` o `no_entregada`.
- Cartones propios o referencia al grupo compartido, claramente diferenciados.
- Precios originales con sus monedas, como referencias de compra, no como precios de venta.
- Recepción asociada, su estado e incidencias relacionadas; pendientes sin producto identificado en un bloque separado.

No rellenar silenciosamente el formulario de producto con estos datos. Seleccionar una ficha existente sí permite consultar sus datos ya registrados, sin exigir reescribirlos.

## 5. Catalogar: producto existente o nuevo

### 5.1 Vincular producto existente

La Administradora busca y selecciona la ficha y la presentación correcta. Un código propio puede ayudar a encontrarla mediante P2, pero la relación se confirma expresamente. El código cambiante del proveedor no determina la identidad.

Si existe el producto pero falta la presentación necesaria, permitir crearla mediante las reglas y permisos de P1. No cambiar el contenido de otra presentación usada o con etiquetas comprometidas para adaptarla al pedido.

### 5.2 Registrar producto nuevo

Abrir el formulario de P1 y completar manualmente nombre, clasificación, unidad base y demás datos conocidos. La información del pedido permanece visible como referencia.

No exigir recepción, código de barras, fotografía o precio de venta para crear la ficha. La falta de precio mantiene la restricción de venta definida en P1, pero no impide catalogar ni ingresar mercadería.

Después de guardar, confirmar la relación con el detalle seleccionado. Si la relación no se confirma, guardar solamente la ficha no debe marcar el detalle como catalogado.

### 5.3 Confirmación de la relación

Guardar la vinculación fuera de `linea_pedido`, con usuario y fecha. No sobrescribir el producto de la solicitud original ni copiarlo automáticamente a todos sus detalles.

La bandeja «Desde pedido» se habilita únicamente después de finalizar la recepción. Así, la identificación trabaja con los detalles definitivos y las incidencias ya registradas. Los detalles `en_bodega` o `no_entregada` no se ofrecen para catalogación ni habilitan una entrada de este contenedor.

Antes de un ingreso, permitir corregir relaciones con motivo e historial. Después de ingresar, impedir cambiar silenciosamente el producto, la presentación o el alcance de la relación; cualquier corrección debe conciliar también sus movimientos mediante I2.

## 6. Cajas compartidas y detalles con varios productos

### 6.1 Varios detalles comparten cartones

Si el Excel contiene una línea por producto y varias comparten `grupo_carton`, catalogar cada línea por separado. Los cartones se cuentan una sola vez en Abastecimiento; no atribuir toda la caja a cada producto.

Ejemplo: una caja contiene 40 platos rojos, 30 platos azules y 50 vasos verdes. Cada producto se vincula a su ficha y recibe sus propias cantidades. No ingresar «una caja» de cada producto.

Una presentación comercial «Caja» de P1 representa una cantidad definida del mismo producto. Una caja de transporte compartida no se convierte por ello en esa presentación. No exigir separar físicamente los productos para catalogarlos.

### 6.2 Un detalle representa varios productos

Permitir **«Desglosar en productos»** únicamente cuando la información real lo requiera. Crear relaciones independientes con las fichas y presentaciones, conservando un único detalle original.

- Registrar manualmente cuánto del detalle corresponde a cada producto cuando se conozca.
- No distribuir automáticamente cantidades por partes iguales, colores, precios o descripciones.
- No copiar la cantidad completa del detalle a cada producto.
- Confirmar que la identificación del detalle está completa antes de marcarlo como totalmente catalogado o habilitar sus ingresos.
- Si las cantidades aún se desconocen, conservarlas pendientes: se puede identificar el producto sin inventar su cantidad.

Cuando exista una unidad original común y compatible, comprobar que la distribución cubre la cantidad del detalle sin duplicarla. No sumar unidades base de productos distintos como si siempre fueran comparables.

Si el detalle solo informa una caja mixta, el número de cajas no permite deducir cuántos platos o vasos contiene. Las cantidades por producto requieren identificación y verificación manual documentada. Mostrar que el cuadre por contenido fue manual; no presentarlo como una conversión automática demostrada por el Excel.

## 7. Revisar las cantidades utilizables

### 7.1 Información de Recepción

Recepción mantiene conteos de cajas e incidencias; no obliga a abrir y contar cada caja. P3 usa el detalle definitivo del Excel, las conversiones confirmadas, las excepciones registradas y la revisión de la Administradora. No afirmar que hubo un conteo físico por pieza cuando no existió.

Mostrar, siempre con su unidad:

- Cantidad de referencia del detalle y cantidad normalizada por producto.
- Faltantes o daños conocidos, recuperaciones y pérdidas netas.
- Cantidad utilizable para el ingreso.
- Datos desconocidos o pendientes de atribución.

La Administradora introduce y confirma la cantidad sana. El sistema verifica su coherencia con la recepción y el desglose; no autoriza una cantidad diferente únicamente porque se escribió manualmente.

Si aparece una discrepancia física o una incidencia omitida, dirigir al procedimiento de Recepción para corregirla y volver a finalizar cuando corresponda. No editar sus incidencias desde un registro paralelo en Catálogo.

### 7.2 Unidades y pérdidas

Usar equivalencias numéricas de P1, aceptadas expresamente para interpretar la unidad del documento. Conservar esa conversión y su origen para explicar el ingreso; no interpretar abreviaturas o nombres automáticamente.

Los campos históricos `piezas_afectadas` y `piezas_recuperadas` de Recepción no equivalen automáticamente a cualquier unidad base. Confirmar a qué unidad o presentación corresponden antes de descontarlos. Si no existe una conversión válida, la cantidad utilizable sigue pendiente.

En incidencias vigentes con cantidades conocidas, pérdida neta = afectadas − recuperadas. Excluir las anuladas. El estado de resolución de una incidencia no modifica por sí solo la pérdida.

Ejemplo: 100 piezas de referencia, 20 afectadas y 5 recuperadas dan 15 perdidas y 85 utilizables, si las unidades son compatibles y no existen otras diferencias. No ingresar 85 y sumar de nuevo las mismas 5 recuperadas.

Evitar descontar dos veces las mismas unidades por incidencias superpuestas. Una distribución de incidencia entre varios productos debe conservar su origen, sus cantidades y su conversión, sin duplicar el total afectado.

### 7.3 Incertidumbres y cantidades cero

Una recepción puede estar finalizada con incidencias pendientes de resolución comercial. Eso no impide ingresar una cantidad utilizable ya conocida.

En cambio, un faltante sin identificar o daños sin cantidades conocidas no equivalen a pérdida cero. No habilitar el ingreso de un producto potencialmente afectado hasta determinar su cantidad.

Se pueden ingresar otros productos si está documentado que esa incertidumbre no los afecta. Cuando no sea posible delimitar qué productos están afectados, mantener pendientes los candidatos; no dar por sanas todas las líneas sin incidencia vinculada. La Administradora debe aclararlo mediante la revisión de Recepción, con evidencia o conteo registrado.

Si se verifica que no existe cantidad utilizable, mostrar **«Sin cantidad utilizable»** y conservar la revisión. No crear una entrada de stock de cero ni mostrar «Stock ingresado» como si hubiera ocurrido una entrada.

## 8. Confirmar el ingreso desde Catálogo

### 8.1 Condiciones

Habilitar **«Confirmar ingreso»** solamente cuando:

- La Administradora esté autorizada.
- La catalogación del detalle esté confirmada y la relación sea válida.
- El detalle sea `embarcada` y pertenezca a la recepción seleccionada.
- La recepción esté `finalizada` y no haya cambiado desde la revisión.
- El producto tenga apertura de inventario confirmada según I1.
- La cantidad utilizable esté identificada, sea positiva y compatible con la presentación.
- No exista otro ingreso normal confirmado para esa misma relación y recepción.

Si falta apertura, ofrecer el acceso de I1 para registrarla. El stock inicial no debe incluir las mismas unidades que se ingresarán desde esta recepción. No convertir un ingreso por recepción en apertura para eludir el control.

### 8.2 Operación

La dueña puede trabajar unos productos hoy y otros después. Para cada relación confirma de una vez toda la cantidad utilizable verificada. No ofrecer un campo para fraccionar voluntariamente esa cantidad en ingresos sucesivos ni una pantalla «60 ingresados / 40 pendientes».

Los detalles definitivos importados por IMPORCON se expresan en `PCS`. Al identificar
el producto, la cantidad original se vincula automáticamente con su presentación
base; el usuario no vuelve a seleccionar presentación ni reescribe la cantidad.
Las presentaciones secundarias continúan disponibles para ventas, precios, códigos y
consulta de inventario, pero no modifican este ingreso desde pedido.

Las cantidades afectadas y recuperadas son de solo lectura y proceden de Recepción.
Cuando pertenecen a la línea y están determinadas, P3 calcula automáticamente la
pérdida neta y la cantidad utilizable. Si falta una cantidad, se bloquea la
confirmación y la corrección debe realizarse en Recepción.

Mostrar un resumen de producto, recepción, cantidades, equivalencias y total base antes de confirmar. P3 solicita la entrada a la lógica de I1; no modifica un campo de stock directamente.

Guardar la revisión aplicada, la referencia de origen y la operación de Inventario en una única transacción. Si falla algún paso, no dejar la marca de ingreso sin sus movimientos ni movimientos sin su referencia.

### 8.3 Reintentos y cambios posteriores

Un doble clic, reintento o nueva clave del navegador no autoriza otra entrada del mismo origen. Utilizar la restricción única del ingreso normal y la idempotencia de I1.

Reabrir o volver a finalizar la recepción no elimina el ingreso anterior ni permite repetirlo. Si cambian cantidades o su atribución, mostrar **«Requiere conciliación»**; I2 definirá el ajuste de la diferencia.

Una recuperación posterior tampoco habilita a ingresar todo otra vez. Conservar su relación con la recepción y corregir solamente la diferencia mediante I2. Actualizar únicamente la nota o resolución de una incidencia, sin efecto cuantitativo, no exige modificar stock.

## 9. Marcas visibles en Catálogo y Abastecimiento

| Marca | Significado |
|---|---|
| Por catalogar / Catalogación en revisión | Falta confirmar la identificación completa del detalle. |
| ✓ Catalogado | Todas sus relaciones necesarias están confirmadas, con ficha y presentación. |
| Pendiente de ingreso | Hay una relación catalogada sin entrada; mostrar la causa si falta recepción, apertura o cantidades. |
| ✓ Stock ingresado | Existe una entrada confirmada y no hay una corrección cuantitativa pendiente conocida. |
| Sin cantidad utilizable | La revisión confirma cero unidades utilizables; no hubo entrada. |
| No corresponde ingreso en este contenedor | Detalle `en_bodega` o `no_entregada`. |
| Requiere conciliación | Cambió información que puede afectar a cantidades ya ingresadas. |

Cada ingreso permite consultar cantidad y unidad, fecha, responsable y referencia. Las marcas se calculan desde relaciones, revisiones y movimientos; no son casillas que la usuaria activa manualmente.

Si un detalle tiene varios productos, mostrar sus marcas individualmente. La fila general no muestra ingreso completo mientras haya productos pendientes o por conciliar. Si todos fueron atendidos pero alguno tuvo cantidad utilizable cero, mostrar «Detalle atendido» con su desglose, evitando atribuir stock a ese producto.

El pedido permanece `confirmado`. Estas marcas no agregan estados al pedido ni modifican sus cantidades originales.

## 10. Modelo de datos propuesto

Reutilizar `pedido`, `linea_pedido`, `grupo_carton`, `recepcion_contenedor`, `incidencia_recepcion`, productos, presentaciones y operaciones de I1. No duplicar el historial original del proveedor ni las tablas de movimientos.

### `catalogacion_linea`

| Campo | Regla |
|---|---|
| id / linea_pedido_id | Relación única con un detalle definitivo del Excel. |
| estado | `en_revision` o `confirmada`; expresa identificación completa, no ingreso. |
| responsable_confirmacion / fecha_confirmacion | Trazabilidad de la confirmación. |
| observacion | Aclaración del desglose o de la identificación cuando corresponda. |

### `vinculo_catalogo_detalle`

| Campo | Regla |
|---|---|
| id / catalogacion_linea_id | Identificador estable de la relación y su detalle de origen. |
| producto_id / presentacion_id | Ficha y presentación del mismo producto. |
| cantidad_referencia_base | Cantidad atribuida al producto, opcional mientras esté pendiente. |
| contexto_conversion | Cantidad y unidad originales, equivalencia aplicada y explicación de verificación manual cuando sea necesaria. |
| creado_por / fecha_creacion | Trazabilidad. |

Evitar relaciones duplicadas para el mismo producto dentro del detalle; varios productos requieren relaciones distintas. Si un producto figura en diferentes detalles reales, conservar cada origen por separado. No permitir borrar y recrear vínculos para repetir ingresos.

### `distribucion_incidencia_catalogo`

Solo se necesita cuando una incidencia no puede resolverse directamente a un único producto del detalle, o requiere aclarar sus unidades.

Campos: `id`, `incidencia_recepcion_id`, `vinculo_catalogo_detalle_id`, cantidades originales atribuidas, unidad/presentación interpretada, factor aplicado, cantidades afectadas y recuperadas en base, responsable y fecha.

Esta relación explica la atribución; no constituye otra incidencia ni altera sus totales. Validar que las distribuciones no dupliquen pérdidas y cubran el alcance necesario antes de autorizar los ingresos afectados. Si la incidencia cambia, su distribución debe revisarse.

### `ingreso_catalogo`

| Campo | Regla |
|---|---|
| id / vinculo_catalogo_detalle_id / recepcion_id | Origen preciso; combinación única para el ingreso normal. |
| cantidad_utilizable_base | Total verificado al confirmar. Cero solo para dejar constancia de «Sin cantidad utilizable». |
| revision_aplicada | Instantánea de cantidades, conversiones e incidencias relevantes y referencia a la versión de recepción revisada. |
| operacion_inventario_id | Relación única con I1 cuando hubo entrada; nulo para cero utilizable. |
| responsable_id / fecha_confirmacion | Usuario y fecha de la revisión final. |

Las cantidades por presentación se conservan en los movimientos de I1; no crear otro libro de stock. La instantánea sirve como evidencia histórica, no reemplaza los datos actuales de Recepción.

Usar el historial/auditoría existente para cambios de vinculación, desglose y revisión; conservar valores anteriores, responsable, fecha y motivo. I2 relacionará correcciones con el ingreso original sin crear un segundo ingreso normal.

## 11. Reglas técnicas, permisos y pantallas

- La Administradora realiza la catalogación, confirma relaciones, revisa precios mediante P1 e ingresa mercadería. El Encargado no ejecuta estas acciones; sus permisos de conteo e incidencias en Recepción permanecen independientes.
- Validar en backend pertenencia del detalle al pedido y recepción, presentaciones, conversiones, cantidades y permisos.
- Proteger confirmación frente a cambios concurrentes de recepción o catalogación: bloquear/verificar su versión dentro de la transacción. La reapertura debe coordinarse con el mismo control.
- Usar restricciones de unicidad además de deshabilitar botones. No confiar en indicadores enviados por el frontend.
- No alterar cantidades confirmadas de Abastecimiento al vincular fichas; conservar las relaciones separadas y consultables.
- No habilitar ajustes posteriores mediante una entrada libre mientras I2 no esté implementado.

Pantallas necesarias: bandeja «Desde pedido» limitada a productos por catalogar de pedidos confirmados, bandeja «Pendientes de ingreso» en Inventario, panel de
identificación y resumen de confirmación del ingreso. La catalogación comienza al
guardar el producto identificado; no requiere un botón previo. El resumen muestra
cantidad original, afectadas, recuperadas, pérdida neta y utilizable. Reutilizar
formularios de P1, consulta de Recepción y accesos de I1. Mostrar las marcas también
en el detalle de Abastecimiento, sin crear otra pantalla para marcarlas.

## 12. Criterios de aceptación

1. Se busca un pedido desde Catálogo y se consultan sus detalles definitivos sin volver a subir el Excel.
2. Los datos originales se muestran como referencia y no rellenan automáticamente la ficha.
3. Se crea un producto sin código de barras o se selecciona uno existente; guardar la ficha no aumenta stock.
4. Confirmar la relación muestra «✓ Catalogado» también en Abastecimiento.
5. No se suman solicitudes originales con sus detalles ni se fusionan filas por código repetido.
6. Varios productos en una caja se catalogan individualmente, sin atribuirles a todos el contenido completo.
7. Un detalle con varios productos no queda completamente catalogado al identificar solo uno.
8. Un pedido aparece en «Desde pedido» únicamente después de finalizar Recepción; antes de ese momento tampoco se permite catalogarlo mediante la API.
9. El ingreso exige apertura de inventario confirmada y no duplica unidades incluidas en el saldo inicial.
10. Cantidades de daño, faltante y recuperación se convierten a unidades compatibles; datos desconocidos no se toman como cero.
11. Con 100 piezas de referencia, 20 afectadas y 5 recuperadas, se ingresan 85 bajo esos supuestos, una sola vez.
12. Una incidencia pendiente de resolución con pérdida ya determinada no bloquea por sí sola el ingreso; una cantidad potencialmente afectada e indeterminada sí permanece pendiente.
13. No se ingresan cantidades de detalles `en_bodega` o `no_entregada` para ese contenedor.
14. Doble clic, reintento o solicitud concurrente del mismo ingreso produce una sola operación de Inventario.
15. Una cantidad utilizable cero queda documentada sin movimiento ficticio ni marca engañosa de stock ingresado.
16. Reabrir Recepción no permite repetir entradas; una diferencia relevante se muestra por conciliar y se remite a I2.
17. El Encargado no puede confirmar vinculaciones ni ingresos, incluso invocando directamente la API.

## 13. Conexiones y comprobación documental

- **P1:** conserva identidad, presentaciones y precios; integra «Desde pedido» y los formularios existentes.
- **P2:** resuelve y administra códigos; no exige código para catalogar o ingresar y no convierte etiquetas impresas en existencias.
- **I1:** registra los movimientos, conserva equivalencias, valida apertura, permisos, concurrencia e idempotencia.
- **Abastecimiento:** proporciona detalles originales, grupos compartidos y recepción; consume las marcas de P3 sin cambiar el pedido confirmado.
- **I2:** concreta ajustes, errores de vinculación después del ingreso y conciliación de recepciones corregidas o recuperaciones posteriores.

Antes de cerrar la integración con el importador, contrastar una muestra real del Excel para comprobar si las cajas compartidas contienen detalles separados o filas agrupadas. Este pendiente afecta al mapeo de origen, no cambia el flujo aprobado ni autoriza a inventar datos o crear productos automáticamente.
