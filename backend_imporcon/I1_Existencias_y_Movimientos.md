# I1 — Existencias y movimientos

**Módulo del proyecto:** Control de Inventario  
**Nombre en el menú:** Inventario  
**Proyecto:** Sistema web para IMPORCON S.R.L.  
**Versión:** 1.0 — Documento para revisión, 1 de octubre de 2026

Este prompt reúne las decisiones acordadas para I1. El modelo de datos es una propuesta técnica para implementarlas; no sustituye las tablas compartidas de otros módulos. Las conexiones pendientes se delimitan al final y no deben resolverse agregando procesos por suposición.

## 1. Contexto y rol

Eres un experto en desarrollo de software encargado de implementar las existencias y los movimientos del Módulo de Control de Inventario de IMPORCON S.R.L., importadora de artículos de fiesta de Santa Cruz, Bolivia.

Utiliza Django, Django REST Framework, PostgreSQL y Angular con TypeScript y Tailwind CSS, respetando la arquitectura y el módulo de seguridad existentes. Mantén una solución proporcionada a un proyecto de grado desarrollado por una sola persona.

IMPORCON comienza desde procesos manuales, sin códigos de barras propios ni inventario actualizado. La puesta en marcha será gradual por producto. Las compras nuevas provienen exclusivamente de China y se gestionan mediante Abastecimiento.

La empresa utiliza un solo predio con varios ambientes y estructuras de almacenamiento. Necesita conocer el total de cada producto y dónde encontrarlo, sin controlar cantidades por estante o espacio.

## 2. Objetivo y conceptos

Mantener existencias confiables por producto mediante movimientos identificables, conversiones explícitas y prevención de duplicados.

- **Producto:** ficha definida en P1; cada color, tamaño o diseño diferente constituye un producto independiente.
- **Presentación:** unidad base, paquete, docena, caja u otra presentación definida en P1. No crear variantes ni una segunda estructura de empaques.
- **Unidad base:** unidad de control definida para cada producto. Puede ser pieza, bolsita o set completo según su manejo real.
- **Stock total:** cantidad del producto expresada en su unidad base. No se divide entre sus presentaciones ni sus ubicaciones.
- **Movimiento:** entrada o salida confirmada que incrementa o disminuye ese total, con origen y responsable.
- **Ubicación informativa:** referencia física para encontrar el producto; no contiene un saldo propio.

Crear una ficha, asignar códigos, imprimir etiquetas o modificar ubicaciones nunca genera existencias.

## 3. Alcance y límites

### Incluye

- Consulta de existencias por producto e historial de movimientos.
- Apertura gradual del inventario mediante stock inicial confirmado por producto.
- Conversión de presentaciones a la unidad base.
- Registro centralizado de entradas solicitadas por P3 y salidas solicitadas por Ventas.
- Validación de stock suficiente, permisos, concurrencia y duplicados.
- Stock mínimo manual y opcional.
- Gestión de zonas, estructuras y posiciones; asociación de varias ubicaciones a un producto.
- Accesos desde Catálogo a los procedimientos de Inventario.

### No incluye

- Cantidades por ubicación, transferencias entre estantes ni múltiples almacenes.
- Seguimiento individual de cajas, paquetes abiertos/cerrados o contenido de bultos mixtos.
- Gestión de muestras: los ejemplares exclusivamente de exhibición quedan fuera del conteo comercial.
- Compras nacionales, costeo, valoración monetaria, pagos o tipo de cambio.
- Reservas, preparación de pedidos de venta ni un proceso independiente de devoluciones.
- Generación o corrección de códigos de barras, definidas en P2.
- Formularios de ajustes, mermas y correcciones posteriores, definidos en I2.
- Alertas por correo o pronósticos: corresponden a Reportes y Notificaciones y Apoyo a la Toma de Decisiones.

## 4. Flujo desde Catálogo e Inventario

La ficha se crea una sola vez en Catálogo. Inventario utiliza el mismo producto y sus presentaciones; no exige registrarlos nuevamente.

Desde la ficha de Catálogo, la Administradora puede iniciar:

| Acción | Comportamiento |
|---|---|
| Registrar stock inicial | Abre el formulario de apertura de ese producto si sigue pendiente. |
| Ingresar mercadería | Abre el flujo de P3 vinculado a Abastecimiento. |
| Configurar inventario | Permite gestionar ubicaciones y stock mínimo del producto. |
| Ver inventario | Consulta existencias e historial del mismo producto. |

Los formularios pueden abrirse como panel o pantalla vinculada. Usan una sola lógica y API de Inventario, aunque la acción comience desde Catálogo. No duplicar campos, movimientos ni formularios con reglas diferentes.

La ficha de Catálogo puede mostrar existencias, stock mínimo y ubicaciones en consulta. Guardar su información descriptiva no confirma una apertura ni una entrada.

## 5. Stock inicial y puesta en marcha gradual

### 5.1 Producto pendiente

Se permite crear productos sin código de barras, precio, fotografía, ubicación ni recepción. Mientras no se confirme su apertura, mostrar **«Stock inicial pendiente»**; no presentar un cero como cantidad conocida.

La Administradora puede completar sus datos y ubicaciones. Antes del primer movimiento operativo de entrada o salida, debe confirmar el saldo inicial. Este requisito se aplica por producto, sin bloquear la preparación de fichas, pedidos o recepciones de otros productos.

El código del proveedor no identifica permanentemente la ficha y no se exige para la apertura. Sus referencias permanecen en las líneas de Abastecimiento. Asignar o corregir un código propio mediante P2 no cambia el producto ni sus existencias.

### 5.2 Confirmación de apertura

1. Seleccionar el producto desde Catálogo o Inventario.
2. Contar la mercadería comercial existente en todos los lugares donde se encuentre.
3. Introducir cantidades mediante presentaciones conocidas. Se pueden usar varias filas si el conteo incluye, por ejemplo, cajas completas y bolsas sueltas.
4. Mostrar equivalencias y total en la unidad base para revisión.
5. Confirmar una sola apertura, conservando responsable, fecha y cantidades aplicadas.

Las filas deben representar cantidades distintas: no contar las bolsas dentro de una caja y sumar también esa misma caja. No se guardan cantidades por ubicación.

Si no existen unidades físicas, permitir confirmar expresamente un saldo inicial de cero. Esto distingue la ausencia comprobada de mercadería de un conteo todavía pendiente. La confirmación de cero también queda registrada.

La apertura no exige inventar pedidos, proveedores ni recepciones históricos. Si el total es positivo, genera los movimientos de entrada correspondientes. Una confirmación de cero no requiere un movimiento ficticio de cantidad positiva.

### 5.3 Separación de nuevas recepciones

Antes de contar, identificar qué mercadería pertenece al saldo de apertura y cuál se ingresará mediante P3. Las unidades destinadas a un ingreso pendiente por recepción no deben incluirse también en el stock inicial.

Evitar movimientos del producto mientras se cuenta o conciliarlos antes de confirmar. No registrar una cantidad tomada en un momento anterior como si siguiera siendo actual sin revisarla.

Una vez confirmada la apertura, desaparece la acción de volver a registrar stock inicial. Los conteos posteriores y errores se resuelven mediante I2, conservando el historial.

## 6. Cantidades, entradas y salidas

### 6.1 Conversiones

La cantidad de una operación se expresa con una presentación y un entero positivo. La equivalencia se obtiene de los campos numéricos de P1 y se multiplica hasta llegar a la unidad base.

Ejemplo: si la base es bolsa y una caja contiene 100 bolsas, ingresar 3 cajas equivale a 300 bolsas. Vender 20 bolsas deja 280 bolsas. Ese saldo no demuestra cuántas cajas cerradas existen.

Se pueden mostrar equivalencias como ayuda, sin tratarlas como existencias independientes ni interpretarlas como empaques físicos disponibles. No deducir cantidades desde nombres o comentarios.

Cada movimiento conserva la presentación, el factor utilizado y la cantidad base resultante. Los cambios posteriores de texto o precio no alteran esos valores históricos. Respetar la protección de contenido de presentaciones usadas o con etiquetas emitidas, definida en P1/P2.

### 6.2 Entradas desde Abastecimiento

P3 identifica producto y presentación, revisa cantidades utilizables y solicita la entrada. Inventario verifica el contrato y registra el movimiento.

- Se requiere apertura confirmada y recepción finalizada.
- Solo se ingresan cantidades identificadas, convertibles y autorizadas por P3.
- El pedido permanece `confirmado`; no se exige un estado de pedido `recibido` o `cerrado`.
- Una línea `en_bodega` o `no_entregada` no autoriza entrada de ese contenedor.
- No ofrecer una entrada manual libre que evite la revisión de P3.
- Conservar referencia al ingreso concreto y sus detalles, no solamente al pedido.
- Las cantidades desconocidas no se convierten en cero ni se estiman automáticamente.

Una recuperación ya incluida en la cantidad utilizable no se suma nuevamente. Ejemplo: 100 piezas esperadas, 20 afectadas y 5 recuperadas permiten 85 utilizables bajo esos supuestos, no 90. P3 e I2 determinarán las diferencias pendientes cuando ya existan entradas.

### 6.3 Salidas desde Ventas

Ventas solicita una salida con producto, presentación, cantidad y referencia estable de la operación que corresponde descontar. Inventario valida el stock y registra la disminución una sola vez.

Seleccionar un producto, escanear o guardar un borrador no descuenta existencias. El evento de confirmación que desencadena la salida se definirá en el prompt de Ventas. No inventar un flujo de facturación, reservas o despacho en I1.

Rechazar salidas superiores al saldo, incluso si provienen de solicitudes simultáneas. Si no hay stock suficiente, informar producto, cantidad solicitada y saldo disponible. No permitir stock negativo ni una excepción manual que eluda esta regla.

### 6.4 Escaneo y correcciones

El escaneo identifica la presentación mediante P2. Se revisan cantidades y se confirma una operación autorizada antes de cambiar existencias. Imprimir diez etiquetas, reimprimir o escanear varias veces un código compartido no demuestra que existan diez cajas distintas.

Los movimientos confirmados no se sobrescriben ni se eliminan. I2 definirá movimientos de corrección vinculados a los originales, con dirección y motivo. Esta sección proporciona la lógica común, sin crear un formulario genérico de ajuste libre.

## 7. Ubicaciones informativas

### 7.1 Nomenclatura y estructura

| Nivel | Representa | Ejemplo |
|---|---|---|
| Zona de almacenamiento | Un ambiente físico, independientemente de que sea galpón, habitación u oficina. | Z01 |
| Estructura de almacenamiento | Un estante o estructura de pallets dentro de una zona. | E03 |
| Posición, opcional | Nivel, compartimento o superficie de apoyo de una estructura. | P02 |

Ejemplo visible: **Zona Z02 → Estructura E03 → Posición P02**, referencia `Z02-E03-P02`.

Los nombres y las descripciones ayudan a reconocer el lugar real. Se recomienda rotular físicamente con las mismas referencias. No incorporar un sistema adicional de códigos de barras para ubicaciones.

La Administradora puede agregar zonas, estructuras y posiciones según crezca el almacenamiento. No hay número fijo de estructuras o posiciones. En una estructura de pallets, P01, P02 y P03 pueden describir los compartimentos y su superficie superior. Numerarlas de abajo hacia arriba cuando corresponda.

Se puede asignar una estructura completa sin indicar posición. No exigir pasillos, dimensiones, planos ni clasificación física por tipo de producto.

### 7.2 Asociación con productos

- Un producto puede tener varias ubicaciones; una ubicación puede contener varios productos.
- Seleccionar registros existentes, evitando escribir cada vez una dirección libre.
- Se puede asignar una estructura o una posición. No asignar simultáneamente ambas para describir el mismo lugar del producto.
- Al reorganizar, agregar o retirar asociaciones según dónde quede mercadería. Esto no cambia stock ni genera traslados.
- Si falta la información, mostrar «Ubicación pendiente»; no bloquear apertura o ingresos por este motivo.
- No borrar automáticamente ubicaciones al llegar el stock a cero. Se conservan como referencias de almacenamiento, sin afirmar que haya mercadería allí.
- Para desactivar una ubicación, retirar o reasignar sus asociaciones vigentes y resolver sus descendientes activos; no dejar referencias operativas ocultas.

No crear tablas de saldo por ubicación ni solicitar cantidades al asociar un lugar.

## 8. Stock mínimo

La Administradora establece un mínimo opcional por producto, expresado en su unidad base. Puede modificarlo desde Inventario o desde el acceso «Configurar inventario» de Catálogo.

Propuesta de regla técnica: aceptar enteros mayores o iguales a cero; nulo significa «Sin mínimo definido». Cuando el inventario está iniciado y el stock es menor o igual al mínimo, marcar visualmente «En mínimo o por debajo». No evaluar esta condición sobre un producto con apertura pendiente.

El mínimo es manual y no se calcula mediante precios, estacionalidad o pronósticos. Reportes y Notificaciones podrá consultar la condición; I1 no envía avisos externos ni genera pedidos de compra.

## 9. Modelo de datos propuesto

Reutilizar `producto`, `presentacion_producto`, usuarios y códigos de P1/P2. Los nombres siguientes son una propuesta, ajustable a las convenciones existentes sin cambiar las reglas.

### `configuracion_inventario`

| Campo | Regla |
|---|---|
| producto_id | Relación única con producto. |
| stock_minimo_base | Entero no negativo, opcional. |
| operacion_apertura_id | Relación única y opcional con la operación de apertura; nulo mientras esté pendiente. |

El estado iniciado se obtiene de la apertura confirmada, sin mantener indicadores contradictorios. La configuración debe existir antes de operar sobre el producto. Puede crearse con la ficha sin generar movimientos.

### `ubicacion`

| Campo | Regla |
|---|---|
| id | Identificador técnico. |
| tipo | `zona`, `estructura` o `posicion`. |
| padre_id | Nulo para zona; zona para estructura; estructura para posición. |
| codigo | Segmento de referencia, por ejemplo Z02, E03 o P02. |
| nombre / descripcion | Nombre legible y descripción opcional del lugar físico. |
| activo | Controla nuevas asignaciones. |

Código único entre elementos del mismo padre y zonas únicas entre sí. Construir la referencia completa desde los segmentos. No permitir ciclos ni niveles adicionales. No cambiar arbitrariamente referencias ya rotuladas; permitir corregir sus descripciones.

### `producto_ubicacion`

`producto_id`, `ubicacion_id`; combinación única. Solo estructuras o posiciones asignables. No contiene cantidad.

### `operacion_inventario`

| Campo | Regla |
|---|---|
| id | Identificador de la confirmación. |
| tipo | `apertura`, `ingreso_recepcion`, `salida_venta`; I2 añadirá los tipos de corrección necesarios. |
| origen / referencia_origen | Identifican de manera estable la operación concreta que solicita el movimiento. |
| clave_idempotencia | Única; un reintento de la misma confirmación no crea otra operación. |
| responsable_id / fecha_confirmacion | Usuario autorizado y fecha/hora del servidor. |
| motivo | Opcional en operaciones normales; requerido para correcciones según I2. |

Guardar aquí solo operaciones confirmadas. La apertura en cero se registra como operación sin movimientos. Las referencias deben ser resolubles al documento de origen; P3 y Ventas concretarán sus relaciones, usando claves foráneas cuando existan los modelos.

### `movimiento_inventario`

| Campo | Regla |
|---|---|
| id / operacion_id | Identificador y operación propietaria. |
| producto_id / presentacion_id | Producto y presentación del mismo producto. |
| direccion | `entrada` o `salida`. |
| cantidad_presentacion | Entero positivo. |
| factor_base_aplicado | Equivalencia histórica, entera positiva. |
| cantidad_base | Cantidad por factor; entero positivo validado por backend. |
| referencia_detalle_origen | Referencia al detalle concreto del ingreso o salida. |

La dirección determina el signo. Para un producto iniciado: stock = suma de entradas en base − suma de salidas en base. No guardar otro stock editable en Catálogo. Para este alcance puede calcularse el saldo desde los movimientos indexados; cualquier optimización posterior debe conservar esa misma fuente de verdad.

## 10. Consistencia, permisos y prevención de duplicados

- Validar en backend; no confiar en factores, saldos, referencias o permisos enviados por el navegador.
- Guardar operación, movimientos y apertura, cuando corresponda, dentro de una transacción: todo se confirma o nada se aplica.
- Bloquear transaccionalmente la configuración de los productos afectados mientras se comprueba y modifica el saldo. Procesar múltiples productos en orden estable para controlar concurrencia.
- Impedir dos aperturas para el mismo producto, aunque lleguen solicitudes simultáneas.
- Usar tanto clave de idempotencia como unicidad del origen concreto. Una solicitud repetida devuelve el resultado existente; la misma clave con datos distintos produce un error.
- No usar solo pedido o línea como clave única: una línea puede tener ingresos posteriores legítimos. P3 debe identificar cada ingreso y controlar su cantidad acumulada autorizada; un reintento de ese ingreso no es una entrada nueva.
- Validar coherencia entre tipo, dirección, presentación y origen. No exponer una API de movimientos arbitrarios que evite los procedimientos autorizados.
- Conservar historial al desactivar productos y presentaciones. Las correcciones de referencias inactivas se realizarán por I2, no reactivándolas silenciosamente.
- La Administradora confirma aperturas e ingresos y administra mínimo y ubicaciones. El Encargado no recibe permisos operativos de Inventario por este prompt; conserva la consulta autorizada de Catálogo y sus permisos independientes de Recepción.
- La referencia de precios e historial de compras es exclusiva de la Administradora. Se consulta desde las recepciones y líneas de Abastecimiento; Inventario no guarda ni sobrescribe un costo único del producto.
- Las salidas iniciadas desde Ventas requieren la autorización de ese módulo. No otorgar permisos de Ventas desde I1.

## 11. Pantallas

1. **Existencias:** búsqueda por producto o código mediante P2, filtros por ubicación, apertura pendiente y condición de mínimo; paginación. Mostrar cantidad base y unidad junto al valor.
2. **Detalle de inventario:** saldo, estado de apertura, mínimo, ubicaciones e historial con acceso a sus referencias de origen. Para la Administradora incluye la última compra por fecha real de recepción y el historial de pedidos, cantidades y precios originales como referencia de solo lectura; no los presenta como costo real importado.
3. **Formulario de stock inicial:** presentaciones, cantidades, total convertido y confirmación; reutilizado desde Catálogo.
4. **Configuración del producto:** mínimo y ubicaciones, también accesible desde Catálogo.
5. **Ubicaciones:** mantenimiento de zonas, estructuras y posiciones.

No agregar pantallas para compras nacionales, muestras o movimientos manuales sin origen.

## 12. Criterios de aceptación

1. Crear una ficha sin código de barras permite completar ubicaciones y abrir inventario; no genera stock por sí solo.
2. Un producto sin apertura muestra «Stock inicial pendiente» y no un saldo cero confirmado.
3. La Administradora puede confirmar una apertura positiva o explícitamente en cero, una sola vez.
4. El stock inicial puede iniciarse desde Catálogo y no exige un pedido histórico.
5. Contar 2 cajas de 100 bolsas y 15 bolsas adicionales produce 215 bolsas, sin contar de nuevo el contenido de esas cajas.
6. Asignar o corregir códigos mediante P2 no cambia existencias ni rompe el vínculo con movimientos anteriores.
7. Un ingreso de P3 exige recepción finalizada y apertura del producto; no se registra por catalogar o imprimir etiquetas.
8. Dos solicitudes repetidas del mismo ingreso producen una sola entrada, incluso con concurrencia.
9. Dos salidas simultáneas no pueden consumir juntas más stock del disponible.
10. Una operación con varios productos falla completa si alguna línea no supera las validaciones.
11. Las equivalencias históricas permanecen aunque cambien datos permitidos de la ficha.
12. Un producto puede asociarse a varias estructuras o posiciones, compartidas con otros productos, sin cantidades por ubicación.
13. Cambiar ubicaciones no modifica el saldo ni crea movimientos.
14. El mínimo es opcional y manual; no genera pedidos ni notificaciones externas en I1.
15. El backend rechaza operaciones del Encargado que no estén autorizadas, aunque intente invocarlas directamente.
16. Los movimientos confirmados no se borran ni sobrescriben para corregir diferencias.

## 13. Conexiones y siguientes prompts

| Prompt o módulo | Responsabilidad compartida |
|---|---|
| P1 — Catálogo | Mantiene fichas, presentaciones y equivalencias. Integra accesos a apertura y configuración sin duplicar lógica de stock. |
| P2 — Códigos y etiquetas | Resuelve códigos a presentaciones; conserva la identidad al asignarlos o corregirlos. |
| P3 — Catalogación e ingreso | Define relaciones con detalles confirmados, cantidades utilizables, ingreso concreto y saldo pendiente de ingresar. Solicita movimientos a I1. |
| I2 — Conteos, ajustes y correcciones | Define ajustes y tratamiento de recepciones reabiertas o recuperaciones posteriores. Modifica existencias mediante movimientos trazables. |
| Ventas | Define el evento que confirma la salida y sus procedimientos de anulación o devolución, si se incluyen; evita descontar por borradores. |
| Reportes y Notificaciones | Consulta stock, mínimos y estado de apertura, distinguiendo cantidades pendientes de cantidades verificadas. |

Antes de habilitar entradas o salidas reales desde módulos todavía no definidos, completar sus contratos. No simular una integración mediante una entrada libre. Al finalizar P3 e I2, revisar las conexiones de Abastecimiento y actualizar los accesos de P1 sin modificar las decisiones acordadas sobre catálogo, códigos y empaques.
