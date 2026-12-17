#!/usr/bin/env bash
# Legt die AD-Konten der Testpersonen an (idempotent). Läuft im Samba-Container:
#   docker compose exec -T samba bash < samba/seed-ad.sh
set -euo pipefail

PW='Ad-Passw0rd!'   # AD-Passwort aller Testpersonen

create() { # kennung vorname nachname mail
  local k=$1 gn=$2 sn=$3 mail=$4
  if samba-tool user show "$k" >/dev/null 2>&1; then echo "vorhanden: $k"; return; fi
  local args=(user create "$k" "$PW" --given-name="$gn" --surname="$sn")
  [ -n "$mail" ] && args+=(--mail-address="$mail")
  samba-tool "${args[@]}" >/dev/null
  samba-tool user setexpiry "$k" --noexpiry >/dev/null
  echo "angelegt:  $k ($gn $sn, mail=${mail:-<leer>})"
}

# Service-Konto für Keycloak (nur Leserechte; Standard für authentifizierte Konten im AD)
if ! samba-tool user show svc-keycloak >/dev/null 2>&1; then
  samba-tool user create svc-keycloak 'Svc-Passw0rd!' --given-name=Service --surname=Keycloak >/dev/null
  samba-tool user setexpiry svc-keycloak --noexpiry >/dev/null
  echo "angelegt:  svc-keycloak"
fi

create itbc123456 Anna   Schmidt anna.schmidt@firma.example
create itbc123465 Bernd  Meier   bernd.meier@firma.example
create itbc200001 Clara  Wolf    clara.wolf@firma.example
create itbc200002 David  Klein   david.klein@firma.example
create itbc200003 Emil   Braun   ""
create itbc200004 Frieda Fischer frieda.f@firma.example
create itbc200005 Gustav Lang    gustav.lang@firma.example
create itbc200006 Hanna  Roth    hanna.roth@firma.example
create itbc200007 Ida    Berg    Ida.Berg@Firma.example
create itbc300001 Jonas  Vogel   jonas.vogel@firma.example
