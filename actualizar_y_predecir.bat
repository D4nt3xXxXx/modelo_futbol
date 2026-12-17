@echo off
REM Actualiza datos, predice la proxima jornada y actualiza el seguimiento.
cd /d "%~dp0"
".venv\Scripts\python.exe" automatizacion.py seguimiento
