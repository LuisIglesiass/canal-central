#!/bin/bash
# Compila la ventana de Mac (Apple Silicon e Intel). Solo hace falta si cambias ventana.swift; el resultado va incluido.
set -e
cd "$(dirname "$0")"
TMP="$(mktemp -d)"
for ARCH in arm64 x86_64; do
  swiftc -O -target "$ARCH-apple-macos11.0" ventana.swift -o "$TMP/$ARCH"
done
lipo -create "$TMP/arm64" "$TMP/x86_64" -output CanalCentral
rm -rf "${TMP:?}"
echo "Listo: mac/CanalCentral"
