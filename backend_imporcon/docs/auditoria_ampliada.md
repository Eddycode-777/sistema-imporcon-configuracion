# Evidencia de ampliación del módulo de auditoría

Fecha de verificación: 30 de noviembre de 2026 (America/La_Paz).

## Diagnóstico y solución aplicada

El sistema ya tenía una sola bitácora (`ModeloAuditoriaAcceso`) para eventos de
seguridad y algunos eventos de clientes. Se amplió ese mismo modelo y su flujo de
registro; no se creó una segunda bitácora.

Antes se consultaban principalmente login, logout, OTP, bloqueo, contraseñas,
creación y estado de usuarios y revocación de sesiones. También existían eventos
de activación, cambio de correo, política, recuperación e historial de clientes,
aunque la pantalla no representaba correctamente todos los valores del backend.

Ahora se incorporan, donde la operación existe:

- Seguridad: cambio de rol y modificación de permisos.
- Productos: creación, modificación y desactivación.
- Abastecimiento: finalización de recepción y correcciones permitidas.
- Inventario: ajuste, pérdida, recuperación y corrección; el evento referencia la
  acción u operación de inventario y no duplica sus cantidades.
- Ventas: confirmación.
- Cobros: registro y anulación.

No se creó una anulación de venta porque el sistema no tiene ese caso de uso. El
tipo `VENTA_ANULADA` queda reservado en el catálogo técnico, pero actualmente no
se genera ni se presenta como una operación disponible. Tampoco se agregó una
ruta para modificar permisos: el servicio interno queda auditado y transaccional,
pero la API actual de roles continúa siendo solo de consulta.

El evento histórico `CAMBIO_ESTADO` significa cambio del estado de una cuenta de
usuario. En la interfaz aparece como **Estado de usuario cambiado** y se relaciona
con el usuario afectado.

## Datos registrados

Además de identificador, fecha/hora, actor, evento, severidad, resultado, IP y
descripción, la bitácora admite módulo, tipo e identificador del objeto, motivo,
cambios anteriores/posteriores seleccionados explícitamente, contexto de solicitud
y correlación. Se conserva `actor_username` como referencia histórica si la
relación con el usuario desaparece.

Las claves estructuradas que contengan contraseña, OTP, token, autorización o
secreto se eliminan antes de persistir. No se serializan cuerpos completos de las
solicitudes. `X-Forwarded-For` solo se acepta cuando `REMOTE_ADDR` pertenece a
`TRUSTED_PROXY_IPS`; en los demás casos se usa la dirección directa.

Los eventos de operaciones exitosas se escriben dentro de la misma transacción que
el cambio de negocio. La línea del archivo se emite después del commit. Una
reversión elimina también el evento de éxito. Las claves de correlación de casos
idempotentes evitan duplicar tanto la fila como la línea del archivo.

## Consulta y protección

- `GET /api/security/auditoria/` sigue limitado al rol `ADMINISTRADOR`.
- El endpoint no implementa POST, PUT, PATCH ni DELETE.
- Actor, fecha y resultado se generan en backend, no desde el formulario Angular.
- Los registros anteriores se mantienen y los campos nuevos aceptan valores nulos.
- La eliminación de un usuario deja el evento y su nombre histórico (`SET_NULL`).
- La pantalla permite filtrar por tipo, módulo, usuario, severidad, resultado y
  rango de fechas; mantiene paginación descendente por fecha y muestra objeto,
  motivo, cambios, contexto y correlación en el detalle.
- El contador indica expresamente que representa eventos coincidentes con los
  filtros aplicados.

La protección es a nivel de aplicación y relaciones de base de datos. No se afirma
inmutabilidad absoluta: un administrador con acceso directo a PostgreSQL aún puede
alterar registros.

## Comportamiento de “Login exitoso directo (sin 2FA)”

No es un modo especial de pruebas. `ModeloUsuario.usa_2fa` tiene valor predeterminado
`True`; los usuarios nuevos también se crean con 2FA activo. El login directo solo
ocurre cuando el propio usuario tiene `usa_2fa=False`, opción gestionada por el
perfil y protegida mediante verificación de contraseña. No se cambió esta política
porque corresponde al comportamiento actualmente definido por el sistema.

## Pruebas y resultados reales

Ejecutadas en una base de datos temporal creada por Django, sin datos de producción:

- Matriz focalizada de comprobación de auditoría: 13 aprobadas, 0 fallas.
- Suites completas de `security`, `catalog`, `inventory`, `supply` y `sales`:
  334 ejecutadas; 323 satisfactorias, 11 omitidas por condiciones ya declaradas
  y 0 fallas.
- `python manage.py check`: sin problemas.
- `python manage.py makemigrations --check --dry-run`: sin cambios pendientes.
- `npm run build`: compilación aprobada. Permanecen dos advertencias no bloqueantes
  ya identificadas: presupuesto SCSS de `pedido-detail` y dependencia CommonJS
  `qrcode`.

En los escenarios persistentes focalizados se esperaban 11 eventos: cambio de rol
(1), productos (3), recepción (2), inventario (2), venta/cobro (2) y anulación de
cobro (1). Los 11 estuvieron presentes con actor, objeto, resultado y ausencia de
duplicados correctos.

`Registro correcto = 11 / 11 × 100 = 100 %` para esos escenarios ejecutados.

“Registrado correctamente” significa: evento presente, campos obligatorios y actor
correctos, resultado coherente y ningún duplicado involuntario. Por separado se
comprobó que una transacción revertida no deja un evento de éxito. Este porcentaje
no representa todas las operaciones posibles del sistema, solo la matriz automatizada
indicada.

## Procedimiento de demostración

1. Aplicar la migración en desarrollo con `python manage.py migrate`.
2. Iniciar sesión como administrador y abrir **Auditoría**.
3. En otra sección, crear o modificar un producto, finalizar una recepción,
   confirmar una pérdida/recuperación de inventario o confirmar una venta.
4. Volver a Auditoría y filtrar por el módulo correspondiente y el rango de fechas.
5. Abrir **Ver detalle** y verificar actor, objeto afectado, descripción, motivo,
   cambios/contexto y correlación cuando corresponda.
6. Repetir una operación idempotente de inventario y comprobar que no aparece un
   evento duplicado.

## Migración

La migración `security/0010` agrega los campos e índices, amplía el catálogo de
eventos, asigna el módulo `CLIENTES` a eventos históricos de clientes y completa el
nombre histórico del actor cuando es posible. Debe aplicarse primero en desarrollo
y con el respaldo habitual antes de cualquier despliegue posterior.

