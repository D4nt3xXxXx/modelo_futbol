@echo off
REM Comando unico: modelo ayuda | abrir | estado | diagnostico | actualizar | revertir | respaldos | tareas | pruebas
cd /d "%~dp0"
".venv\Scripts\python.exe" modelo.py %*
