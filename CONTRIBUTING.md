# Guía de contribución

## Ramas

- Las ramas `feature/*` se crean desde `develop` y se integran nuevamente en `develop`.
- Las ramas `release/*` se crean desde `develop` y se integran en `main` y `develop`.
- Las ramas `hotfix/*` se crean desde `main` y se integran en `main` y `develop`.
- No se realizan cambios directos en `main` ni `develop` después de habilitar sus reglas de protección.

Ejemplos:

```text
feature/busqueda-proveedores
release/v1.0
hotfix/corregir-texto-dashboard
```

## Commits

Los mensajes siguen el formato:

```text
tipo(ambito): descripcion breve
```

Tipos habituales: `feat`, `fix`, `docs`, `test`, `refactor` y `chore`.

Ejemplos:

```text
feat(dashboard): incluir proveedores en la busqueda
fix(dashboard): corregir texto de la version estable
docs(pgcs): actualizar evidencias de la liberacion
```

## Pull Requests

Todo cambio debe integrarse mediante un Pull Request que incluya:

- Objetivo y Issue relacionado.
- Resumen de los cambios.
- Prueba realizada y resultado.
- Impacto o riesgo.
- Checklist de verificación.

El Pull Request debe ser revisado por un integrante distinto de su autor antes de fusionarse.

## Conflictos y verificación

Cuando exista un conflicto, se debe revisar la intención de ambas ramas, resolver el contenido, ejecutar la verificación correspondiente y registrar la resolución en un commit. No es suficiente eliminar los marcadores de conflicto.

Antes de solicitar una revisión, compruebe que no se incluyan archivos `.env`, credenciales, entornos virtuales, dependencias instaladas, logs o archivos temporales.
