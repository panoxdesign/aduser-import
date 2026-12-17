#!/usr/bin/env bash
# Erzeugt aus jeder .mmd-Datei in diesem Ordner ein PNG-Bild (zum Einfügen in Confluence).
# Voraussetzung: Docker. Aufruf: ./render.sh
set -euo pipefail
cd "$(dirname "$0")"
for f in *.mmd; do
  docker run --rm -u "$(id -u):$(id -g)" -v "$PWD":/data minlag/mermaid-cli \
    -i "/data/$f" -o "/data/${f%.mmd}.png" -b white -s 2 -q
  echo "erzeugt: ${f%.mmd}.png"
done
