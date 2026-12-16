@echo off
REM Auditoria de integridad y respaldo de datos, predicciones y modelos.
cd /d "%~dp0"
".venv\Scripts\python.exe" automatizacion.py cierre
pause
