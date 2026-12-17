@echo off
REM Trae el codigo nuevo de GitHub (rama main) sin tocar datos, predicciones ni modelos.
REM Antes guarda un respaldo; si algo falla al verificar, vuelve solo a la version anterior.
REM Para deshacer una actualizacion: modelo revertir codigo
cd /d "%~dp0"
".venv\Scripts\python.exe" modelo.py actualizar
pause
