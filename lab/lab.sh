#!/usr/bin/env bash
# Steuerung des Labs. Siehe README.md.
#   ./lab.sh start   Zertifikate erzeugen, Container starten, AD-Konten anlegen
#   ./lab.sh reset   Realms neu einrichten und Lokale Benutzer neu registrieren (Stand: vor Phase 2)
#   ./lab.sh test    reset + End-to-End-Durchlauf für Variante F und B
#   ./lab.sh stop    Container und Daten entfernen
set -euo pipefail
cd "$(dirname "$0")"

warte_auf_keycloak() {
  for _ in $(seq 1 60); do
    if curl -sf -o /dev/null http://localhost:8080/realms/master && curl -sf -o /dev/null http://localhost:8081/realms/master; then
      return 0
    fi
    sleep 5
  done
  echo "Keycloak antwortet nicht" >&2
  return 1
}

reset() {
  python3 scripts/setup_lab.py
  python3 scripts/seed_lokale_benutzer.py
}

case "${1:-}" in
  start)
    certs/gen-certs.sh
    docker compose up -d
    warte_auf_keycloak
    docker compose exec -T samba bash < samba/seed-ad.sh
    echo "Lab läuft: Keycloak http://localhost:8080 (admin/admin), IdP http://localhost:8081, Mailpit http://localhost:8025"
    ;;
  reset) reset ;;
  test)
    reset
    rc=0
    python3 scripts/e2e.py f || rc=1
    python3 scripts/e2e.py b || rc=1
    exit $rc
    ;;
  stop) docker compose down -v ;;
  *) sed -n '2,6p' "$0"; exit 2 ;;
esac
