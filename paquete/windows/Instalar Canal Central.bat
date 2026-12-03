@echo off
rem Instala o actualiza Canal Central. No pide permisos de administrador y nunca toca la carpeta "datos".
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title Instalar Canal Central
set "SRC=%~dp0archivos"
echo.
echo   ---- Instalar Canal Central ----
echo.
if not exist "%SRC%\app\server.py" goto sinextraer

rem La app tiene que estar cerrada (solo pasa al actualizar)
powershell -NoProfile -Command "try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 http://127.0.0.1:8770/api/settings | Out-Null; exit 0 } catch { exit 1 }" >nul 2>nul
if not errorlevel 1 goto abierta

set "DEST="
for /f "usebackq delims=" %%D in (`powershell -NoProfile -ExecutionPolicy Bypass -File "%SRC%\destino.ps1"`) do set "DEST=%%D"
if not defined DEST set "DEST=%USERPROFILE%\Canal Central"
echo   Se instala en: "%DEST%"
echo.

echo   1/4  Copiando la app...
robocopy "%SRC%" "%DEST%" /E /XD datos .venv __pycache__ /XF destino.ps1 /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 goto fallo
cd /d "%DEST%"
if errorlevel 1 goto fallo

rem uv instala Python sin tocar el sistema (https://docs.astral.sh/uv/)
set "PATH=%USERPROFILE%\.local\bin;%USERPROFILE%\.cargo\bin;%PATH%"
where uv >nul 2>nul
if not errorlevel 1 goto hayuv
echo   2/4  Descargando el gestor de Python...
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
where uv >nul 2>nul
if errorlevel 1 goto sinuv
goto python
:hayuv
echo   2/4  Gestor de Python ya instalado
:python
echo   3/4  Preparando Python 3.12 ^(puede tardar un minuto^)...
uv venv --seed --python 3.12 --allow-existing .venv >nul
if errorlevel 1 goto fallo
echo   4/4  Instalando librerias ^(puede tardar un par de minutos^)...
uv pip install --python ".venv\Scripts\python.exe" -q -r requirements.txt
if errorlevel 1 goto fallo

echo.
".venv\Scripts\python.exe" crear_accesos.py
if errorlevel 1 goto sinicono
echo.
echo   Listo. Tienes el icono "Canal Central" en el Escritorio y en el menu Inicio.
echo   La app se abre ahora. Ya puedes borrar el zip y la carpeta que has extraido.
start "" ".venv\Scripts\pythonw.exe" lanzador.py
echo.
pause
exit /b 0

:sinicono
echo.
echo   La app esta instalada pero no se pudo crear el icono.
echo   Abrela con "Abrir Canal Central" en la carpeta que se va a abrir.
start "" explorer "%DEST%"
echo.
pause
exit /b 1

:sinextraer
echo   Primero hay que extraer el zip: clic derecho sobre el zip, "Extraer todo",
echo   y haz doble clic en este archivo desde la carpeta extraida.
echo.
pause
exit /b 1

:abierta
echo   Canal Central esta abierto. Apagalo ^(boton "Apagar" dentro de la app^)
echo   y vuelve a hacer doble clic en este archivo.
echo.
pause
exit /b 1

:sinuv
echo.
echo   No se pudo descargar el gestor de Python. Comprueba que hay conexion a internet
echo   y que el antivirus no lo bloquea, y vuelve a hacer doble clic en este archivo.
echo.
pause
exit /b 1

:fallo
echo.
echo   Algo ha fallado. Vuelve a hacer doble clic en este archivo: repetirlo no rompe nada.
echo   Si sigue fallando, haz una foto de esta ventana y mandala.
echo.
pause
exit /b 1
