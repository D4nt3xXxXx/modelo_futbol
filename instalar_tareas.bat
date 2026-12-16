@echo off
REM Crea dos tareas programadas en Windows para el modelo de futbol:
REM  - Prediccion diaria a las 6:45 am (actualiza datos, predice y hace seguimiento)
REM  - Reentrenamiento cada lunes a las 5:30 am
REM Corren solo si el computador esta encendido y con tu sesion abierta.
REM Para borrarlas: Programador de tareas ^> carpeta ModeloFutbol, o corre quitar_tareas.bat
cd /d "%~dp0"
schtasks /Create /TN "ModeloFutbol\Prediccion diaria" /TR "%~dp0actualizar_y_predecir.bat" /SC DAILY /ST 06:45 /F
schtasks /Create /TN "ModeloFutbol\Reentrenar semanal" /TR "%~dp0reentrenar_semanal.bat" /SC WEEKLY /D MON /ST 05:30 /F
echo.
schtasks /Query /TN "ModeloFutbol\Prediccion diaria"
schtasks /Query /TN "ModeloFutbol\Reentrenar semanal"
echo.
echo Listo. Puedes cerrar esta ventana.
pause
