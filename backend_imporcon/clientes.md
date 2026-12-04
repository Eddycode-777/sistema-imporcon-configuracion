Gestión de Clientes — IMPORCON

1. Contexto y objetivo
   Implementar el módulo de Gestión de Clientes del sistema web de IMPORCON S.R.L., utilizando Django, Django REST Framework, PostgreSQL, Angular, TypeScript y Tailwind CSS.
   Mantener una solución sencilla, proporcionada a un proyecto de grado individual. Revisar y reutilizar los modelos, permisos, componentes y auditoría existentes antes de crear nuevas estructuras.
   Administrar los datos personales y condiciones comerciales de los clientes. Permitir consultar sus compras y deudas mediante las integraciones con Ventas y cobros.
   Los clientes son personas, tengan o no tienda. No tendrán cuentas de usuario ni acceso al sistema.
2. Alcance

- Registrar, consultar, editar, desactivar y reactivar clientes.
- Buscar por nombre, cédula o teléfono.
- Mantener datos de contacto y una referencia personal opcional.
- Clasificar manualmente a los clientes como nuevos o fijos.
- Configurar los descuentos habituales de ambas clasificaciones.
- Habilitar o suspender crédito.
- Consultar compras, créditos activos, abonos y saldos pendientes.
- Conservar historial de cambios relevantes.

3. Límites y responsabilidades
   Función Módulo responsable
   Identificación, contacto y clasificación Clientes
   Configuración de descuentos habituales Clientes
   Aplicación del descuento a una operación Ventas
   Habilitación o suspensión de crédito Clientes
   Ventas a crédito, abonos y deuda anterior Ventas y cobros
   Pedidos, entregas y devoluciones Ventas
   Generación e impresión de comprobantes Ventas o cobros
   Envío de comprobantes por correo Acción desde Ventas/cobros, mediante el servicio de notificaciones
   Consulta del historial y saldo en la ficha Clientes

No implementar afiliaciones, membresías, contratos generales de cliente, tiendas, rutas de distribución, firma digital ni portal de clientes.
No incorporar intereses, vencimientos, límites monetarios o reglas de morosidad que la empresa no haya definido.
No mantener un saldo editable directamente en la ficha del cliente ni duplicar las tablas financieras de otros módulos. 4. Datos del cliente
Registrar:

- Nombre completo.
- Cédula de identidad.
- Teléfono o celular.
- Correo electrónico opcional.
- Contacto de referencia opcional: nombre, teléfono y relación.
- Clasificación: nuevo o fijo.
- Estado de crédito: habilitado o suspendido.
- Observaciones comerciales.
- Estado activo o inactivo.
  El nombre es obligatorio. Permitir crear la ficha con identificación o contacto pendientes, pero exigir la cédula antes de confirmar una nueva venta a crédito.
  Mantener un identificador técnico estable. No utilizar nombre, teléfono, correo o cédula como clave primaria.
  La corrección de datos personales no crea otro cliente ni altera sus compras anteriores.
  Identificación y duplicados
- Permitir nombres repetidos.
- Conservar la cédula como texto y mantener sus componentes identificativos, incluidos complementos cuando existan.
- Evitar duplicados mediante una representación normalizada del documento completo.
- Considerar también clientes inactivos al buscar duplicados.
- No imponer una longitud fija de cédula por suposición.
- No declarar teléfonos o correos únicos: varias personas podrían compartirlos.
- Mostrar posibles coincidencias antes de crear otra ficha.
- No fusionar clientes automáticamente.
  Registrar una cédula no significa haber verificado su identidad mediante un servicio externo.
  Contacto de referencia
  Permitir una referencia por cliente. Si se registra, solicitar nombre y teléfono; la relación puede ser opcional.
  No crear otra ficha de cliente para esa referencia. No convertirla en destinataria automática de comprobantes ni información sobre deudas.

5. Flujo de registro y mantenimiento
1. Buscar si el cliente ya existe.
1. Completar sus datos personales y contactos disponibles.
1. Seleccionar su clasificación.
1. Decidir si se habilita el crédito.
1. Guardar la ficha.
   Guardar no genera ventas, deuda, pagos, correos ni cuentas de usuario.
   Como propuesta técnica inicial, utilizar:

- Clasificación: nuevo.
- Estado: activo.
- Crédito: suspendido hasta habilitación expresa.
  Permitir registrar directamente como fijo a un cliente que la propietaria ya conoce. La fecha de registro en el sistema no determina su antigüedad comercial.
  La Administradora puede modificar sus datos, clasificación y estado de crédito, conservando auditoría.
  Desactivación
  Desactivar impide nuevas ventas para ese cliente, pero conserva compras, deudas y abonos.
  Permitir consultar su historial y registrar pagos de obligaciones existentes desde cobros. No eliminar una deuda por desactivar al cliente.
  La suspensión de crédito es independiente: permite continuar vendiendo al contado.

6. Clasificación y descuentos
   Mantener únicamente estas dos clasificaciones:
   Clasificación Descuento inicial
   Nuevo 10 %
   Fijo 20 %

La Administradora decide la clasificación. No cambiarla automáticamente por antigüedad, parentesco, frecuencia o monto de compras.
Configuración
Permitir editar los dos porcentajes desde la interfaz.
Definir el máximo una sola vez en la configuración del backend:
MAX_DESCUENTO_PORCENTAJE = 50

Aceptar porcentajes entre 0 % y 50 % inclusive. Validar en backend y añadir restricciones coherentes en base de datos. La interfaz también debe impedir valores fuera del rango.
No crear una pantalla para modificar el máximo del 50 % en esta versión. Un cambio futuro de ese límite requiere una actualización técnica coordinada.
Usar valores decimales; no coma flotante para porcentajes o dinero.
Inicializar los porcentajes mediante una migración de datos. No restablecerlos cada vez que se despliega el sistema.
Relación con Ventas
Ventas propone el descuento vigente de la clasificación. La Administradora también puede seleccionar «Sin descuento».
No incorporar porcentajes individuales por cliente ni otras promociones en esta versión.
Cada venta confirmada conserva el porcentaje y monto realmente aplicados. Cambiar posteriormente la clasificación o los porcentajes no modifica ventas anteriores.
Si cambia la configuración mientras una venta está en borrador, mostrar el cambio y revisar el descuento antes de confirmar.
Las compras de mostrador sin cliente identificado utilizan el porcentaje vigente de nuevo, inicialmente 10 %. No mantener otro porcentaje independiente para mostrador.
La base de cálculo y el redondeo se definirán en Ventas. 7. Habilitación de crédito
Mantener las opciones:

- Habilitado.
- Suspendido.
  Solo la Administradora puede modificarlas. Conservar responsable, fecha y motivo del cambio.
  Ser cliente fijo no habilita automáticamente el crédito.
  Para confirmar una nueva venta a crédito, Ventas deberá comprobar:

1. Cliente identificado y activo.
2. Cédula registrada.
3. Crédito habilitado.
4. Revisión de la deuda actual y del nuevo importe pendiente.
   Tener deuda previa no bloquea automáticamente otra venta. La propietaria decide al confirmar.
   Mostrar:

- Deuda actual.
- Nuevo importe que quedará pendiente después del pago inicial, si existe.
- Deuda resultante.
  No establecer un límite monetario automático. Suspender el crédito permite continuar con ventas al contado y recibir abonos.

8. Deudas anteriores e historial
   Consultar saldos desde Ventas y cobros. No permitir escribir libremente el saldo en la ficha.
   Contemplar una apertura de deuda anterior por cliente, gestionada en cobros, con:

- Importe.
- Explicación.
- Fecha de registro.
- Responsable.
- Fecha de origen, solamente si se conoce.
  No inventar ventas antiguas para representar una deuda.
  Si todavía no se revisó o incorporó el saldo anterior, mostrar «Saldo anterior pendiente de revisión». No presentar un saldo incompleto como deuda total definitiva.
  El estado de incorporación de deuda pertenece a cobros. Antes de autorizar nuevo crédito con información completa, finalizar esa revisión.
  Permitir registrar clientes y deudas antiguas aunque falte completar información personal, señalando lo pendiente. Esto no autoriza nuevas ventas a crédito sin los requisitos correspondientes.
  No eliminar deudas por antigüedad, suspensión o desactivación. No marcar automáticamente como vencida una deuda sin fecha de vencimiento acordada.
  Cuando Ventas y cobros todavía no estén implementados, mostrar «Información no disponible», sin simular deuda cero.

9. Comprobantes y correo
   Guardar el correo como dato opcional, tanto para clientes nuevos como fijos.
   La propietaria decide cuándo enviar un comprobante. El envío se inicia desde la venta o el cobro, mostrando previamente el destinatario.
   No enviar correos por registrar o editar la ficha.
   Permitir imprimir comprobantes sin exigir correo. Las ventas ocasionales al contado pueden realizarse sin una ficha personal, según el flujo que se defina en Ventas.
   Una venta a crédito siempre corresponde a un cliente identificado; no usar una ficha genérica para acumular deudas de diferentes personas.
   La fotografía del comprobante firmado es opcional y se vincula a la venta a crédito. No constituye una afiliación general.
10. Modelo de datos propuesto
    Tabla cliente
    Campo Tipo y regla
    id Identificador técnico estable.
    nombre_completo Texto obligatorio, no único.
    ci Texto opcional al registrar.
    ci_normalizada Valor derivado para controlar duplicados; no editable independientemente.
    telefono Texto opcional.
    correo Correo opcional, no único.
    referencia_nombre Texto opcional.
    referencia_telefono Texto opcional.
    referencia_relacion Texto opcional.
    clasificacion Nuevo o fijo; referencia a su configuración.
    estado_credito Habilitado o suspendido.
    observaciones Texto opcional.
    activo Booleano.
    creado_por / actualizado_por Referencias a usuarios autorizados.
    fecha_creacion / fecha_actualizacion Fecha y hora del servidor.

Adaptar el almacenamiento de los componentes de la cédula a las convenciones existentes, sin perder información.
No añadir contraseña, tienda, saldo editable, límite monetario o descuento individual.
Tabla descuento_clasificacion
Campo Tipo y regla
clasificacion Clave única: nuevo o fijo.
porcentaje Decimal de hasta dos decimales, entre 0 y 50.
actualizado_por Usuaria que realizó el cambio.
fecha_actualizacion Fecha y hora del servidor.

Mantener exactamente dos registros. No ofrecer creación ni eliminación de clasificaciones.
Auditoría
Reutilizar la auditoría existente para cambios de:

- Identificación.
- Clasificación.
- Habilitación de crédito.
- Activación o desactivación.
- Porcentajes de descuento.
  Conservar valores anteriores y nuevos, responsable y fecha. No crear otro sistema completo de auditoría.
  Las tablas de ventas, pagos, aperturas de deuda y comprobantes se definirán una sola vez en sus módulos.

11. Pantallas y permisos
    Crear:
1. Listado de clientes: búsqueda, filtros y paginación.
1. Ficha del cliente: datos personales, referencia, condiciones comerciales y consulta de historial.
1. Configuración de descuentos: dos porcentajes editables y máximo visible.
   La Administradora gestiona el módulo y consulta los datos personales y deudas.
   No conceder permisos adicionales al Encargado por suposición. Los permisos futuros de Ventas deberán definirse expresamente.
   Validar permisos en backend y frontend. No crear endpoints públicos ni accesos para clientes.
   Evitar sobrescrituras silenciosas cuando existan cambios concurrentes de configuración.
1. Criterios de aceptación
1. Crear un cliente no crea un usuario, venta, deuda ni envío de correo.
1. Registrar clientes sin tienda y con cédula inicialmente pendiente.
1. Impedir una nueva venta a crédito sin identificación requerida o con crédito suspendido.
1. Buscar por nombre, cédula y teléfono.
1. Evitar duplicar una identidad normalizada, incluso si el cliente anterior está inactivo.
1. Permitir teléfonos y correos compartidos sin fusionar personas.
1. Registrar una referencia opcional sin usarla como destinataria automática.
1. Inicializar descuentos en 10 % y 20 %.
1. Aceptar 0 % y 50 %; rechazar negativos, 50,01 % y 100 % también en backend.
1. Conservar los descuentos de ventas confirmadas ante cambios posteriores.
1. Aplicar a mostrador el porcentaje vigente de nuevo.
1. Suspender crédito sin impedir ventas al contado ni abonos.
1. Mostrar la deuda resultante antes de confirmar nuevo crédito.
1. Distinguir saldo pendiente de revisión, información no disponible y saldo confirmado de cero.
1. Conservar deudas e historial al desactivar clientes.
1. Mantener comprobantes, fotografías firmadas y envíos dentro de sus operaciones de origen.
1. Rechazar accesos y cambios desde roles no autorizados.
1. Instrucciones de implementación y entrega
   Implementar primero las funciones propias de Clientes. Conectar historial y saldos cuando existan los servicios de Ventas y cobros.
   No simular transacciones reales para completar pantallas ni implementar operaciones financieras dentro de Clientes.
   Entregar modelos, migraciones, validaciones de backend, pantallas y comprobaciones relevantes de permisos, duplicados y límites de descuento.
   Documentar las integraciones pendientes con Ventas: cálculo definitivo del descuento, pagos, apertura de deuda, comprobantes, entregas y devoluciones.
