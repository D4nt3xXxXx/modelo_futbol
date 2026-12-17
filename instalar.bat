@echo off
REM Instala (o completa) todo lo necesario: Python 3.12, entorno .venv, paquetes, acceso directo y tareas.
REM Se puede correr las veces que quieras. Detalle en instalar.ps1 y en docs/MANUAL.md.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalar.ps1"
pause
