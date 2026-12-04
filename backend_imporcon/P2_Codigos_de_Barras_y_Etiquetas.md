# P2 — Identificación, códigos de barras y etiquetas

**Módulo del proyecto:** Gestión de Productos  
**Nombre en el menú:** Catálogo → Códigos y etiquetas  
**Proyecto:** Sistema web para IMPORCON S.R.L.  
**Versión:** 1.0 — borrador para revisión, 1 de octubre de 2026

## 1. Contexto y objetivo

Implementa la identificación y el etiquetado de las presentaciones definidas en P1. Mantén una solución proporcionada al proyecto de grado, con Django, Django REST Framework, Angular y PostgreSQL, reutilizando los permisos del módulo de Seguridad.

Cada color, tamaño o diseño diferente tiene su propia ficha de producto. Una ficha puede tener varias presentaciones: pieza, bolsa, paquete o caja. **El código identifica una presentación, no cada unidad física.**

Se pueden registrar productos, configurar presentaciones, asignar códigos y preparar etiquetas antes de tener un pedido, una recepción o stock. Ninguna de esas acciones genera movimientos de inventario.

## 2. Alcance

- Asignar opcionalmente un EAN-13 autorizado a la presentación base.
- Generar identificadores internos Code 128 para presentaciones no base con contenido fijo de un mismo producto.
- Mostrar las barras y su valor legible en tarjetas, detalle y sección de códigos.
- Buscar por nombre, código y escaneo; identificar producto y presentación.
- Consultar y descargar el EAN-13 como referencia, sin tratarlo como una etiqueta interna de IMPORCON.
- Previsualizar, imprimir, reimprimir y descargar etiquetas internas Code 128, individualmente o por selección.
- Informar presentaciones sin código, códigos desconocidos y presentaciones desactivadas.
- Proteger los identificadores internos y el contenido de las presentaciones cuando sus etiquetas Code 128 ya fueron emitidas.

## 3. Límites

- P1 define productos, presentaciones, contenidos, equivalencias y precios. P2 los consulta; no vuelve a pedir sus cantidades en un formulario independiente.
- No se modifican stock, conteos de recepción, ventas ni cantidades del pedido. P3 e Inventario confirman los ingresos.
- No hay importación masiva de fichas ni otra carga del Excel de Abastecimiento.
- El Excel y el flujo «Desde pedido» no capturan EAN-13 mientras no exista un formato real acordado para ese archivo.
- No se gestionan envíos al agente, contactos, respuestas ni impresión del proveedor en China. La propietaria descarga los archivos y coordina fuera del sistema.
- No se gestiona la afiliación a GS1 ni se inventan GTIN comerciales. IMPORCON todavía no tiene numeración asignada, pero la propietaria confirmó que la gestionará.
- No se identifican cajas físicas individualmente ni se controla su contenido cambiante o si están abiertas/cerradas.
- Las cajas mezcladas o parciales no reciben un código que ingrese automáticamente todo su contenido. Se operan por producto y cantidad mediante P3 e Inventario. P2 no necesita una pantalla para gestionar bultos.
- El diseño definitivo, dimensiones y modelo de impresora se determinarán después. Implementa una plantilla provisional configurable y vista previa; no una integración específica con hardware todavía.

## 4. Reglas de identificación

### EAN-13: presentación base

La Administradora puede registrar el GTIN-13 autorizado correspondiente únicamente a la presentación base. El sistema conserva los ceros iniciales y valida 13 dígitos, dígito de control y ausencia de duplicados.

Validar el formato no demuestra que la numeración pertenezca a IMPORCON: la Administradora debe confirmar que procede de una asignación autorizada. No se consulta automáticamente un servicio externo de GS1 en este alcance.

Si todavía no se dispone del número, la presentación se guarda y muestra «Sin EAN-13 (opcional)». Esto no impide guardar la ficha, sus precios ni operar el producto. El EAN-13 puede consultarse y descargarse como referencia, pero el sistema no lo emite como etiqueta interna para pegar en los empaques.

### Code 128: presentaciones internas no base

Desde una presentación no base ya definida, la Administradora pulsa «Generar código interno». El sistema asigna una secuencia única con prefijo de empaque, por ejemplo `IMP-E000001`. La parte numérica puede crecer; no se reinicia por pedido ni por año. IMPORCON imprime esta etiqueta y la pega en la caja o agrupación correspondiente.

El código no incorpora categoría, proveedor, precio ni cantidad. Esos datos se consultan mediante la relación con la presentación. Tampoco se obtiene concatenando el EAN-13 del contenido.

Ejemplo: la Caja contiene 20 Bolsas de 50 piezas. Su equivalencia es 1.000 piezas, calculada mediante las relaciones de P1. Todas las cajas que correspondan exactamente a esa presentación comparten el mismo Code 128.

La elección de etiquetar una presentación como caja interna es explícita de la Administradora; no se deduce buscando palabras en su nombre. No se permiten códigos de caja para agrupaciones de productos distintos.

### Reglas comunes

- Una presentación tiene como máximo un código vigente en esta versión.
- Un valor no puede asignarse a presentaciones diferentes ni reutilizarse después de retirarlo.
- Generar o reimprimir el código de una presentación que ya lo tiene devuelve el mismo identificador.
- Los identificadores técnicos del producto y la presentación permanecen independientes del código de barras. Las operaciones históricas no dependen de usar el código como clave primaria.

## 5. Flujo de trabajo

### 5.1 Registro desde el formulario de producto

1. La Administradora registra nombre, clasificación y unidad base conforme a P1.
2. Define las presentaciones y sus contenidos numéricos.
3. Puede registrar opcionalmente el EAN-13 autorizado en la presentación base o generar un Code 128 interno en una presentación no base.
4. Guarda y consulta la representación gráfica generada.

No debe salir a otra pantalla ni recordar un código para poder crear la ficha. Si inicia «Nuevo producto» desde la sección de códigos, se abre el mismo formulario de P1.

### 5.2 Sección «Códigos y etiquetas»

Presenta un listado por producto y presentación con búsqueda, filtros por simbología y ausencia de código, y vista previa. Solo permite seleccionar presentaciones con Code 128 para imprimir o descargar etiquetas internas.

En cada selección se muestra nombre, presentación, contenido definido, simbología y valor del código. La cantidad de copias se introduce al imprimir y no cambia el contenido del empaque.

### 5.3 Tarjetas y detalle de Catálogo

La tarjeta representa el producto y conserva su fotografía. Al seleccionar otra presentación cambian conjuntamente contenido, precio y código mostrado.

Las barras se generan a partir del identificador y la simbología; no se cargan manualmente como fuente del código. Si falta el identificador, se muestra «Sin EAN-13 (opcional)» en la base o «Sin código interno» en las demás presentaciones. La acción de asignación corresponde solo a la Administradora.

### 5.4 Escaneo

En Catálogo, el escaneo busca por coincidencia exacta y abre la ficha con la presentación seleccionada. No crea productos ni modifica cantidades.

- Código desconocido: «Código no registrado en el sistema».
- Código conocido de producto o presentación desactivados: mostrar la referencia y advertir su condición; no habilitar automáticamente nuevas operaciones comerciales.
- Código retirado: mostrar su condición y la referencia conservada, sin tratarlo como código vigente.

P2 entrega a otros módulos la identificación del producto y la presentación. En P3, escanear podrá seleccionar la presentación y la usuaria indicará el número de cajas. Inventario aplicará la conversión al confirmar la operación, según recepción, incidencias y entradas anteriores. Ese procedimiento se implementa en P3 e Inventario.

Como las cajas iguales comparten código, no se puede distinguir mediante ese valor si se escanearon dos cajas distintas o dos veces la misma. No implementar en P2 un conteo acumulativo ni una entrada automática por cada lectura.

### 5.5 Impresión y descarga

- Vista previa sin exigir stock, recepción, fotografía ni precio.
- Etiqueta provisional con nombre, presentación, contenido definido, barras y valor legible, sin precio.
- PDF para etiquetas individuales o por selección, indicando un número entero positivo de copias por presentación.
- SVG del Code 128 por separado para usarlo como etiqueta interna. El SVG del EAN-13 se descarga únicamente como referencia y no registra una emisión.
- Impresión mediante el documento generado y el diálogo habitual; reimpresión del mismo identificador.

Usar una biblioteca de códigos de barras que genere símbolos válidos, con contraste y márgenes de lectura adecuados. No decorar ni deformar las barras. La plantilla es de prueba; la impresión física deberá verificarse con la impresora y lector elegidos antes del uso real.

Generar diez copias no significa recibir diez cajas. El sistema registra la emisión del archivo o solicitud de impresión, no garantiza que la impresora haya producido físicamente las etiquetas.

### 5.6 Protección y correcciones

La vista previa no compromete el código. La primera descarga definitiva de PDF/SVG o solicitud de impresión de una etiqueta Code 128 registra su emisión y protege el valor, la presentación identificada y su contenido. Consultar o descargar la referencia EAN-13 no genera esa protección por emisión.

También se mantiene la protección de P1 cuando una presentación ya fue utilizada en operaciones. La protección alcanza las presentaciones referenciadas: no se puede modificar una equivalencia inferior que cambie indirectamente una caja ya comprometida.

Si cambia el contenido comercial, se crea otra presentación con otro código. Se permite actualizar precios, fotografías y texto descriptivo que no cambie la identidad o cantidad representada.

Antes de la emisión y sin operaciones asociadas, un código registrado por error puede corregirse con motivo, retirando el registro anterior y conservándolo sin reutilización. Después de emitirlo, no se permite sustituirlo silenciosamente ni reasignarlo a otro artículo.

Desactivar una presentación conserva sus códigos e historial. La reimpresión del mismo código no genera una presentación ni una entrada nueva.

### 5.7 Cajas mezcladas y parciales

Cada producto se cataloga por separado. Una caja mezclada puede identificarse con información descriptiva fuera de este flujo, pero no recibe un código automático para registrar conjuntamente sus productos.

Si se separa la mercadería, una caja puede usar la etiqueta de una presentación existente solo cuando coincide con su contenido definido. Una caja de seis bolsas no debe usar la etiqueta de una caja de diez. Para sobrantes ocasionales se opera con la presentación Bolsa y su cantidad; no se exige crear presentaciones nuevas por cada sobrante.

Separar físicamente mercadería ya ingresada o pegar etiquetas no genera otra entrada. Recepción mantiene su conteo de cajas y grupos compartidos según sus propias reglas.

## 6. Datos propuestos

Reutiliza las tablas de P1. Para conservar unicidad e historial, se propone separar los códigos en `codigo_presentacion`. Esta relación sustituirá el campo directo `presentacion_producto.codigo_barras` en el ajuste posterior de P1; no mantener dos fuentes de identificación.

### `codigo_presentacion`

| Campo | Regla |
|---|---|
| id | Clave primaria técnica. |
| presentacion_id | FK a `presentacion_producto`. |
| valor | Texto único global, incluidos registros retirados. |
| simbologia | `ean13` / `code128`. |
| origen | `gtin_autorizado` / `interno_generado`. |
| estado | `vigente` / `retirado`; máximo un vigente por presentación. |
| fecha_creacion, usuario_id | Fecha/hora y responsable de asignación. |
| fecha_primera_emision | Opcional; indica cuándo quedó comprometido por emisión. |
| fecha_retiro, usuario_retiro_id, motivo_retiro | Opcionales; obligatorios si se retira por corrección permitida. |

La ausencia de código se obtiene de no tener un código vigente; no requiere otro estado duplicado en el producto ni significa que el EAN-13 sea obligatorio.

### `emision_etiqueta`

| Campo | Regla |
|---|---|
| id | Clave primaria. |
| codigo_id | FK a `codigo_presentacion`. |
| accion | `impresion` / `descarga`. |
| formato | `pdf` / `svg`. |
| copias | Entero positivo; copias solicitadas, no cajas recibidas. Para SVG individual, 1. |
| usuario_id, fecha | Responsable y fecha/hora. |

Una selección de varias presentaciones registra una emisión por código incluido. No es obligatorio almacenar cada archivo generado: se registra la acción y se permite regenerar las barras a partir del código.

Aplicar restricciones en base de datos y operaciones consistentes para impedir códigos duplicados ante solicitudes simultáneas. Reutilizar la auditoría existente donde corresponda, sin duplicar el módulo de Seguridad.

## 7. Permisos

- **Administradora:** asignar y corregir códigos permitidos, generar Code 128, consultar, imprimir, reimprimir y descargar etiquetas.
- **Encargado:** consultar fichas, barras y valores, y buscar por escaneo en Catálogo. No asigna ni modifica códigos, ni utiliza las acciones de impresión o descarga de etiquetas.

Validar permisos en backend, además de controlar los botones de la interfaz. Estos permisos no conceden acceso operativo a Inventario o Ventas.

## 8. Criterios de aceptación

1. Se crea una ficha sin pedido, recepción ni stock y la presentación base puede permanecer sin EAN-13.
2. El EAN-13 exige formato y dígito de control válidos, unicidad y confirmación de procedencia autorizada; el sistema no inventa numeración comercial.
3. Una caja de contenido fijo obtiene un Code 128 propio y estable, vinculado a su presentación.
4. Cambiar la presentación seleccionada en la tarjeta cambia contenido, precio y código conjuntamente.
5. Imprimir diez copias y reimprimirlas conserva el código y no modifica existencias.
6. El escaneo identifica exactamente producto y presentación; un código desconocido solo informa y no crea fichas.
7. La vista previa no bloquea la configuración; la emisión definitiva de Code 128 protege el código y las equivalencias, incluidas las indirectas. La consulta del EAN-13 no cuenta como emisión de etiqueta interna.
8. Las cajas mezcladas o parciales no generan entradas conjuntas ni identificadores físicos individuales desde P2.
9. El Encargado puede consultar, pero sus intentos de gestión, impresión o descarga de etiquetas se rechazan en backend.
10. Los archivos pueden descargarse sin gestionar comunicación con el agente. El diseño provisional no se presenta como formato definitivo de producción.

## 9. Instrucción de implementación

Implementa estas funciones reutilizando P1 y Seguridad. Mantén la lógica de stock fuera de P2 y documenta las interfaces necesarias para P3 e Inventario. Si el código existente contradice estos acuerdos, señala el conflicto antes de alterar reglas de negocio. No añadas seguimiento de cajas físicas, comunicación con proveedores, costos ni importadores adicionales.

El ajuste del documento P1 se realizará después de revisar P2. Permanecen pendientes únicamente el diseño final de la etiqueta, las dimensiones y la selección/verificación del equipo de impresión.
