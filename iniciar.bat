@echo off
REM Comando unico de arranque: abre la aplicacion. La primera vez instala lo necesario.
REM Deja esta ventana abierta mientras usas la aplicacion; cerrarla apaga la aplicacion.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Primera vez: instalando lo necesario...
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalar.ps1"
  if errorlevel 1 ( pause & exit /b 1 )
)
".venv\Scripts\python.exe" modelo.py abrir
