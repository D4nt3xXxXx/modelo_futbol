@echo off
REM Borra todas las tareas programadas del modelo de futbol (carpeta ModeloFutbol del Programador de tareas).
powershell -NoProfile -Command "Get-ScheduledTask -TaskPath '\ModeloFutbol\' -ErrorAction SilentlyContinue | Unregister-ScheduledTask -Confirm:$false; Write-Host 'Tareas borradas.'"
pause
