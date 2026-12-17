#!/usr/bin/env bash
# Wandelt die Doku in Confluence-Wiki-Markup um (Einfügen → Markup → Confluence-Wiki).
# Bildverweise werden auf den reinen Dateinamen gekürzt: Lädt man die PNG-Dateien aus
# docs/diagramme/ vorher als Anhang auf die Confluence-Seite, erscheinen sie automatisch.
# Voraussetzung: Docker. Aufruf: docs/confluence.sh
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p confluence
docker run --rm -u "$(id -u):$(id -g)" -v "$PWD":/data pandoc/core \
  -f gfm -t jira --wrap=none /data/ablauf-verknuepfung.md -o /data/confluence/ablauf-verknuepfung.wiki.txt
# Bildpfade auf den Dateinamen kürzen (!diagramme/x.png|alt=…! -> !x.png!) und Sprungmarken entfernen
sed -E -i -e 's/!diagramme\/([^|!]+)(\|[^!]*)?!/!\1!/g' -e 's/\{anchor:[^}]*\}//g' confluence/ablauf-verknuepfung.wiki.txt
echo "erzeugt: docs/confluence/ablauf-verknuepfung.wiki.txt"
