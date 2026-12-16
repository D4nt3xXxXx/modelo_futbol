@echo off
REM Reentrena los modelos con los partidos nuevos y actualiza el seguimiento (unos 8 minutos).
REM El modelo nuevo solo reemplaza al actual si mejora (ver versiones_modelo.py).
cd /d "%~dp0"
".venv\Scripts\python.exe" automatizacion.py reentrenar
