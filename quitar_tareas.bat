@echo off
REM Borra las tareas programadas del modelo de futbol.
schtasks /Delete /TN "ModeloFutbol\Prediccion diaria" /F
schtasks /Delete /TN "ModeloFutbol\Reentrenar semanal" /F
pause
