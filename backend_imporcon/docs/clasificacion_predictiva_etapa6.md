# Etapa 6: clasificación predictiva de productos

## Objetivo

Relacionar cada producto con la familia de demanda que le corresponde, sin
duplicar productos, modelos Prophet ni resultados de pronóstico.

## Diseño relacional

- `familia_predictiva` es el catálogo maestro de las 13 familias de demanda.
- `producto.familia_predictiva_id` es una clave foránea opcional.
- Una familia puede agrupar muchos productos y cada producto puede pertenecer
  como máximo a una familia.
- `ON DELETE PROTECT` evita eliminar una familia que tenga productos asociados.
- La relación admite `NULL` para productos nuevos, pendientes de clasificación
  o que no deban participar todavía en el pronóstico.

El diseño cumple tercera forma normal: nombre, código y descripción de la
familia se almacenan una sola vez; `producto` conserva únicamente la clave
foránea. Las métricas, transformaciones y artefactos Prophet no se repiten en
esta tabla porque pertenecen a la versión del modelo entrenado.

## Contrato REST

- `GET /api/forecasting/familias/`: lista las familias activas para el selector.
- `POST /api/catalog/productos/`: admite `familia_predictiva_id` opcional.
- `PATCH /api/catalog/productos/{id}/`: permite asignar otra familia o enviar
  `null` para dejar el producto pendiente de clasificación.

La consulta de familias y la modificación de productos están restringidas al
rol `ADMINISTRADOR` mediante los permisos existentes.

## Interfaz Angular

Los formularios de alta y edición incluyen el campo opcional “Familia
predictiva”. La ficha muestra la clasificación elegida y el resumen del
catálogo informa cuántos productos activos continúan sin clasificar.

## Alcance

Esta etapa clasifica productos. No reentrena modelos ni genera compras. La
agregación del historial real por familia y el reentrenamiento desde el sistema
se implementarán en la etapa correspondiente del flujo predictivo.
