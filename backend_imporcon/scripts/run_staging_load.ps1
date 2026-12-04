param(
    [ValidateRange(1, 1000)]
    [int]$Users = 20,

    [ValidateRange(1, 1000)]
    [int]$SpawnRate = 4,

    [ValidatePattern('^\d+[smh]$')]
    [string]$RunTime = '30s',

    [switch]$Web
)

$ErrorActionPreference = 'Stop'

$backendRoot = Split-Path -Parent $PSScriptRoot
$repositoryRoot = Split-Path -Parent $backendRoot
$composeFile = Join-Path $repositoryRoot 'compose.staging.yml'
$envFile = Join-Path $repositoryRoot '.env.staging'
$python = Join-Path $backendRoot 'venv\Scripts\python.exe'
$locustFile = Join-Path $backendRoot 'locustfile.py'
$resultsDirectory = Join-Path $repositoryRoot 'outputs\test_results'
$csvPrefix = Join-Path $resultsDirectory 'locust_staging'

if (-not (Test-Path $python)) {
    throw "No se encuentra el entorno virtual del backend en: $python"
}

if (-not (Test-Path $envFile)) {
    throw "Copia .env.staging.example como .env.staging antes de ejecutar la prueba."
}

$tokenOutput = & docker compose --env-file $envFile -f $composeFile exec -T backend `
    python manage.py shell -c `
    "from apps.security.infrastructure.jwt_handler import ManejadorJWT; print(ManejadorJWT().generar_access_token({'id_usuario': 0, 'username': 'carga_staging', 'id_rol': 1, 'nombre_rol': 'ADMINISTRADOR'}, 60))"

if ($LASTEXITCODE -ne 0) {
    throw 'No se pudo generar el token temporal dentro del staging.'
}

$env:LOCUST_ACCESS_TOKEN = ($tokenOutput | Select-Object -Last 1).Trim()
New-Item -ItemType Directory -Force -Path $resultsDirectory | Out-Null

try {
    if ($Web) {
        Write-Host 'Interfaz de Locust disponible en http://localhost:8089'
        Write-Host "La prueba utiliza $Users usuarios, una tasa de $SpawnRate usuarios/s y una duración de $RunTime."
        Write-Host 'Después de obtener la captura, presiona Ctrl+C en esta terminal.'

        & $python -m locust -f $locustFile `
            --web-host '127.0.0.1' `
            --web-port 8089 `
            --autostart `
            --users $Users `
            --spawn-rate $SpawnRate `
            --run-time $RunTime `
            --host 'http://localhost:8080' `
            --csv $csvPrefix
    }
    else {
        & $python -m locust -f $locustFile `
            --headless `
            --users $Users `
            --spawn-rate $SpawnRate `
            --run-time $RunTime `
            --host 'http://localhost:8080' `
            --csv $csvPrefix `
            --only-summary
    }

    if ($LASTEXITCODE -ne 0) {
        throw "Locust finalizó con el código $LASTEXITCODE."
    }
}
finally {
    Remove-Item Env:LOCUST_ACCESS_TOKEN -ErrorAction SilentlyContinue
}
