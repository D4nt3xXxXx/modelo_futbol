# Crea las tareas programadas del modelo de futbol (documento maestro, seccion 14).
# Se ejecuta con instalar_tareas.bat. Reemplaza las tareas anteriores de la carpeta ModeloFutbol.
#
#   Prediccion          02:00 05:00 08:00 11:00 14:00 17:00 20:00  -> actualiza datos y predice
#   Seguimiento         23:00                                      -> predice y cruza con resultados
#   Cierre diario       23:40                                      -> auditoria de integridad y respaldo
#   Reentrenar semanal  lunes 03:30                                -> reentrena; aprueba o rechaza solo
#
# Si el computador estaba apagado o dormido a la hora indicada, la tarea corre apenas se encienda
# (StartWhenAvailable). Nunca corren dos a la vez: si una sigue trabajando, la otra se salta.
# Corren con tu sesion de Windows abierta (no piden contrasena).

$ErrorActionPreference = 'Stop'
$proy = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = Join-Path $proy '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { throw "No encuentro $python. Instala primero el entorno (.venv)." }
$carpeta = '\ModeloFutbol\'

# Quitar las tareas anteriores (las de la version previa y las de esta)
Get-ScheduledTask -TaskPath $carpeta -ErrorAction SilentlyContinue | ForEach-Object {
    Unregister-ScheduledTask -TaskName $_.TaskName -TaskPath $carpeta -Confirm:$false
}

$ajustes = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 2)
$usuario = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited

function Crear($nombre, $tarea, $disparadores, $descripcion) {
    $accion = New-ScheduledTaskAction -Execute $python -Argument "automatizacion.py $tarea" -WorkingDirectory $proy
    Register-ScheduledTask -TaskName $nombre -TaskPath $carpeta -Action $accion -Trigger $disparadores `
        -Settings $ajustes -Principal $usuario -Description $descripcion | Out-Null
    Write-Host "  creada: $nombre"
}

Write-Host 'Creando tareas programadas...'
$horas = '02:00', '05:00', '08:00', '11:00', '14:00', '17:00', '20:00'
Crear 'Prediccion' 'prediccion' ($horas | ForEach-Object { New-ScheduledTaskTrigger -Daily -At $_ }) `
    'Actualiza datos y predice los proximos partidos (cada 3 horas).'
Crear 'Seguimiento' 'seguimiento' (New-ScheduledTaskTrigger -Daily -At '23:00') `
    'Predice y cruza las predicciones con los resultados del dia.'
Crear 'Cierre diario' 'cierre' (New-ScheduledTaskTrigger -Daily -At '23:40') `
    'Auditoria de integridad y respaldo diario de datos, predicciones y modelos.'
Crear 'Reentrenar semanal' 'reentrenar' (New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday -At '03:30') `
    'Reentrena con los partidos nuevos; el modelo nuevo solo reemplaza al actual si mejora.'

Write-Host ''
Get-ScheduledTask -TaskPath $carpeta | ForEach-Object {
    $info = $_ | Get-ScheduledTaskInfo
    '{0,-20} proxima: {1}' -f $_.TaskName, $info.NextRunTime
}
