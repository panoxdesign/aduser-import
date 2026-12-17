#!/usr/bin/env bash
# Erzeugt eine Lab-CA und das LDAPS-Zertifikat für dc1.lab.local (idempotent).
set -euo pipefail
cd "$(dirname "$0")"
[ -f lab-ca.pem ] && [ -f dc1.pem ] && { echo "Zertifikate vorhanden"; exit 0; }
openssl req -x509 -newkey rsa:3072 -nodes -days 3650 -subj "/CN=Keycloak-AD Lab CA" \
  -keyout lab-ca.key -out lab-ca.pem \
  -addext "basicConstraints=critical,CA:TRUE" -addext "keyUsage=critical,keyCertSign,cRLSign" \
  -addext "subjectKeyIdentifier=hash" 2>/dev/null
openssl req -newkey rsa:3072 -nodes -subj "/CN=dc1.lab.local" -keyout dc1.key -out dc1.csr 2>/dev/null
openssl x509 -req -in dc1.csr -CA lab-ca.pem -CAkey lab-ca.key -CAcreateserial -days 825 -out dc1.pem \
  -extfile <(printf "subjectAltName=DNS:dc1.lab.local\nbasicConstraints=CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\nauthorityKeyIdentifier=keyid\nsubjectKeyIdentifier=hash") 2>/dev/null
rm -f dc1.csr lab-ca.srl
chmod 600 dc1.key lab-ca.key
echo "Zertifikate erzeugt"
