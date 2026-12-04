# Etapas 8 y 9: necesidad y distribución de compra

## Alcance

El caso de uso genera una recomendación consultiva. No guarda una planificación,
no crea pedidos y nunca confirma una compra. La persistencia de planificaciones y
la integración con Abastecimiento corresponden a las etapas 10 y 11.

La API está protegida para la administradora:

```http
POST /api/forecasting/necesidades-compra/
```

## Datos consultados

El adaptador de lectura combina los datos existentes, sin duplicar tablas:

- Catálogo: productos activos, familia predictiva y presentaciones activas.
- Inventario: movimientos, apertura y stock mínimo por producto.
- Ventas: reservas activas y ventas confirmadas de periodos comparables.
- Abastecimiento: cantidades embarcadas de pedidos confirmados con fecha estimada
  de llegada y todavía no ingresadas al inventario.

El stock físico se obtiene del libro de movimientos de Inventario. Si un producto
no tiene apertura, el stock se considera desconocido; no se sustituye por cero.

Solo se cuentan ingresos en tránsito cuya cantidad se puede expresar de forma
inequívoca en piezas. Una línea ambigua se excluye y se informa como advertencia.

## Cálculo por familia

```text
stock disponible = stock físico - reservado

stock proyectado a la llegada =
    stock disponible
    + ingresos con llegada anterior o igual a la fecha solicitada
    - demanda pronosticada hasta la llegada

necesidad recomendada = máximo(
    0,
    demanda durante la cobertura
    + stock mínimo
    - stock proyectado a la llegada
    - ingresos posteriores a la llegada y anteriores al fin de cobertura
)
```

Si falta la apertura de algún producto, la necesidad queda en `null` y el estado
es `datos_incompletos`. Esto evita presentar una recomendación basada en un saldo
inventado.

## Distribución entre productos

La participación automática se calcula con ventas confirmadas de las mismas
semanas ISO de los dos años anteriores:

```text
participación = ventas comparables del producto / ventas comparables de la familia
```

- Los productos inactivos quedan excluidos.
- Los productos activos sin historial se devuelven con
  `producto_nuevo_sin_historial = true`.
- Los porcentajes históricos se ajustan a cuatro decimales y suman exactamente
  `100.0000`.
- Si hay varios productos y ninguno tiene historial, no se inventa una división:
  el estado es `requiere_distribucion_manual`.
- La distribución manual debe referenciar productos activos de la misma familia y
  sumar exactamente 100 %.
- La asignación de piezas usa restos mayores para conservar exactamente la
  necesidad total de la familia.
- La compra se redondea hacia arriba usando la presentación activa con mayor
  factor base. Se devuelve también el excedente producido por el empaque.

## Ejemplo de solicitud

```json
{
  "fecha_estimada_llegada": "2027-02-10",
  "semanas_cobertura": 4,
  "familias": ["GLOBOS_LATEX"],
  "distribuciones_manuales": [
    {
      "familia": "GLOBOS_LATEX",
      "participaciones": [
        {"producto_id": 15, "porcentaje": "60.0000"},
        {"producto_id": 18, "porcentaje": "40.0000"}
      ]
    }
  ]
}
```

`distribuciones_manuales` es opcional. La respuesta contiene una recomendación por
familia y una lista de productos apta para edición en la interfaz de la etapa 10.

## Estados del cálculo

- `calculada`: necesidad y distribución disponibles.
- `requiere_distribucion_manual`: existe necesidad, pero falta una participación
  fiable entre varios productos sin historial.
- `datos_incompletos`: falta información indispensable de inventario.
- `sin_productos`: la familia no tiene productos activos clasificados.

El estado de confiabilidad del modelo (`favorable`, `cautela` o
`no_concluyente`) se conserva aparte del estado del cálculo comercial.
