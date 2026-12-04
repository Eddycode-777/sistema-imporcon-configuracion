# Integracion predictiva - Etapa 5

## Alcance

La etapa 5 carga los artefactos Prophet exportados en la etapa 4 y genera
pronosticos semanales. No persiste pronosticos, no calcula necesidad de compra y
no crea pedidos. Esas responsabilidades pertenecen a etapas posteriores.

El paquete actual usa datos `sintetico_demo`; por ello las respuestas incluyen
una advertencia y no deben presentarse como precision comprobada con ventas reales.

## Arquitectura

- `domain`: contratos inmutables, calendario comercial y errores del modulo.
- `application`: `GenerarPronosticoService`, DTO y puertos abstractos.
- `infrastructure`: calendario de regresores y repositorio de JSON Prophet.
- `presentation`: serializers, permisos administrativos y endpoints REST.

No se agregaron tablas. Los modelos son artefactos externos configurados mediante
`FORECASTING_MODELS_DIR`; el valor de desarrollo apunta a
`outputs/demanda_demo_v3/modelos_prophet_demo_v3_controlado`.

El paquete controlado conserva la evaluacion de las 11 familias, pero solo activa
6 modelos: 4 con estado `favorable` y 2 con estado `cautela`. Las 5 evaluaciones
`no_concluyente` y las 2 familias intermitentes no aptas quedan registradas en
`tablas/familias_sin_modelo.csv` y no pueden solicitarse al repositorio.

## Endpoints

Ambos endpoints requieren un JWT con rol `ADMINISTRADOR`.

### Listar modelos

```http
GET /api/forecasting/modelos/
```

Devuelve las familias disponibles, transformación, estado, fecha de corte,
regresores requeridos y las métricas WAPE y sesgo obtenidas en la evaluación
temporal. La interfaz presenta estas métricas como evidencia del nivel de error;
no las interpreta como garantía de precisión sobre ventas reales.

### Generar pronostico

```http
POST /api/forecasting/pronosticos/
Content-Type: application/json
```

```json
{
  "familia": "GLOBOS_LATEX",
  "fecha_desde": "2026-11-30",
  "semanas": 4
}
```

Reglas:

- `fecha_desde` debe ser lunes y posterior a la fecha de corte del modelo.
- `semanas` admite valores entre 1 y 52.
- la familia debe tener un modelo exportado.
- días hábiles, temporada baja y eventos se calculan automáticamente.

La respuesta contiene demanda semanal en piezas, intervalo de incertidumbre,
estado del modelo, origen de los datos y advertencias de uso.

## Controles de integridad

- valida la estructura del paquete y la cantidad declarada de modelos;
- evita rutas de artefactos manipuladas;
- verifica SHA-256 antes de deserializar cada modelo;
- exige la misma versión de Prophet usada en el entrenamiento;
- reutiliza modelos cargados mediante caché de proceso;
- revierte `log1p` cuando corresponde;
- rechaza NaN, infinitos y cantidades negativas de salida;
- conserva intervalos coherentes después del redondeo a piezas.

## Reentrenamiento futuro

El reentrenamiento desde PostgreSQL no forma parte de esta etapa. Se implementará
como un proceso administrativo o programado que genere una versión candidata,
la evalúe y la active de forma controlada. Nunca se entrenará un modelo durante
una solicitud de pronóstico.
