# Instalador del modelo de futbol para Windows (documento maestro, Bloque 7).
# Se ejecuta con instalar.bat (doble clic). Se puede repetir sin problema: solo completa lo que falte.
#  1. Busca Python 3.12 (si no esta, ofrece instalarlo con winget).
#  2. Crea el entorno .venv e instala los paquetes con las versiones fijadas.
#  3. Verifica la instalacion.
#  4. Revisa los datos (si faltan, explica como restaurarlos).
#  5. Ofrece: Git para actualizar, acceso directo en el escritorio y tareas automaticas.
# No pide ni guarda contrasenas ni claves.

# 'Continue': en PowerShell 5.1, 'Stop' corta el script cuando un programa escribe avisos en stderr (pip, py)
$ErrorActionPreference = 'Continue'
$proy = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $proy
$venvPy = Join-Path $proy '.venv\Scripts\python.exe'

function Paso($t) { Write-Host ''; Write-Host "== $t" -ForegroundColor Cyan }
function Preguntar($t) { $r = Read-Host "$t (S/N)"; return $r -match '^[sSyY]' }
function Tiene($cmd) { return [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }

Write-Host 'Instalador del modelo de futbol' -ForegroundColor Green
Write-Host "Carpeta: $proy"

# ---------------------------------------------------------------- 1. Python 3.12
Paso '1/5 Python 3.12'
$script:pyExe = $null; $script:pyArgs = @()
function BuscarPython {
    if (Tiene 'py') {
        & py -3.12 -c "import sys" 2>$null
        if ($LASTEXITCODE -eq 0) { $script:pyExe = 'py'; $script:pyArgs = @('-3.12'); return $true }
    }
    if (Tiene 'python') {
        $v = & python -c "import sys;print('%d.%d'%sys.version_info[:2])" 2>$null
        if ($v -eq '3.12') { $script:pyExe = 'python'; $script:pyArgs = @(); return $true }
    }
    return $false
}
$hayPython = BuscarPython
if (-not $hayPython -and -not (Test-Path $venvPy)) {
    Write-Host 'No encontre Python 3.12.'
    if ((Tiene 'winget') -and (Preguntar 'Instalarlo ahora con winget?')) {
        winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
        $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
        $hayPython = BuscarPython
    }
    if (-not $hayPython) { Write-Host 'Instala Python 3.12 desde https://www.python.org/downloads/ y vuelve a correr instalar.bat.' -ForegroundColor Yellow; exit 1 }
}
if ($hayPython) { & $script:pyExe @script:pyArgs --version }

# ---------------------------------------------------------------- 2. entorno y paquetes
Paso '2/5 Entorno .venv y paquetes'
if (-not (Test-Path $venvPy)) {
    Write-Host 'Creando el entorno .venv ...'
    & $script:pyExe @script:pyArgs -m venv .venv
}
& $venvPy -m pip install -q --upgrade pip
$reqs = @('-r', 'requirements.txt')
if (Test-Path 'requirements-dev.txt') { $reqs += @('-r', 'requirements-dev.txt') }
Write-Host 'Instalando paquetes (la primera vez tarda unos minutos) ...'
& $venvPy -m pip install -q @reqs
if ($LASTEXITCODE -ne 0) { Write-Host 'Fallo la instalacion de paquetes. Revisa la conexion a internet y vuelve a intentar.' -ForegroundColor Red; exit 1 }

# ---------------------------------------------------------------- 3. verificacion
Paso '3/5 Verificacion'
& $venvPy -m pip check
& $venvPy -c "import pandas, numpy, scipy, sklearn, xgboost, requests, streamlit, altair, openpyxl; print('Paquetes principales: OK')"
if ($LASTEXITCODE -ne 0) { Write-Host 'La verificacion fallo.' -ForegroundColor Red; exit 1 }
foreach ($c in 'datos', 'predicciones', 'modelos', 'logs', 'respaldos') { New-Item -ItemType Directory -Force -Path $c | Out-Null }
# Si la carpeta es una copia de git, se anota la version instalada para las actualizaciones
if ((Test-Path '.git') -and (Tiene 'git') -and -not (Test-Path 'version_instalada.json')) {
    $sha = git rev-parse HEAD 2>$null
    if ($sha) { "{`"commit`": `"$sha`", `"resumen`": `"instalado desde git`"}" | Set-Content -Encoding UTF8 'version_instalada.json' }
}

# ---------------------------------------------------------------- 4. datos
Paso '4/5 Datos'
if (Test-Path 'datos\partidos_cuotas.csv') {
    Write-Host 'Datos encontrados.'
} else {
    Write-Host 'No hay datos en esta carpeta. Opciones:' -ForegroundColor Yellow
    Write-Host '  a) Copia un respaldo (respaldo_AAAA-MM-DD_HHMM.zip) de otro computador y corre:'
    Write-Host '       modelo revertir datos RUTA\DEL\respaldo.zip'
    Write-Host '  b) Descarga todo desde cero con reconstruir_todo.bat (30 a 45 minutos, necesita internet).'
}

# ---------------------------------------------------------------- 5. extras
Paso '5/5 Opciones'
if (-not (Tiene 'git')) {
    Write-Host 'Git no esta instalado (hace falta para actualizar.bat).'
    if ((Tiene 'winget') -and (Preguntar 'Instalar Git ahora con winget?')) {
        winget install -e --id Git.Git --accept-package-agreements --accept-source-agreements
    }
} else { Write-Host 'Git: instalado.' }
if (Preguntar 'Crear un acceso directo "Modelo de futbol" en el escritorio?') {
    $ws = New-Object -ComObject WScript.Shell
    $lnk = $ws.CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'Modelo de futbol.lnk'))
    $lnk.TargetPath = Join-Path $proy 'iniciar.bat'
    $lnk.WorkingDirectory = $proy
    $lnk.Description = 'Abre el modelo de futbol'
    $lnk.Save()
    Write-Host 'Acceso directo creado.'
}
if (Preguntar 'Instalar las tareas automaticas (prediccion cada 3 h, cierre diario y reentrenamiento semanal)?') {
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $proy 'instalar_tareas.ps1')
}

Write-Host ''
Write-Host 'Instalacion terminada. Para abrir la aplicacion: iniciar.bat (o el acceso directo).' -ForegroundColor Green
Write-Host 'Para revisar que todo este bien: modelo diagnostico'
