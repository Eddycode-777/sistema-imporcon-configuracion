# Dataset predictivo para Google Colab

## Objetivo

El comando `generar_dataset_demanda_demo` prepara un historial sintetico reproducible
para demostrar el flujo de entrenamiento. No mide la precision real de IMPORCON y no
escribe registros en las tablas operativas de ventas, inventario o clientes.

## Ejecucion

Desde `backend_imporcon/`:

```powershell
python manage.py generar_dataset_demanda_demo
```

La configuracion predeterminada genera semanas completas desde el lunes 7 de
noviembre de 2022 hasta el domingo 29 de noviembre de 2026, con semilla
`20261205`. La version vigente es `demo_v3` y se escribe en
`outputs/demanda_demo_v3`.

El perfil historico `v2` continua disponible para reproducir el experimento
anterior sin sobrescribir sus archivos:

```powershell
python manage.py generar_dataset_demanda_demo `
  --perfil-generacion v2 `
  --desde 2022-11-28 `
  --version-dataset demo_v2 `
  --salida ../outputs/demanda_demo_v2_reproducido
```

## Archivos para Colab

- `colab/demanda_semanal.csv`: una fila por semana y serie predictiva. `y` representa
  demanda solicitada en piezas.
- `colab/series_predictivas.csv`: diagnostico ADI/CV2 y elegibilidad inicial.
- `colab/eventos.csv`: ventanas comerciales conocidas y series relacionadas.

El directorio `auditoria/` conserva calendario, catalogo demo, clientes, pedidos y
detalles para poder reconstruir y revisar la agregacion semanal.

## Separacion temporal

- `train`: desde el 7 de noviembre de 2022 hasta el 11 de noviembre de 2024.
- `validation`: desde el 18 de noviembre de 2024 hasta el 17 de noviembre de 2025.
- `test`: desde el 24 de noviembre de 2025.

La separacion es cronologica y no debe reemplazarse por una division aleatoria.

## Limitaciones

El catalogo local actual contiene datos de desarrollo y no permite una clasificacion
empresarial definitiva. Por esta razon, la demostracion usa un catalogo sintetico
aislado de 39 productos. Cuando el catalogo real este homologado, se implementara una
fuente adicional que lea ventas confirmadas y mantenga exactamente el mismo contrato
semanal para Colab.

## Taxonomia predictiva cerrada para la demostracion

La categoria y la subcategoria organizan el catalogo. La serie predictiva es una
agrupacion analitica separada que reune productos con un comportamiento comercial
semejante; puede coincidir con una subcategoria o abarcar varias. Prophet no descubre
esta agrupacion: cada producto se asigna antes de agregar la demanda semanal.

La version siguiente del dataset contiene 13 series:

- `GLOBOS_LATEX`
- `GLOBOS_METALIZADOS`
- `BANDERINES_DECORACION`
- `MESA_DESECHABLE`
- `VELAS_Y_TORTAS`
- `EMPAQUE_REGALO`
- `FLORES_Y_ARREGLOS`
- `COTILLON_ACCESORIOS`
- `DISFRACES_CARACTERIZACION`
- `JUEGOS_AGUA`
- `ILUMINACION_EFECTOS`
- `HALLOWEEN_EXCLUSIVO`
- `NAVIDAD_ANIO_NUEVO`

`FLORES_Y_ARREGLOS` incluye flores artificiales, ramos y accesorios para arreglos.
Mantiene una presencia baja fuera de temporada y recibe influencia comercial de San
Valentin y del Dia de la Madre. Su existencia en la taxonomia no garantiza que sea
entrenada: la elegibilidad se determina despues de generar el historial mediante
semanas positivas, ADI, CV2 y comparacion temporal contra una linea base.

Todos los productos demostrativos pertenecen exactamente a una serie y cada serie
tiene al menos un producto. La unidad comun para agregar cantidades es la pieza.

## Reglas revisadas de `demo_v3`

La tercera version mantiene las reglas conocidas de domingos, feriados, clientes,
presentaciones y demanda no atendida. Ademas incorpora los siguientes ajustes:

- 106 semanas iniciales de entrenamiento, equivalentes a 735 dias entre la primera
  y la ultima observacion, para evaluar estacionalidad anual con mas de dos ciclos.
- Promedio objetivo cercano a 8 pedidos en dias normales.
- Temporada baja concentrada en junio; julio vuelve al nivel normal salvo cuando
  interviene un evento comercial, como Fiestas Patrias.
- Crecimiento gradual de 3 % anual en el volumen solicitado.
- Intensidad comercial progresiva desde 0,25 hasta 1,00 dentro de cada ventana de
  evento, en lugar de aplicar el maximo incremento desde el primer dia.
- Menor dispersion aleatoria por linea de pedido.
- Las familias exclusivas de Halloween y fin de ano no aparecen fuera de sus
  respectivas ventanas comerciales.

El paquete reproducible contiene:

- 13 series predictivas y 39 productos demostrativos.
- 212 semanas continuas y 2.756 filas semanales.
- 1.378 filas de entrenamiento, 689 de validacion y 689 de prueba.
- 10.546 pedidos y 74.066 detalles sinteticos.
- Promedio de 7,98 pedidos en dias normales, 2,22 en temporada baja, 10,14 en
  temporada media y 12,63 en temporada alta.
- Cero duplicados e inconsistencias entre demanda solicitada, vendida y no
  atendida.
- 11 familias aptas para evaluar Prophet y 2 no aptas por intermitencia.
- 4 familias con patron suave, 7 con patron erratico y 2 intermitentes.

## Validacion historica de `demo_v2`

El paquete reproducible generado para la segunda etapa contiene:

- 13 series predictivas y 39 productos demostrativos.
- 209 semanas continuas, todas identificadas por su lunes inicial.
- 2.717 filas semanales: una por semana y serie.
- 1.352 filas de entrenamiento, 676 de validacion y 689 de prueba.
- Cero duplicados por semana y serie.
- Cero valores negativos e inconsistencias entre demanda solicitada, vendida y no
  atendida.
- Conciliacion exacta entre los detalles de pedidos y la agregacion semanal.
- Cero pedidos en domingos o feriados y un maximo de 15 pedidos por dia.
- 109 dias laborables sin pedidos, conservados para representar demanda nula real.
- Cero diferencias en 19.019 comprobaciones de banderas comerciales.
- Hash SHA-256 correcto para todos los archivos declarados en el manifiesto.

`FLORES_Y_ARREGLOS` presenta 207 semanas positivas y 2 semanas en cero. Su demanda
semanal promedio durante San Valentin y Dia de la Madre es 4,83 veces la observada
fuera de esas ventanas. Su diagnostico inicial es `erratica` y `apta`, por lo que debe
compararse con la linea base durante la validacion temporal; esta clasificacion no
garantiza que Prophet sea aceptado como modelo final.

El diagnostico general deja 11 series aptas y 2 no aptas. Las no aptas continúan
siendo `HALLOWEEN_EXCLUSIVO` y `NAVIDAD_ANIO_NUEVO` debido a su alta intermitencia.
