#!/bin/bash
# Publica tus cambios: pone número de versión nuevo, guarda las novedades y lo sube todo a GitHub.
# Quien tenga la app instalada verá el aviso «Hay una versión nueva» al abrirla (o en media hora),
# o al pulsar «Buscar actualizaciones» en Ajustes › Versión.
cd "$(dirname "$0")/.." || exit 1
fin() { echo ""; read -r -p "Pulsa Intro para cerrar"; exit "$1"; }
echo ""
[ "$(git branch --show-current)" = "main" ] || { echo "No estás en la rama main."; fin 1; }
PY=.venv/bin/python
echo "Comprobando que la app arranca..."
CANAL_CENTRAL_DATOS="$(mktemp -d)" "$PY" -c "import app.server" || { echo "La app no arranca: no se publica nada."; fin 1; }
echo ""
echo "Cambios que se van a publicar:"
git status --short
echo ""
read -r -p "¿Qué hay de nuevo? (una frase que verá quien actualice): " NOTAS
[ -n "$NOTAS" ] || { echo "Sin texto no se publica."; fin 1; }
VER="$(date '+%Y.%m.%d-%H%M')"
echo "$VER" > VERSION
echo "$NOTAS" > NOVEDADES.txt
git add -A && git commit -q -m "Versión $VER: $NOTAS" && git push -q origin main || { echo "No se pudo subir a GitHub."; fin 1; }
echo ""
echo "Publicada la versión $VER."
fin 0
