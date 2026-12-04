# Modelo relacional actual para revisión especializada

## 1. Alcance y fuente de esta revisión

Este documento representa el esquema que está definido actualmente en los modelos Django y materializado en la base de datos local del proyecto IMPORCON. No se basa en diagramas o documentos antiguos.

- Tablas propias del sistema: **73**.
- Tablas técnicas creadas por Django: **10**.
- Total de tablas físicas verificadas: **83**.
- Los módulos **Dashboard** y **Reportes** no tienen tablas propias.
- El modelo predictivo todavía no tiene tablas, porque su diseño y proceso de entrenamiento están pendientes.
- No se enumeran atributos ni nombres de columnas. Solo se muestran tablas, relaciones, cardinalidades y propósito.

### Notación

- `A 1:N B`: un registro de A puede relacionarse con muchos registros de B; cada B pertenece a un A.
- `A 1:1 B`: como máximo existe un B por cada A y viceversa.
- `A N:M B mediante C`: C es la tabla intermedia que resuelve la relación muchos a muchos.
- Una relación indicada como opcional puede no existir durante determinadas etapas del flujo.

---

## 2. Seguridad y usuarios

| Tabla | Relaciones | Justificación |
|---|---|---|
| `rol` | `rol 1:N usuario`; `rol N:M permiso` mediante `rol_permiso` | Define perfiles de acceso sin repetir permisos en cada usuario. |
| `usuario` | Pertenece a `rol`; se relaciona con credenciales, sesiones, OTP, auditorías e historiales, y es referenciada como responsable por los módulos de negocio | Mantiene la identidad y el estado de la cuenta separados de los datos secretos de autenticación. |
| `credencial` | `usuario 1:1 credencial` | Aísla el secreto autenticador y la configuración sensible de acceso de los datos generales del usuario. |
| `historial_password` | `usuario 1:N historial_password` | Impide reutilizaciones y conserva la historia de hashes; no almacena contraseñas en texto plano. |
| `otp_codigo` | `usuario 1:N otp_codigo` | Permite varios desafíos OTP históricos para autenticación o recuperación, con vigencia y consumo independientes. |
| `token_sesion` | `usuario 1:N token_sesion`; también puede referenciar al `usuario` que revocó la sesión | Permite listar dispositivos/sesiones, revocarlas y auditar quién realizó la revocación. |
| `permiso` | `permiso N:M rol` mediante `rol_permiso` | Catálogo normalizado de capacidades del sistema. |
| `rol_permiso` | Pertenece a un `rol` y a un `permiso` | Tabla intermedia explícita del control de acceso basado en roles. |
| `politica_seguridad` | Sin relación estructural con otras tablas | Configuración global de las reglas de seguridad. Su naturaleza de registro único debe validarse mediante restricciones y servicio de aplicación. |
| `auditoria_acceso` | `usuario 1:N auditoria_acceso`, con usuario opcional cuando no se pudo identificar una cuenta | Conserva intentos, accesos y eventos de seguridad aun cuando el intento sea anónimo o inválido. |

### Relación principal del módulo

`rol 1:N usuario`, y `rol N:M permiso` mediante `rol_permiso`. La administración no se representa como una cuenta especial separada: es un rol protegido cuya creación y asignación se controlan desde código y casos de uso autorizados.

---

## 3. Productos y catálogo

| Tabla | Relaciones | Justificación |
|---|---|---|
| `categoria` | Jerarquía autorreferenciada: una categoría puede tener una categoría superior y varias subcategorías; `categoria 1:N producto` | Normaliza la clasificación y permite categorías jerárquicas sin repetir textos en productos. |
| `producto` | Pertenece a `categoria`; `producto 1:N presentacion_producto`; `producto N:M etiqueta` mediante `producto_etiqueta`; `producto 1:N producto_foto`; es referenciado por abastecimiento, inventario y ventas | Es el maestro comercial del artículo. Su código interno identifica el producto aunque no tenga código de barras. |
| `presentacion_producto` | Pertenece a `producto`; puede contener otra `presentacion_producto`; es referenciada por códigos, catalogación, inventario y ventas | Modela unidad, paquete, caja u otra presentación y sus conversiones sin duplicar productos. |
| `etiqueta` | `etiqueta N:M producto` mediante `producto_etiqueta` | Catálogo reutilizable de etiquetas o características. |
| `producto_etiqueta` | Pertenece a `producto` y `etiqueta` | Tabla intermedia normalizada que evita listas o textos repetidos dentro de producto. |
| `producto_foto` | `producto 1:N producto_foto` | Permite varias imágenes por producto sin crear columnas repetitivas. |
| `codigo_presentacion` | Pertenece a `presentacion_producto`; referencia al `usuario` emisor y, cuando corresponde, al usuario que lo retiró; `codigo_presentacion 1:N emision_etiqueta`; puede vincularse 1:1 con `gtin_autorizado` | Centraliza códigos escaneables por presentación, su ciclo de vida y su trazabilidad. Distingue los códigos comerciales de los códigos internos Code 128. |
| `gtin_autorizado` | Referencia al `usuario` que autorizó; relación opcional `gtin_autorizado 1:1 codigo_presentacion` cuando el GTIN ya fue asignado | Controla el uso de códigos comerciales autorizados y evita asignar un mismo GTIN a más de una presentación. |
| `emision_etiqueta` | Pertenece a `codigo_presentacion` y al `usuario` responsable | Registra cada impresión o reimpresión para trazabilidad, sin alterar el código maestro. |
| `catalogacion_linea` | `linea_pedido 1:1 catalogacion_linea`; referencia al `usuario` que confirma; `catalogacion_linea 1:N vinculo_catalogo_detalle` y `1:N historial_catalogacion` | Representa la decisión de catalogación de una línea importada, separándola del pedido y del producto maestro. |
| `vinculo_catalogo_detalle` | Pertenece a `catalogacion_linea`, `presentacion_producto` y al usuario creador; `1:N ingreso_catalogo`; participa en distribuciones de incidencias | Relaciona una línea recibida con las presentaciones reales del catálogo y sus equivalencias. |
| `distribucion_incidencia_catalogo` | Pertenece a `incidencia_recepcion`, `vinculo_catalogo_detalle`, `presentacion_producto` y `usuario` | Explica cómo una diferencia o incidencia de recepción se distribuye entre presentaciones interpretadas. |
| `ingreso_catalogo` | Pertenece a `vinculo_catalogo_detalle`, `recepcion_contenedor` y `usuario`; relación opcional 1:1 con `operacion_inventario` | Une la recepción catalogada con la operación que finalmente incorpora existencias, manteniendo trazabilidad entre módulos. |
| `historial_catalogacion` | Pertenece a `catalogacion_linea` y `usuario`; puede referenciar un `vinculo_catalogo_detalle` | Conserva cambios relevantes del proceso sin sobrescribir la evidencia histórica. |

### Relaciones principales del módulo

- `categoria 1:N producto`.
- `producto 1:N presentacion_producto`.
- `producto N:M etiqueta` mediante `producto_etiqueta`.
- `presentacion_producto 1:N codigo_presentacion`.
- La catalogación enlaza `linea_pedido` de Abastecimiento con `presentacion_producto`, y luego con `operacion_inventario`.

---

## 4. Abastecimiento

| Tabla | Relaciones | Justificación |
|---|---|---|
| `agente_compra` | `agente_compra 1:N proveedor`, `1:N pedido`, `1:N solicitud_cotizacion` y `1:N consulta_precio_referencia` | Representa al agente externo que gestiona compras y proveedores, separado de los usuarios internos del sistema. |
| `proveedor` | Pertenece a `agente_compra`; `proveedor 1:N linea_pedido`; `proveedor 1:N ronda_cotizacion` | Normaliza la fuente de compra y permite comparar ofertas del mismo artículo entre proveedores. |
| `pedido` | Pertenece a `agente_compra`; `pedido 1:N linea_pedido`, solicitudes, documentos, historiales, grupos de cartón e importaciones; `pedido 1:1 contenedor` | Es la cabecera del proceso de compra/importación. No repite los artículos ni los documentos en la misma fila. |
| `linea_pedido` | Pertenece a `pedido`; puede relacionarse con `proveedor` y `grupo_carton`; tiene consultas, ítems de cotización, incidencias y origen Excel | Conserva dos conjuntos independientes mediante `es_detalle_excel`: líneas planificadas y líneas importadas. Las importadas guardan su estado de conciliación manual, sin una autorrelación entre ambos conjuntos. |
| `consulta_precio_referencia` | Pertenece a `linea_pedido` y `agente_compra` | Conserva consultas históricas de precio sin sobrescribir el valor actual de la línea. |
| `solicitud_cotizacion` | Pertenece a `pedido` y `agente_compra`; `1:N item_cotizacion`, `1:N envio_solicitud_cotizacion`; es referenciada por confirmaciones | Agrupa una ronda formal de solicitud de precios para un pedido. |
| `item_cotizacion` | Pertenece a `solicitud_cotizacion` y `linea_pedido`; `1:N ronda_cotizacion` | Define qué línea se cotiza y permite recibir múltiples propuestas. |
| `ronda_cotizacion` | Pertenece a `item_cotizacion` y `proveedor` | Registra ofertas sucesivas por proveedor sin perder comparaciones ni negociación histórica. |
| `envio_solicitud_cotizacion` | Pertenece a `solicitud_cotizacion` | Registra cada envío del formulario o solicitud para controlar reenvíos y trazabilidad. |
| `confirmacion_cotizacion` | Pertenece a `pedido`, `solicitud_cotizacion` y `usuario`; puede reemplazar otra `confirmacion_cotizacion` | Conserva la decisión final y sus rectificaciones sin editar destructivamente una confirmación anterior. |
| `documento_pdf_pedido` | `pedido 1:N documento_pdf_pedido` | Permite versionar o registrar documentos generados sin guardar varias referencias dentro de pedido. |
| `historial_cambio_pedido` | Pertenece a `pedido` y `usuario` | Auditoría funcional del ciclo de vida del pedido. |
| `grupo_carton` | Pertenece a `pedido`; `grupo_carton 1:N linea_pedido` | Agrupa físicamente líneas empacadas en cartones sin confundir el empaque logístico con la presentación comercial. |
| `contenedor` | `pedido 1:1 contenedor`; `contenedor 1:1 recepcion_contenedor` | Representa el envío físico asociado al pedido y evita duplicar los datos logísticos en la cabecera. El límite de un contenedor por pedido debe confirmarse con el negocio. |
| `recepcion_contenedor` | `contenedor 1:1 recepcion_contenedor`; referencia al usuario que finaliza; `1:N incidencia_recepcion`, historiales e ingresos de catálogo | Cabecera del proceso de recepción y punto de unión con catalogación e inventario. |
| `incidencia_recepcion` | Pertenece a `recepcion_contenedor`; puede pertenecer a `linea_pedido`; referencia al usuario registrador y, si aplica, al usuario anulador; `1:N historial_recepcion` y distribuciones de catálogo | Registra faltantes, sobrantes o daños sin modificar los datos originales de la recepción. |
| `historial_recepcion` | Pertenece a `recepcion_contenedor` y `usuario`; puede referenciar `incidencia_recepcion` | Conserva eventos de recepción e incidencias como evidencia temporal. |
| `sesion_importacion_excel` | Pertenece a `pedido`; `1:N importacion_excel_staging` | Agrupa cada intento de importación para validar, repetir o descartar cargas sin contaminar las líneas definitivas. |
| `importacion_excel_staging` | Pertenece a `sesion_importacion_excel` y `pedido`; agrupa fuentes complementarias y conserva la decisión manual `pendiente`, `conciliada` o `no_conciliada` | Zona temporal de validación antes de crear las líneas importadas definitivas; no intenta relacionarlas con líneas planificadas. |
| `origen_linea_excel` | Pertenece a `linea_pedido` | Conserva la procedencia de una línea creada desde Excel después de retirar los datos temporales de staging. |

### Relaciones principales del módulo

- `pedido 1:N linea_pedido`.
- `solicitud_cotizacion 1:N item_cotizacion 1:N ronda_cotizacion`.
- `proveedor 1:N ronda_cotizacion`.
- `pedido 1:1 contenedor 1:1 recepcion_contenedor`.
- La recepción se conecta con Catálogo mediante `catalogacion_linea`, `vinculo_catalogo_detalle` e `ingreso_catalogo`.

---

## 5. Inventario

| Tabla | Relaciones | Justificación |
|---|---|---|
| `operacion_inventario` | Pertenece al `usuario` responsable; `operacion_inventario 1:N movimiento_inventario`; puede relacionarse 1:1 con apertura, ingreso de catálogo, ajuste o venta | Agrupa una operación atómica. Permite que una entrada, salida o corrección tenga varios movimientos pero una sola referencia de negocio. |
| `configuracion_inventario` | `producto 1:1 configuracion_inventario`; puede relacionarse 1:1 con la operación de apertura | Mantiene configuración y apertura por producto sin convertir el producto en una tabla de saldo mutable. |
| `movimiento_inventario` | Pertenece a `operacion_inventario`, `producto` y `presentacion_producto` | Es el kardex y fuente de verdad de cantidades. Conserva `producto` como desnormalización controlada para bloquear y agregar el stock por producto sin recorrer la jerarquía de presentaciones en cada operación crítica; los servicios validan que la presentación pertenezca al mismo producto. |
| `ubicacion_inventario` | Jerarquía autorreferenciada: una ubicación puede contener varias ubicaciones hijas; `N:M producto` mediante `producto_ubicacion` | Modela zonas, estantes o niveles de almacén sin columnas rígidas para cada nivel. |
| `producto_ubicacion` | Pertenece a `producto` y `ubicacion_inventario` | Tabla intermedia que permite varias ubicaciones por producto y varios productos por ubicación. |
| `caso_inventario` | Pertenece a `producto`, opcionalmente a `presentacion_producto`, y al usuario creador; `1:N accion_ajuste_inventario` y `1:N historial_caso_inventario` | Cabecera de pérdidas, daños, recuperaciones o diferencias que requieren seguimiento y aprobación. |
| `accion_ajuste_inventario` | Puede pertenecer a `caso_inventario`; puede referenciar la operación origen, otra acción corregida e `ingreso_catalogo`; relación opcional 1:1 con la operación de inventario generada; referencia a usuarios creador y confirmador | Separa el reporte de la decisión y del movimiento efectivo. Permite que un encargado reporte y que la administradora confirme, además de corregir mediante una nueva acción. |
| `historial_caso_inventario` | Pertenece a `caso_inventario` y `usuario` | Preserva estados y decisiones para auditoría. |

### Relaciones principales del módulo

- `operacion_inventario 1:N movimiento_inventario`.
- `producto 1:N movimiento_inventario`.
- `producto N:M ubicacion_inventario` mediante `producto_ubicacion`.
- `caso_inventario 1:N accion_ajuste_inventario`.
- Las entradas desde recepción y las salidas por venta enlazan una sola operación de inventario para evitar duplicidad.

---

## 6. Clientes

| Tabla | Relaciones | Justificación |
|---|---|---|
| `cliente` | Pertenece a `clasificacion_cliente`; referencia a usuarios creador y actualizador; `cliente 1:N pedido_venta`, `1:N venta` y `1:N pago_venta` | Maestro único del cliente. Ventas y pagos lo referencian en lugar de duplicar identidad, contacto o crédito. |
| `clasificacion_cliente` | `clasificacion_cliente 1:N cliente`; referencia al usuario que actualizó la política | Catálogo de condiciones comerciales. Centraliza nombre, estado y porcentaje de descuento de cada clasificación, garantizando mediante FK que todo cliente utilice una clasificación existente. |

### Relación principal del módulo

`clasificacion_cliente 1:N cliente`; `cliente 1:N pedido_venta`, `cliente 1:N venta` y `cliente 1:N pago_venta`. No existe una tabla que duplique saldos del cliente: su estado financiero se deriva de ventas, aplicaciones y pagos.

---

## 7. Ventas, preparación y pagos

| Tabla | Relaciones | Justificación |
|---|---|---|
| `pedido_venta` | Puede pertenecer a `cliente`; referencia a usuarios creador, actualizador y cancelador; `1:N producto_pedido_venta`, preparadores e historial; `1:1 venta` | Cabecera del pedido comercial y de preparación. Se conserva separada de la venta confirmada porque un pedido puede aún estar en preparación o cancelarse. |
| `producto_pedido_venta` | Pertenece a `pedido_venta` y `producto`; `1:N detalle_pedido_venta`, asignaciones, eventos e incidencias | Representa un producto concreto dentro de un pedido. Permite preparar conjuntamente varias presentaciones del mismo producto sin repetir la pareja pedido-producto en cada tabla operativa. |
| `detalle_pedido_venta` | Pertenece a `producto_pedido_venta` y `presentacion_producto` | Conserva cada presentación solicitada. La combinación producto-pedido se obtiene de su agrupación y no se duplica en el detalle. |
| `pedido_preparador` | Pertenece a `pedido_venta` y al usuario preparador; también referencia a los usuarios que asignan o retiran | Tabla intermedia entre pedidos y preparadores, con trazabilidad del ciclo de asignación. |
| `asignacion_producto_preparacion` | Pertenece a `producto_pedido_venta` y al usuario preparador; puede referenciar al usuario que libera | Distribuye productos concretos del pedido entre auxiliares o encargado sin repetir claves de pedido y producto. |
| `evento_preparacion` | Pertenece a `producto_pedido_venta`, `presentacion_producto` y `usuario`; puede revertir 1:1 otro evento | Registro inmutable de escaneos o conteos. La presentación indica qué se leyó, mientras la agrupación identifica qué producto del pedido se está preparando. |
| `incidencia_preparacion` | Pertenece a `producto_pedido_venta`; referencia al usuario que reporta y, opcionalmente, al que resuelve | Registra el faltante sobre el producto del pedido y permite resolverlo ajustando una de sus presentaciones. |
| `historial_pedido_venta` | Pertenece a `pedido_venta` y `usuario` | Auditoría de cambios de estado y acciones relevantes del pedido. |
| `venta` | Relación `pedido_venta 1:1 venta`; pertenece a `cliente`; referencia a usuarios verificador y confirmador; relación opcional 1:1 con `operacion_inventario`; `1:N detalle_venta`, aplicaciones, documentos e historial; puede tener `1:1 plan_pago` | Representa el hecho comercial confirmado y lo vincula una sola vez con la salida de inventario. |
| `detalle_venta` | Pertenece a `venta` y `presentacion_producto`; el producto se obtiene mediante la presentación | Conserva el histórico comercial mediante snapshots de descripción, presentación, factor y precios. No duplica la FK de producto porque cada presentación pertenece a un solo producto. |
| `pago_venta` | Pertenece a `cliente`; referencia a usuarios registrador y anulador; `1:N pago_medio`, aplicaciones a ventas, documentos, historial y aplicaciones a cuotas | Registra el ingreso de dinero por cliente independientemente de cómo se distribuya entre deudas. |
| `pago_medio` | Pertenece a `pago_venta` | Permite que un pago combine efectivo, transferencia u otros medios sin crear columnas repetidas. |
| `pago_aplicacion` | Pertenece a `pago_venta` y `venta`; `1:N aplicacion_cuota_plan_pago` | Tabla intermedia que resuelve `pago_venta N:M venta`: un pago puede cubrir varias ventas y una venta puede recibir varios pagos. Tambien es la cabecera de la distribucion del importe en las cuotas de esa venta. |
| `envio_documento_venta` | Puede pertenecer a `venta` o a `pago_venta`; pertenece al usuario solicitante | Registra envíos de documentos y reintentos sin mezclarlos con la transacción comercial. La regla debe exigir exactamente una referencia entre venta y pago. |
| `historial_venta` | Puede pertenecer a `venta` o `pago_venta`; pertenece a `usuario` | Bitácora unificada de acciones comerciales y de cobro. La regla debe impedir registros sin ninguna referencia. |
| `plan_pago` | `venta 1:1 plan_pago`; pertenece al usuario creador; `1:N cuota_plan_pago` | Evita duplicar condiciones de crédito en la venta y garantiza un solo plan vigente por venta. |
| `cuota_plan_pago` | Pertenece a `plan_pago`; recibe distribuciones mediante `aplicacion_cuota_plan_pago` | Divide el plan en vencimientos independientes. |
| `aplicacion_cuota_plan_pago` | Pertenece a `pago_aplicacion` y `cuota_plan_pago` | Distribuye en cuotas el importe previamente aplicado a una venta. Evita relacionar la cuota directamente con un pago sin identificar primero la venta correspondiente. |

### Relaciones principales del módulo

- `pedido_venta 1:N producto_pedido_venta 1:N detalle_pedido_venta`.
- `pedido_venta N:M usuario` mediante `pedido_preparador`.
- La asignación detallada de trabajo se resuelve con `asignacion_producto_preparacion`.
- `pedido_venta 1:1 venta`.
- `venta 1:N detalle_venta`.
- `pago_venta N:M venta` mediante `pago_aplicacion`.
- `venta 1:1 plan_pago 1:N cuota_plan_pago`.
- `pago_aplicacion 1:N aplicacion_cuota_plan_pago N:1 cuota_plan_pago`.

---

## 8. Notificaciones

| Tabla | Relaciones | Justificación |
|---|---|---|
| `notificacion` | `usuario 1:N notificacion` | Bandeja persistente por destinatario. Permite estados de lectura, deduplicación e historial sin depender del correo externo. |

No existe una tabla de Redis. Redis es almacenamiento temporal de caché o cola, no parte del modelo relacional ni fuente de verdad.

---

## 9. Reportes y Dashboard

Estos módulos no tienen tablas propias.

- **Reportes** consulta ventas, pagos, clientes, productos, abastecimiento e inventario.
- **Dashboard** calcula indicadores a partir de las mismas fuentes.
- Esta decisión evita duplicación y datos desactualizados.
- Si las pruebas de rendimiento demuestran que una consulta agregada es demasiado costosa, se podrá evaluar una vista materializada o tabla resumen específica. No debe añadirse anticipadamente.

---

## 10. Modelo predictivo de demanda

Actualmente no existen tablas del modelo predictivo. Esto es deliberado porque todavía no se ha definido el entrenamiento, granularidad, versionado ni forma de evaluación.

Para una fase posterior conviene evaluar, como mínimo, estas responsabilidades, sin aprobar aún nombres ni tablas definitivas:

1. Ejecución o versión del modelo.
2. Predicciones por producto y periodo.
3. Métricas de evaluación.
4. Registro de demanda no observada por quiebre de stock, si el negocio puede capturarla.

Los datos históricos de entrenamiento deben derivarse de `venta` y `detalle_venta`, no duplicarse manualmente. Solo las salidas confirmadas deberían alimentar demanda real.

---

## 11. Tablas técnicas de Django

Estas tablas existen físicamente, pero no pertenecen al modelo de negocio de IMPORCON.

| Tabla | Relaciones | Propósito técnico |
|---|---|---|
| `django_migrations` | Sin relaciones de negocio | Registra qué migraciones fueron aplicadas. |
| `django_content_type` | `1:N auth_permission` y es referenciada por `django_admin_log` | Catálogo interno de tipos de modelos Django. |
| `django_session` | Sin FK hacia `usuario` | Sesiones del framework; el sistema de sesiones de negocio usa `token_sesion`. |
| `django_admin_log` | Pertenece a `auth_user` y puede referenciar `django_content_type` | Auditoría del panel administrativo estándar de Django. No reemplaza `auditoria_acceso` ni los historiales de negocio. |
| `auth_permission` | Pertenece a `django_content_type`; `N:M auth_group` y `N:M auth_user` mediante tablas automáticas | Permisos estándar de Django. No son los permisos funcionales de `permiso`. |
| `auth_group` | `N:M auth_permission` mediante `auth_group_permissions`; `N:M auth_user` mediante `auth_user_groups` | Grupos estándar del framework. No son los roles funcionales de `rol`. |
| `auth_group_permissions` | Pertenece a `auth_group` y `auth_permission` | Intermedia automática de Django. |
| `auth_user` | `N:M auth_group` y `N:M auth_permission`; `1:N django_admin_log` | Usuario estándar de Django. El sistema IMPORCON autentica con la tabla propia `usuario`. |
| `auth_user_groups` | Pertenece a `auth_user` y `auth_group` | Intermedia automática de Django. |
| `auth_user_user_permissions` | Pertenece a `auth_user` y `auth_permission` | Intermedia automática de Django. |

### Punto importante para revisión

Actualmente coexisten dos subsistemas:

- Funcional: `usuario`, `rol`, `permiso`, `rol_permiso`, `token_sesion` y `auditoria_acceso`.
- Estándar Django: `auth_user`, `auth_group` y `auth_permission` con sus tablas intermedias.

Las tablas estándar no están relacionadas con los usuarios funcionales. Esto no viola por sí mismo la normalización porque pertenecen a una infraestructura distinta, pero sí representa duplicidad conceptual. El experto debe validar si se conservará el panel Django Admin; si no se utilizará, se puede estudiar retirar `django.contrib.admin` y reducir el subsistema estándar, comprobando antes las dependencias del framework. No deben mezclarse ambos modelos de autorización.

---

## 12. Resumen de relaciones entre módulos

```text
SEGURIDAD
usuario/rol/permiso
    └── usuario es responsable o auditor de operaciones de todos los módulos

ABASTECIMIENTO
pedido ──< linea_pedido
  │              │
  │              └── producto (cuando ya fue identificado)
  └── contenedor ── recepcion_contenedor
                            │
                            └── incidencias

CATÁLOGO
linea_pedido ── catalogacion_linea ──< vinculo_catalogo_detalle
                                              │
producto ──< presentacion_producto <──────────┘
                                              │
recepcion_contenedor ──< ingreso_catalogo ────┴── operacion_inventario

INVENTARIO
operacion_inventario ──< movimiento_inventario >── producto/presentación
caso_inventario ──< accion_ajuste_inventario ── operacion_inventario

VENTAS
cliente ──< pedido_venta ── venta ── operacion_inventario
               │               │
               └── detalles    ├── detalles
                               └──< pago_aplicacion >── pago_venta
```

---

## 13. Aspectos concretos que conviene pedir al experto que valide

1. **Límite pedido–contenedor:** hoy es 1:1. Confirmar si en la realidad un pedido puede llegar en varios contenedores o un contenedor mezclar varios pedidos.
2. **Agente de compra separado de usuario:** confirmar si el agente siempre es externo. Si puede iniciar sesión, debe definirse la vinculación sin duplicar personas.
3. **Catálogo y presentaciones:** validar que la autorrelación de presentaciones representa correctamente unidad, paquete y caja y que no permite ciclos.
4. **Kardex:** confirmar que `movimiento_inventario` sea la única fuente de verdad y que no se introduzca un saldo editable paralelo.
5. **Tablas de historial:** verificar política de conservación e inmutabilidad; no deben utilizarse como sustituto indiscriminado de una auditoría transversal.
6. **Importación temporal:** definir cuánto tiempo conservar `sesion_importacion_excel` e `importacion_excel_staging` y cómo purgar únicamente sesiones cerradas.
7. **Documentos e historiales polimórficos de ventas:** comprobar restricciones que obliguen a referenciar exactamente una venta o un pago cuando corresponda.
8. **Doble sistema de autenticación:** decidir si las tablas estándar `auth_*` y `django_admin_log` son necesarias en producción.
9. **Modelo predictivo:** posponer sus tablas hasta cerrar fuente, periodicidad, horizonte, versionado y métricas.

## 14. Conclusión de diseño

La separación general responde a 3FN: cabeceras y detalles están separados, las relaciones N:M usan tablas intermedias, los catálogos reutilizables no se duplican y los hechos históricos se conservan en detalles, movimientos y aplicaciones. Las tablas que parecen numerosas en Abastecimiento y Ventas representan etapas diferentes y trazables del proceso; no deberían fusionarse solo para reducir el número de tablas.

La revisión especializada debería centrarse primero en las reglas cardinales del negocio —especialmente pedido/contenedor y presentación/conversión— antes de eliminar tablas. Las relaciones de clasificación/descuento y pagos/aplicaciones ya se normalizaron. Reducir tablas sin considerar las reglas restantes podría perder trazabilidad, romper la preparación de pedidos o mezclar hechos contables con estados temporales.
