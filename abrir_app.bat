@echo off
REM Abre la aplicacion del modelo de futbol en tu navegador.
REM Deja esta ventana abierta mientras usas la aplicacion; cerrarla apaga la aplicacion.
cd /d "%~dp0"
".venv\Scripts\python.exe" -c "import streamlit, openpyxl" 2>nul
if errorlevel 1 (
  echo Instalando lo necesario para la aplicacion ^(solo la primera vez^)...
  ".venv\Scripts\python.exe" -m pip install -q streamlit openpyxl
)
start "" cmd /c "timeout /t 6 /nobreak >nul & start http://localhost:8501"
echo Abriendo la aplicacion en http://localhost:8501 ...
".venv\Scripts\python.exe" -m streamlit run app.py
