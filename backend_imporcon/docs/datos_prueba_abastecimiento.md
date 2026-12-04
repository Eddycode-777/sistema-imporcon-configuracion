# Datos de prueba de Abastecimiento

El comando `seed_supply_test_data` carga únicamente un agente de compra y los
proveedores identificados en el fragmento de Excel de prueba. No crea pedidos,
productos ni sesiones de importación y no procesa el archivo Excel.

## Ubicación

```text
apps/supply/management/commands/seed_supply_test_data.py
```

## Uso

Ejecutar desde `backend_imporcon/` con el entorno virtual activo:

```powershell
python manage.py seed_supply_test_data
```

El comando es idempotente: una segunda ejecución conserva los registros que ya
existen y no genera duplicados.

Para revisar lo que haría sin guardar datos:

```powershell
python manage.py seed_supply_test_data --dry-run
```

Para volver a aplicar los valores del script sobre los códigos existentes:

```powershell
python manage.py seed_supply_test_data --actualizar
```

Para crear únicamente los proveedores, sin crear ni relacionar un agente:

```powershell
python manage.py seed_supply_test_data --solo-proveedores
```

Si se combina con `--actualizar`, se actualizan los datos comerciales pero se
conserva cualquier agente que ya estuviera relacionado con un proveedor.

El nombre del agente se puede personalizar:

```powershell
python manage.py seed_supply_test_data --agente-nombre "Sunyon pruebas"
```

## Pedido formal 2026-G1

El comando separado `seed_pedido_2026_g1` crea un pedido en estado
`en_preparacion` con los diez productos de la pestaña `2026-G1`. Las líneas quedan
en estado de planificación `listo`, con cantidad total en piezas, unidad `PCS`,
precio RMB y proveedor. No crea detalles del Excel, contenedor, recepción ni
movimientos de inventario.

```powershell
python manage.py seed_pedido_2026_g1
```

Opciones disponibles:

```powershell
# Vista previa sin escribir datos
python manage.py seed_pedido_2026_g1 --dry-run

# Reaplica los datos del Excel y elimina líneas extra únicamente del pedido de prueba
python manage.py seed_pedido_2026_g1 --actualizar

# Reemplaza únicamente el pedido de prueba, si todavía está en preparación
python manage.py seed_pedido_2026_g1 --recrear
```

Después de ejecutarlo:

1. Abrir el pedido identificado como `PRUEBA IMPORTACIÓN 2026-G1`.
2. Revisar o descargar la planificación.
3. Ejecutar «Pasar a gestión con el agente» para generar la Lista formal.
4. Importar el archivo Excel incluyendo `2026-G1`, `paking list`, `invoice`,
   `queda en botega` y `NO ENTREGA`.
5. Excluir `2026-G`, `Hoja1` y `Hoja2`.

El comando es idempotente y nunca elimina pedidos ajenos. `--recrear` se rechaza
si el pedido de prueba ya dejó el estado de preparación.

## Datos incluidos

- Agente predeterminado: `Agente G (pruebas)`.
- Proveedores: `ZHENG YANG`, `A3-6367`, `D3-7966` y `C1-1599`.
- Todos los proveedores quedan relacionados con el agente de prueba.
- Para `C1-1599` se conservan juntos los teléfonos `18006516222` y `85296261`,
  porque ambos aparecen bajo el mismo `Shop N°` en el fragmento proporcionado.
