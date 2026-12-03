#!/bin/bash
# Crea en el Escritorio los zips para compartir la app (sin tus datos, claves ni proyectos):
#   Canal-Central-Windows.zip  ->  instalador, LEEME, guía y la carpeta "archivos"
#   Canal-Central-Mac.zip      ->  la carpeta "Canal Central" para Mac
cd "$(dirname "$0")/.." || exit 1
PY=.venv/bin/python; [ -x "$PY" ] || PY=python3
VER="$(date '+%Y.%m.%d-%H%M')"   # número de versión: fecha y hora del paquete
TMP="$(mktemp -d)"
SKIP=(--exclude __pycache__ --exclude .DS_Store)

# Windows
WIN="$TMP/win"; mkdir -p "$WIN/archivos"
rsync -a "${SKIP[@]}" app lanzador.py crear_accesos.py requirements.txt "paquete/windows/Abrir Canal Central.bat" paquete/windows/destino.ps1 "$WIN/archivos/"
echo "$VER" > "$WIN/archivos/VERSION"
cp "paquete/windows/Instalar Canal Central.bat" paquete/windows/LEEME.txt "$WIN/"
"$PY" paquete/guia.py docs/GUIA.md "$WIN/Guia paso a paso" windows
# Windows exige finales de línea CRLF en .bat
for f in "$WIN"/*.bat "$WIN"/*.txt "$WIN"/archivos/*.bat; do perl -pi -e 's/\r?\n/\r\n/' "$f"; done

# Mac
MAC="$TMP/mac/Canal Central"; mkdir -p "$MAC"
rsync -a "${SKIP[@]}" app lanzador.py crear_accesos.py requirements.txt Instalar.command "$MAC/"
cp paquete/mac/LEEME.txt "$MAC/LEEME.txt"
mkdir -p "$MAC/mac" && cp mac/CanalCentral mac/ventana.swift mac/compilar.sh "$MAC/mac/"
echo "$VER" > "$MAC/VERSION"
"$PY" paquete/guia.py docs/GUIA.md "$MAC/Guia paso a paso" mac

rm -f "$HOME/Desktop/Canal-Central-Windows.zip" "$HOME/Desktop/Canal-Central-Mac.zip"
(cd "$WIN" && zip -qry "$HOME/Desktop/Canal-Central-Windows.zip" .)
(cd "$TMP/mac" && zip -qry "$HOME/Desktop/Canal-Central-Mac.zip" "Canal Central")
rm -rf "${TMP:?}"
echo "Listo, en el Escritorio (versión $VER):"
echo "  Canal-Central-Windows.zip"
echo "  Canal-Central-Mac.zip"
read -r -p "Pulsa Intro para cerrar"
