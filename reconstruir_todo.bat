@echo off
REM Reconstruye todo desde cero: datos, ESPN, variables, modelos, prediccion y seguimiento.
REM Usalo cuando agregues una liga nueva. Tarda entre 30 y 45 minutos.
cd /d "%~dp0"
".venv\Scripts\python.exe" correr.py 01_base_de_datos.ipynb 04_descarga_espn.ipynb 05_variables.ipynb 06_modelos_eventos.ipynb 07_prediccion_jornada.ipynb 08_seguimiento.ipynb
echo.
echo Terminado. Revisa el archivo mas reciente de la carpeta logs.
pause
