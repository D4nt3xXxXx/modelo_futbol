@echo off
REM Crea las tareas programadas del modelo de futbol (detalle y horarios en instalar_tareas.ps1):
REM  - Prediccion cada 3 horas desde las 2:00 am
REM  - Seguimiento a las 11:00 pm y cierre diario (auditoria + respaldo) a las 11:40 pm
REM  - Reentrenamiento cada lunes a las 3:30 am
REM Si el computador estaba apagado a la hora, la tarea corre apenas se encienda.
REM Para borrarlas: corre quitar_tareas.bat
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalar_tareas.ps1"
echo.
echo Listo. Puedes cerrar esta ventana.
pause
