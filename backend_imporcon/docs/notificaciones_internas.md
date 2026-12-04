# Notificaciones internas

El módulo genera notificaciones persistentes únicamente para usuarios activos con rol
`ADMINISTRADOR`. No envía correos ni utiliza Brevo.

## Alertas implementadas

1. Producto con stock bajo.
2. Producto agotado.
3. Pedido de venta preparado.
4. Cuota vencida con saldo pendiente.
5. Contenedor con llegada estimada dentro de los próximos siete días.

Las alertas de inventario se sincronizan al registrar movimientos o modificar el mínimo.
La alerta del pedido se genera al cambiar su estado a `preparado`. Las cuotas y llegadas
se concilian mediante la tarea diaria.

## Tarea diaria

Después de instalar la migración se ejecuta una sola vez:

```powershell
python manage.py inicializar_notificaciones
```

Esto incorpora las condiciones de inventario y pedidos preparados que ya existían antes
de activar el módulo. Después, esos eventos se mantienen automáticamente.

```powershell
python manage.py procesar_notificaciones_diarias
```

En Ubuntu se debe programar el mismo comando diariamente mediante `cron` o un timer de
`systemd`, usando el Python del entorno virtual. El comando puede ejecutarse repetidamente:
la clave del evento y la restricción de base de datos impiden duplicados.

Opciones:

- `--dias-llegada 7`: ventana de anticipación para contenedores.
- `--retencion-dias 180`: elimina solamente notificaciones leídas, resueltas y más
  antiguas que el periodo indicado. Las no leídas y las vigentes se conservan.

## API del administrador

- `GET /api/notifications/`: listado paginado e histórico. Admite `estado`, `tipo`,
  `nivel`, `vigencia`, `q`, `pagina` y `tamano`.
- `GET /api/notifications/contador/`: cantidad no leída.
- `PATCH /api/notifications/{id}/leer/`: lectura individual.
- `POST /api/notifications/leer-todas/`: lectura masiva.
