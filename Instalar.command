#!/bin/bash
# Instala Canal Central (solo la primera vez, o para actualizar). No pide contraseña de administrador.
cd "$(dirname "$0")" || exit 1
echo ""
echo "  ── Instalando Canal Central ──"
echo ""
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"

# 1. uv: instala Python sin tocar el sistema (https://docs.astral.sh/uv/)
if ! command -v uv >/dev/null 2>&1; then
  echo "  1/3  Descargando el gestor de Python (uv)…"
  curl -LsSf https://astral.sh/uv/install.sh | sh || { echo "  ✗ No se pudo descargar uv. ¿Hay conexión a internet?"; read -r -p "  Pulsa Intro para cerrar"; exit 1; }
  export PATH="$HOME/.local/bin:$PATH"
else
  echo "  1/3  Gestor de Python ya instalado"
fi

# 2. Python 3.12 en una carpeta propia (.venv)
echo "  2/3  Preparando Python 3.12…"
uv venv --seed --python 3.12 --allow-existing .venv >/dev/null || { echo "  ✗ No se pudo preparar Python"; read -r -p "  Pulsa Intro para cerrar"; exit 1; }

# 3. Librerías (incluye ffmpeg, que monta los vídeos)
echo "  3/3  Instalando librerías (puede tardar un par de minutos)…"
uv pip install --python .venv/bin/python -q -r requirements.txt || { echo "  ✗ Falló la instalación de librerías"; read -r -p "  Pulsa Intro para cerrar"; exit 1; }

.venv/bin/python crear_accesos.py
echo ""
echo "  ✓ Listo. Abre la app con el icono «Canal Central» (Escritorio o carpeta Aplicaciones)."
echo ""
read -r -p "  Pulsa Intro para cerrar esta ventana"
