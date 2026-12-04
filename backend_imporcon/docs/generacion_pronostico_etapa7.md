# Etapa 7: generación del pronóstico para planificación

## Endpoint

`POST /api/forecasting/pronosticos/planificacion/`

Requiere autenticación y rol `ADMINISTRADOR`.

```json
{
  "fecha_estimada_llegada": "2027-02-10",
  "semanas_cobertura": 4,
  "familias": ["COTILLON_ACCESORIOS", "GLOBOS_LATEX"]
}
```

La lista solo admite familias incluidas en el paquete controlado activo. Una
familia con evaluacion `no_concluyente`, como `MESA_DESECHABLE`, se conserva en
los resultados de evaluacion pero no puede solicitarse para pronosticar.

## Regla temporal

Prophet trabaja con semanas que comienzan en lunes. El sistema inicia en el
primer lunes posterior a la fecha actual y a la fecha de corte de los modelos.
La semana que contiene la fecha estimada de llegada se incluye en
`demanda_hasta_llegada`. La cobertura empieza el lunes de la semana siguiente.

Esta convención evita mezclar semanas parciales con las semanas completas que
se utilizaron para entrenar y evaluar los modelos.

## Proceso

Por cada familia solicitada el caso de uso:

1. valida que exista un modelo exportado;
2. construye el calendario semanal futuro;
3. calcula días hábiles y temporadas comerciales;
4. ejecuta el artefacto Prophet correspondiente;
5. aplica la transformación inversa cuando el modelo usa `log1p`;
6. normaliza resultados negativos a cero;
7. separa demanda hasta llegada y demanda de cobertura;
8. suma los intervalos de la cobertura;
9. devuelve el estado y las advertencias del modelo.

## Respuesta

La respuesta contiene un elemento por familia. Además de los totales conserva
el detalle semanal, de modo que el cálculo pueda explicarse y auditarse.

```json
{
  "fecha_estimada_llegada": "2027-02-10",
  "fecha_inicio_pronostico": "2026-11-30",
  "fecha_inicio_cobertura": "2027-02-15",
  "semanas_hasta_llegada": 11,
  "semanas_cobertura": 4,
  "resultados": [
    {
      "familia": "GLOBOS_LATEX",
      "demanda_hasta_llegada": 42000,
      "demanda_cobertura": 25000,
      "limite_inferior": 19000,
      "limite_superior": 33000,
      "estado_modelo": "favorable",
      "transformacion": "log1p",
      "advertencias": [],
      "pronosticos_hasta_llegada": [],
      "pronosticos_cobertura": []
    }
  ]
}
```

`limite_inferior` y `limite_superior` representan el intervalo agregado de las
semanas de cobertura. Todavía no equivalen a una cantidad de compra: para eso
se deben descontar existencias, reservas y abastecimiento en tránsito en la
etapa de cálculo de necesidad.

El horizonte completo, llegada más cobertura, no puede superar 52 semanas.
