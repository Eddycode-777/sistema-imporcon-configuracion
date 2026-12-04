# Miniplan de respaldos y restauración

## Objetivo

Recuperar PostgreSQL ante pérdida, corrupción o error operativo sin depender del
mismo servidor donde se ejecuta IMPORCON. La automatización se realizará al preparar
producción; durante desarrollo se conserva este procedimiento y se ensaya con una
base separada.

## Política propuesta para producción

- Respaldo lógico diario con `pg_dump` en formato personalizado.
- Ejecución en una cuenta técnica con permisos mínimos de lectura y respaldo.
- Cifrado antes de transferirlo.
- Almacenamiento fuera del servidor principal, por ejemplo DigitalOcean Spaces.
- Retención inicial: siete copias diarias, cuatro semanales y tres mensuales.
- Nombre con ambiente, fecha y hora; nunca incluir contraseñas en el nombre o comando.
- Registro de fecha, tamaño, checksum SHA-256 y resultado de cada ejecución.
- Alerta si el respaldo falla, queda vacío o no se carga al almacenamiento externo.

## Restauración

1. Crear una base PostgreSQL vacía y aislada.
2. Descargar y verificar el checksum del respaldo elegido.
3. Restaurar con `pg_restore`; nunca restaurar primero sobre la base productiva activa.
4. Ejecutar `manage.py migrate --check` y `manage.py check`.
5. Verificar conteos y relaciones críticas: usuarios, productos, pedidos, ventas,
   pagos, operaciones y movimientos de inventario.
6. Ejecutar pruebas de humo: login, búsqueda de producto, consulta de stock, pedido y reporte.
7. Documentar duración, errores y responsable de la prueba.
8. Solo ante un incidente real, detener escrituras, conservar evidencia y reemplazar
   la base productiva mediante un procedimiento autorizado.

## Prueba de restauración

- Realizar una prueba antes de la puesta en producción.
- Repetirla trimestralmente o después de cambios importantes de PostgreSQL, Docker o almacenamiento.
- Criterio de aceptación: restauración completa, sin FK inválidas, con stock derivable
  del kardex y con los flujos de humo funcionando.
- Medir el tiempo real de recuperación para establecer el RTO. La antigüedad máxima
  tolerada será inicialmente de 24 horas por el respaldo diario (RPO), hasta que el
  negocio justifique una frecuencia mayor.

## Exclusiones actuales

Este documento no activa tareas automáticas ni contiene credenciales. Las variables,
bucket, cifrado, programación y alertas se definirán en el entorno de producción.
