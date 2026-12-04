# I2 — Pérdidas, daños y correcciones de inventario

> **Regla vigente (13 de octubre de 2026):** una recepción finalizada no se reabre. Los errores detectados después de que la mercadería ingresó al stock se compensan mediante una corrección trazable vinculada al movimiento original. Los daños posteriores se registran como pérdidas de Inventario. Esta regla reemplaza las referencias posteriores a reapertura y nueva finalización.

**Módulo del proyecto:** Control de Inventario  
**Nombre en el menú:** Inventario  
**Proyecto:** Sistema web para IMPORCON S.R.L.  
**Versión:** 1.0 — Documento para revisión, 5 de octubre de 2026

Este documento reemplaza el alcance inicialmente denominado «Conteos, ajustes y correcciones». No incluye un formulario de conteos posteriores «registrado frente a contado», calendarios de conteo ni campañas de inventario. El stock inicial permanece en I1. Las tablas propuestas a continuación implementan las decisiones acordadas; deben integrarse con los modelos existentes sin duplicarlos.

## 1. Contexto y rol

Eres un experto en desarrollo de software encargado de implementar las pérdidas, daños y correcciones de inventario de IMPORCON S.R.L., importadora de artículos de fiesta de Santa Cruz, Bolivia.

Utiliza Django, Django REST Framework, PostgreSQL y Angular con TypeScript y Tailwind CSS, respetando los módulos de seguridad, Catálogo, Abastecimiento e Inventario ya definidos. Mantén una solución proporcionada a un proyecto de grado individual.

La Administradora registra el stock inicial según I1 y posteriormente las existencias cambian mediante entradas y salidas. Cuando se detecta una pérdida, daño o error, necesita registrar el hecho y confirmar su efecto en el inventario, conservando el historial.

Los trabajadores pueden avisar a la dueña fuera del sistema. Este prompt no les concede funciones de reporte ni permisos para ajustar stock. La Administradora realiza las acciones de I2.

## 2. Objetivo y conceptos

Permitir registrar observaciones, descontar pérdidas o daños confirmados, corregir errores y conciliar recepciones modificadas después del ingreso, sin duplicar movimientos ni borrar operaciones anteriores.

- **Observación pendiente:** posible problema aún no confirmado. No modifica stock ni reserva cantidades.
- **Pérdida o daño confirmado:** cantidad identificada que deja de estar disponible; genera una salida.
- **Corrección:** movimiento que compensa un error de registro mediante una cantidad positiva o negativa explícita.
- **Recuperación:** reincorporación de unidades utilizables que estaban descontadas por un caso identificado.
- **Conciliación de recepción:** comparación entre la cantidad utilizable corregida y lo ya aplicado desde esa recepción; se registra únicamente la diferencia.

Un problema afecta cantidades concretas. No cambia el estado de toda la ficha a «observado», no desactiva el producto y no atribuye automáticamente responsabilidad por una pérdida a un trabajador. La usuaria responsable del registro identifica quién realizó la operación en el sistema.

## 3. Alcance y límites

### Incluye

- Sección **«Pérdidas y daños»** dentro de Inventario.
- Registro de observaciones pendientes y cierre sin pérdida.
- Descuento directo de daños y faltantes confirmados, sin exigir una observación previa.
- Recuperaciones vinculadas al caso original.
- Correcciones de stock inicial, registros erróneos y vinculaciones equivocadas.
- Conciliación de revisiones heredadas de P3 que ya quedaron pendientes antes del cierre definitivo de Recepción.
- Motivos, explicación, evidencia opcional, historial y prevención de duplicados.

### No incluye

- Formulario de conteo físico posterior, inventarios programados o nueva apertura para reemplazar saldos.
- Investigación de responsabilidades, sanciones o cobros a trabajadores.
- Almacén separado de dañados, cuarentena, reservas o cantidades por ubicación.
- Costeo, valor monetario de pérdidas, contabilidad o reclamos al proveedor.
- Gestión de muestras.
- Anulaciones comerciales de ventas, devoluciones de clientes o despachos: pertenecen a sus futuros prompts.

Una corrección de I2 no sustituye una compra, recepción o devolución que deba registrarse mediante su proceso de origen.

## 4. Dónde se registra cada problema

| Situación | Procedimiento |
|---|---|
| Daño o faltante de la mercadería recibida de China | Abastecimiento → Recepción e incidencias. P3 ingresa las cantidades utilizables. |
| Daño o pérdida ocurridos después de ingresar la mercadería al stock | Inventario → Pérdidas y daños. |
| Se descubre posteriormente un error en la recepción original | Corregir Recepción y conciliar su efecto mediante I2. |
| Error de digitación en el stock inicial | Corrección vinculada a la apertura de I1. |
| Producto o presentación equivocada en un ingreso | Revisar la vinculación en P3 y confirmar una corrección trazable mediante I2. |

Registrar un mismo hecho en Recepción y otra vez como pérdida de almacén produciría un doble descuento. La interfaz debe permitir consultar el origen y advertir si ya existe un tratamiento vinculado al caso. No deducir automáticamente que todos los registros con igual cantidad son el mismo hecho.

Si una pérdida inicialmente registrada en Inventario resulta ser una incidencia de Recepción, conciliar ambos registros de manera vinculada: compensar el efecto duplicado y aplicar solo el resultado correcto. No confirmar dos descuentos independientes del mismo hecho.

## 5. Observaciones, pérdidas y daños

### 5.1 Datos

Registrar producto, presentación, cantidad, motivo y explicación. La fotografía es opcional; la usuaria y la fecha/hora se registran automáticamente.

Motivos básicos: `faltante`, `daño` o `error_registro`. La interfaz dirige `error_registro` al formulario de correcciones. Recuperaciones y conciliaciones tienen acciones específicas y también exigen explicación.

Una observación puede tener presentación o cantidad pendientes. Un dato desconocido se guarda nulo, nunca como cero. Para confirmar un descuento se requieren presentación válida, cantidad entera positiva y apertura de inventario confirmada.

### 5.2 Observación pendiente

La Administradora selecciona un producto, describe lo que debe revisar y guarda el caso como `pendiente`. Puede adjuntar una foto y completar cantidades cuando se conozcan.

La observación no descuenta stock. Si comprueba que no hubo pérdida, utiliza **«Cerrar sin pérdida»**, con explicación. El registro se conserva, sin movimientos. Si se cerró por error, permitir reabrir la observación con motivo e historial; tampoco modifica existencias por sí mismo.

Si falta mercadería en un estante, verificar que no esté en otra ubicación antes de confirmar el faltante, ya que I1 mantiene un saldo total por producto.

### 5.3 Confirmar una pérdida o daño

1. Seleccionar el producto o abrir una observación pendiente.
2. Elegir presentación e indicar cuánto se perdió o quedó inutilizable.
3. Registrar motivo y explicación; adjuntar fotografía si se desea.
4. Mostrar equivalencia en unidad base, saldo actual y saldo que quedaría.
5. Confirmar el descuento mediante la lógica de I1.

Se escribe la cantidad afectada, no el nuevo saldo deseado. Ejemplo: existen 100 bolsas y se confirma que faltan 5; registrar una salida de 5 y conservar el saldo resultante de 95.

Para contenidos parciales, seleccionar una presentación menor compatible. Si se dañaron 3 unidades de una caja de 50, descontar 3 unidades, no la caja completa. No generar una nueva presentación para cada resto.

Después de confirmar, el caso queda `confirmado`, con referencia a la operación de Inventario. No exigir otro estado de aprobación ni otro usuario aprobador.

Si no existe stock suficiente, rechazar la confirmación completa e informar la diferencia. La observación o el borrador puede conservarse pendiente; no descontar parcialmente ni permitir una excepción que deje stock negativo.

## 6. Recuperaciones y errores en pérdidas registradas

### 6.1 Recuperación de mercadería

Desde una pérdida o daño confirmado, la Administradora puede elegir **«Registrar recuperación»**, indicar la cantidad utilizable recuperada y explicar lo ocurrido. Se permite recuperar una parte y posteriormente otra, siempre vinculadas al mismo caso.

El máximo recuperable es el descuento neto que todavía permanece aplicado por ese caso, considerando correcciones y recuperaciones anteriores. La misma recuperación no puede confirmarse dos veces.

Ejemplo: se descontaron 10 bolsas y posteriormente se encuentran 3 en buen estado. Se registra +3; quedan 7 descontadas por ese caso. Si después aparecen 2 más, se registra +2 y quedan 5 descontadas.

Una nota como «problema resuelto» no reincorpora unidades. La recuperación requiere cantidad y confirmación. No usar este flujo para recuperaciones de Recepción: esas se registran en su incidencia y se concilian según la sección 8.

### 6.2 Corregir o anular un descuento erróneo

No sobrescribir la cantidad confirmada ni borrar sus movimientos. Registrar una corrección vinculada al caso y a la acción equivocada.

- Si se descontaron 8 unidades por error y correspondían 5, compensar +3.
- Si correspondían 10, registrar −2, con stock suficiente.
- Si todo el descuento fue erróneo, permitir **«Anular registro»** con explicación y compensar únicamente su efecto neto restante.

Si ya se habían recuperado 3 de un descuento de 10, una anulación completa reincorpora solo las 7 restantes, no otras 10. El caso queda `anulado`, conservando su historial. La anulación se confirma junto con su compensación; si falla el movimiento, no marcar el caso como anulado.

Si lo erróneo fue una recuperación, permitir corregir esa acción mediante un movimiento contrario vinculado, validando stock y el saldo del caso. No encadenar recuperaciones ficticias para corregir errores.

No permitir que las reincorporaciones acumuladas superen el descuento válido del caso. Si una rectificación reduce la pérdida por debajo de las unidades ya recuperadas, revisar y corregir conjuntamente las acciones relacionadas antes de confirmar; no dejar un saldo recuperable negativo.

## 7. Correcciones de stock inicial y otros errores

La acción **«Corregir registro»** exige origen cuando se conoce, producto, presentación, cantidad de diferencia, dirección —aumentar o disminuir— y explicación. La dirección debe mostrarse explícitamente junto al saldo resultante.

### Stock inicial

Mantener la apertura original y registrar su corrección, sin crear una segunda apertura ni sustituir el stock actual por el nuevo total de apertura.

Ejemplo: se registraron inicialmente 200 unidades y se comprueba que eran 220. Corresponde +20. Si después de aquella apertura se vendieron 30, el saldo pasa de 170 a 190; no se reemplaza por 220.

Consultar correcciones anteriores del mismo origen para no aplicar de nuevo la misma diferencia. El usuario registra una nueva rectificación identificada, no repite el ajuste anterior.

### Ingresos y vinculaciones

Cuando un ingreso de recepción ya modificó el stock y posteriormente se descubre un error de cantidad, la Administradora registra una corrección compensatoria vinculada a la operación `ingreso_recepcion`. La recepción permanece finalizada, el movimiento original no se edita y la corrección registra únicamente la diferencia necesaria para aumentar o disminuir el saldo.

Las conciliaciones quedan reservadas para datos heredados que ya tengan una revisión cuantitativa pendiente en P3 o para una vinculación histórica de producto que deba transferirse de forma atómica. No deben utilizarse para reabrir una recepción finalizada.

Si el ingreso se atribuyó al producto A y correspondía al producto B, revisar la vinculación de P3 y conservar sus versiones anterior y corregida. Confirmar como una única operación la salida compensatoria de A y la entrada correcta de B, con sus respectivas equivalencias. No cambiar el `producto_id` del movimiento histórico.

Si A no tiene stock suficiente para compensar, bloquear toda la operación. No ingresar B dejando pendiente la salida de A. La dueña debe revisar las operaciones posteriores relacionadas; no se habilita un aumento ficticio para eludir el bloqueo.

Para errores de presentación, usar las equivalencias históricas al compensar el movimiento anterior y la presentación correcta para la rectificación. No modificar el significado de un código ni el contenido histórico de un empaque.

## 8. Conciliaciones heredadas después del ingreso

Las conciliaciones heredadas no se muestran como una sección del menú de Inventario. Su soporte de backend se conserva únicamente para compatibilidad y auditoría de registros antiguos; las conciliaciones ya aplicadas permanecen visibles como movimientos en el historial del producto. Los errores nuevos posteriores al ingreso se resuelven mediante la corrección contextual del movimiento original.

### 8.1 Flujo

1. La Administradora identifica un ingreso antiguo marcado como **«Requiere conciliación»**.
2. Revisa la cantidad neta ya aplicada y la revisión histórica disponible en P3.
3. Confirma solamente la diferencia necesaria mediante I1.
4. La recepción permanece finalizada y conserva su registro original.

Una corrección o conciliación de Inventario nunca modifica ni reabre la recepción. Para ingresos vigentes sin una revisión heredada de P3 se utiliza **Inventario → Correcciones** sobre el movimiento original.

### 8.2 Cálculo de la diferencia

Por ingreso y producto, comparar en unidad base:

**Diferencia = cantidad utilizable corregida − cantidad neta ya aplicada desde ese origen.**

La cantidad neta aplicada incluye el ingreso original y sus correcciones anteriores. No incluye ventas, pérdidas posteriores de almacén ni otros movimientos ajenos al ingreso. El stock actual solo se usa para comprobar si puede aplicarse una disminución.

| Ejemplo | Cantidad corregida | Neta aplicada por ese origen | Ajuste |
|---|---:|---:|---:|
| Se detectan 10 unidades dañadas que no se habían registrado | 90 | 100 | −10 |
| Se recuperan 5 unidades adicionales utilizables | 90 | 85 | +5 |
| La corrección de 85 a 90 ya se aplicó | 90 | 90 | Sin movimiento |

Si la diferencia es cero, guardar la revisión como conciliada sin un movimiento ficticio. Si faltan cantidades, identificación o conversiones, conservar la conciliación pendiente; no asumir cero ni ajustar solamente la parte conocida como si fuera definitiva.

Si existe un `ingreso_catalogo` con cantidad utilizable cero y sin operación original, una recuperación posterior puede generar su primera entrada mediante esta conciliación. Mantener la misma referencia de origen y su constancia inicial de cero; no crear un segundo ingreso normal.

Si todavía no existe ninguna revisión/ingreso confirmado de P3, usar su flujo normal con los datos actualizados, no una corrección de I2.

### 8.3 Evitar duplicaciones y marcas engañosas

La recuperación que ya formaba parte de la cantidad ingresada no se suma otra vez. Excluir incidencias anuladas y no considerar `resuelto` como recuperación física.

Respetar las reglas propias de Recepción: en una incidencia de tipo `faltante`, `piezas_recuperadas` permanece en cero. Si se encuentra la mercadería, corregir la cantidad faltante o anular la incidencia errónea según corresponda, con reapertura e historial; después conciliar la nueva cantidad utilizable. No forzar un valor incompatible en ese campo para representar la recuperación.

Registrar la versión o revisión relevante de recepción utilizada. Si cambia antes de confirmar, exigir una nueva revisión del cálculo. Después de aplicar, actualizar las marcas de P3 consultando los movimientos originales y sus correcciones.

Si una disminución supera el stock actual, no aplicarla ni marcarla conciliada. Mostrar el motivo del bloqueo y conservar el pendiente hasta aclarar los registros. No atribuir automáticamente esa diferencia a las ventas ni descontar las unidades nuevamente desde otro formulario.

## 9. Datos y modelo propuesto

Reutilizar usuarios, productos, presentaciones, `operacion_inventario` y `movimiento_inventario` de I1; `ingreso_catalogo` y sus relaciones de P3; y las incidencias e historial de Recepción. No crear otro saldo ni libro de movimientos.

### `caso_inventario`

| Campo | Regla |
|---|---|
| id / producto_id | Identificador del caso y producto afectado. |
| motivo | `faltante` o `daño`. Los errores de registro se documentan como acciones de corrección. |
| estado | `pendiente`, `confirmado`, `cerrado_sin_perdida` o `anulado`. |
| presentacion_id / cantidad_reportada | Opcionales mientras la observación esté pendiente; cantidad positiva al confirmar. |
| explicacion / fotografia | Explicación obligatoria; archivo opcional. |
| creado_por / fecha_creacion | Automáticos. |

La recuperación parcial o total se muestra calculando sus acciones y saldo pendiente de recuperación. No requiere otro estado que duplique esos valores. Conservar los cambios de la observación mediante auditoría; después de confirmarla, sus cantidades originales no se sobrescriben.

### `accion_ajuste_inventario`

| Campo | Regla |
|---|---|
| id / tipo | `perdida`, `recuperacion`, `correccion`, `anulacion` o `conciliacion_recepcion`. |
| caso_inventario_id | Opcional; obligatorio para pérdidas, recuperaciones y correcciones de ese caso. |
| operacion_origen_id / accion_corregida_id | Referencias explícitas cuando se rectifica una apertura, movimiento o acción anterior. |
| ingreso_catalogo_id | Obligatorio para la conciliación de un ingreso de P3, incluso si originalmente fue cero. |
| motivo / explicacion / fotografia | Motivo y explicación obligatorios; foto opcional. |
| estado | `borrador` o `confirmada`. Solo la confirmación afecta existencias. |
| revision_origen / resumen_aplicado | Versión y valores revisados cuando corresponda; incluyen resultado y conversiones. |
| operacion_inventario_id | Relación única con I1 cuando genera movimientos; nulo si una conciliación resulta en cero. |
| clave_idempotencia | Identifica una confirmación y sus reintentos. |
| creado_por / fecha_creacion / confirmado_por / fecha_confirmacion | Auditoría de autoría y confirmación. |

Validar las combinaciones de referencias por tipo. No basta con guardar un texto libre que diga «pedido»: el origen debe poder consultarse. Una confirmación posterior conserva la acción anterior y referencia la nueva rectificación.

### `detalle_ajuste_inventario`

Campos: `id`, `accion_id`, `producto_id`, `presentacion_id`, `direccion`, `cantidad_presentacion`, `factor_base_aplicado`, `cantidad_base` y referencia al movimiento de I1 generado.

Permite corregir más de un producto de forma atómica cuando hubo una atribución equivocada, o expresar cantidades del mismo producto mediante presentaciones distintas. Los detalles describen la acción; los movimientos de I1 son la fuente del stock. No sumar ambos registros.

Extender los tipos de `operacion_inventario` de I1 para representar pérdidas, recuperaciones y ajustes de corrección o conciliación. Toda disminución tiene dirección `salida` y todo incremento `entrada`; las cantidades permanecen positivas.

## 10. Consistencia y permisos

- Solo la Administradora registra, corrige, confirma o anula acciones de I2. El Encargado conserva sus permisos independientes de Catálogo y Recepción, sin autorización para descontar stock aquí.
- Validar permisos, apertura, producto, presentación y unidades en backend. El código de barras no es obligatorio.
- Confirmar acción, cambios del caso y movimientos de I1 en una transacción. Bloquear los productos afectados en orden estable y revalidar su saldo antes de aplicar.
- Bloquear también el origen o caso al comprobar recuperaciones y conciliaciones para evitar aplicaciones simultáneas del mismo saldo.
- Impedir más de una confirmación del descuento inicial de un caso. Controlar tanto el origen y la acción como su clave de idempotencia; la misma clave con datos diferentes se rechaza.
- Las operaciones confirmadas no se borran ni se sobrescriben. Notas complementarias quedan en el historial y no modifican cantidades.
- Permitir rectificar referencias históricas desactivadas mediante el procedimiento autorizado, sin reactivar productos o presentaciones silenciosamente.
- Conservar la apertura original aun cuando se corrija a cero; el producto sigue iniciado y no habilita otra apertura.
- No ajustar una ubicación ni exigirla para corregir stock: las ubicaciones continúan siendo informativas.
- Si una corrección afecta varios productos o casos, aplicar todo o nada. No confirmar partes para eludir un saldo insuficiente.

## 11. Pantallas e integración

1. **Inventario → Pérdidas y daños:** listado por producto, motivo, estado y fecha; alta de observación o pérdida directa.
2. **Detalle del caso:** explicación, evidencia, descuento, recuperaciones, correcciones e historial. Acciones según estado y permisos.
3. **Correcciones:** formulario reutilizable para rectificar un registro, con origen, dirección, cantidad, explicación y resumen antes de confirmar.
4. **Conciliación de recepción:** acceso desde P3 o el ingreso original, mostrando cantidad anterior, corregida y diferencia.

Desde Catálogo puede abrirse **«Registrar pérdida o daño»** con el producto seleccionado. Es el mismo formulario y servicio de Inventario. No duplicar la función ni permitir que editar una ficha modifique stock.

## 12. Criterios de aceptación

1. Una observación pendiente o cerrada sin pérdida no genera movimientos ni cambia el estado comercial del producto.
2. Con stock de 100 bolsas, confirmar un faltante de 5 genera una sola salida y deja 95.
3. Se puede registrar una pérdida directamente, sin observación previa, con explicación obligatoria y foto opcional.
4. Un descuento sin cantidad conocida, sin apertura o superior al saldo es rechazado.
5. Reintentar una confirmación no vuelve a descontar ni recuperar cantidades.
6. Tras descontar 10 y recuperar 3, el máximo recuperable restante es 7; una anulación completa compensa solamente esas 7.
7. Una corrección de apertura de 200 a 220 aplica +20 sobre el saldo vigente, conservando movimientos posteriores y la única apertura.
8. Corregir un registro confirmado conserva sus valores y movimientos originales, y añade la acción compensatoria.
9. Reabrir o volver a finalizar una recepción no modifica stock automáticamente.
10. Corregir una recepción de 100 a 90 aplica −10 aunque hayan existido ventas posteriores; el stock actual se verifica antes de aplicar.
11. Una recuperación de Recepción que cambia el utilizable de 85 a 90 aplica +5 una sola vez y no se duplica como recuperación de almacén.
12. Una conciliación sin diferencia deja constancia de revisión sin crear movimiento de cantidad cero.
13. La recuperación desde una revisión original de cero conserva su mismo origen de P3 y no crea otro ingreso normal.
14. Una corrección entre productos se confirma completa o no se aplica; no altera los movimientos históricos para cambiar su producto.
15. Cambiar solo la nota o resolución de una incidencia no altera stock ni demuestra recuperación.
16. El backend rechaza las acciones de I2 solicitadas por el Encargado.
17. No existe formulario de conteo posterior, calendario de conteos ni acción para sustituir libremente el stock total.

## 13. Conexiones con los prompts anteriores

- **I1:** conserva apertura, existencias y movimientos. I2 utiliza su lógica y completa los procedimientos de corrección pendientes.
- **P1/P2:** conservan fichas, equivalencias y códigos. Las correcciones de cantidades no generan nuevos productos o códigos.
- **P3:** mantiene el ingreso normal y su evidencia original; calcula el resultado actual considerando las conciliaciones de I2. No interpreta «ingresado» usando solamente la primera operación ni habilita otro ingreso por una corrección.
- **Recepción:** continúa siendo la fuente de incidencias de importación, con reapertura y nueva finalización para cambios cuantitativos. I2 registra su efecto sobre stock mediante confirmación expresa.
- **Ventas:** definirá sus propios descuentos, anulaciones y devoluciones, utilizando I1. Una pérdida no se registra también como salida de venta por las mismas unidades.

Al integrar, actualizar las referencias anteriores a «I2 — Conteos, ajustes y correcciones» para reflejar este alcance. No reincorporar el formulario de conteos descartado. Revisar especialmente el cálculo de las marcas de P3, la revisión vigente de Recepción y los tipos de operación de I1.
