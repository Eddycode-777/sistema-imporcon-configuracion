# Sistema ImPorCon

Sistema web para apoyar la gestión comercial, inventario, abastecimiento, ventas y reportes de ImPorCon. El proyecto está compuesto por un backend desarrollado con Django y un frontend desarrollado con Angular.

**Versión del producto:** 1.0.1

## Estructura

- `backend_imporcon/`: API, reglas de negocio, migraciones y pruebas del backend.
- `frontend_imporcon/`: interfaz web Angular y pruebas del frontend.
- `estructura_imporcon.sql`: referencia de la estructura de base de datos.
- `compose.staging.yml`: configuración de contenedores para el entorno de staging.

## Requisitos

- Python 3.13 o compatible con las dependencias del backend.
- Node.js 22 y npm.
- PostgreSQL para la ejecución completa del backend.

## Backend

Desde la raíz del repositorio, en PowerShell:

```powershell
cd backend_imporcon
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements\base.txt
```

Antes de ejecutar Django, cree `backend_imporcon/.env` a partir de la configuración de ejemplo disponible y complete los valores locales. El archivo `.env` no debe almacenarse en Git.

```powershell
python manage.py migrate
python manage.py runserver
```

## Frontend

```powershell
cd frontend_imporcon
npm ci
npm start
```

Para verificar la compilación:

```powershell
npm run build
```

## Control de versiones

El repositorio utiliza una estrategia basada en Git Flow:

- `main`: versiones estables.
- `develop`: integración del siguiente incremento.
- `feature/*`: desarrollo de funcionalidades desde `develop`.
- `release/*`: estabilización de versiones desde `develop`.
- `hotfix/*`: correcciones urgentes desde `main`.

Las reglas de contribución se encuentran en [CONTRIBUTING.md](CONTRIBUTING.md).
