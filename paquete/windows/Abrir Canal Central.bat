@echo off
rem Abre Canal Central sin ventana negra (tambien puedes usar el icono "Canal Central" del Escritorio).
rem Para apagarla, usa el boton "Apagar" dentro de la app.
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo.
  echo   Primero haz doble clic en "Instalar".
  echo.
  pause
  exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" lanzador.py
