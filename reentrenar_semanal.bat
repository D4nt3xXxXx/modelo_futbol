@echo off
REM Reentrena los modelos con los partidos nuevos y actualiza el seguimiento (unos 8 minutos).
cd /d "%~dp0"
set MODELO_REENTRENAR=1
".venv\Scripts\python.exe" correr.py 08_seguimiento.ipynb 07_prediccion_jornada.ipynb
