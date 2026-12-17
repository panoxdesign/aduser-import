# Lab: Verknüpfung Lokaler Benutzer mit dem AD

Spielt den Ablauf aus [docs/ablauf-verknuepfung.md](../docs/ablauf-verknuepfung.md) (Phase 0 bis 4) für beide Anbindungsvarianten wiederholbar durch. Die Ergebnisse stehen in [docs/lab-ergebnisse.md](../docs/lab-ergebnisse.md).

## Bestandteile

| Container | Rolle | Erreichbar |
|---|---|---|
| `samba` | Samba AD DC als Ersatz für das Firmen-AD (Domain `LAB.LOCAL`, LDAPS mit eigener Lab-CA) | `ldaps://localhost:636` |
| `kc` | Keycloak 26.8.3 der Anwendung: Realm `app-f` (Variante F, LDAP) und `app-b` (Variante B, Brokering) | http://localhost:8080 (admin/admin) |
| `idp` | zweiter Keycloak 26.8.3, simuliert ADFS/Entra ID (Realm `corp`, liest das Samba-AD) | http://localhost:8081 (admin/admin) |
| `mailpit` | fängt alle Mails ab (Verify Email, Klärfall-Mails) | http://localhost:8025 |

Images: `keycloak/keycloak:26.8.3` (Docker Hub), `diegogslomp/samba-ad-dc`, `axllent/mailpit`.

## Start auf dem Host (macOS)

Das Lab läuft auch ohne Sandbox direkt auf dem Mac. Die Ports liegen dann sofort auf `localhost`, `sbx port publish` ist nicht nötig.

### Einmalig einrichten

1. **Docker Desktop** installieren und starten. Unter *Settings → Resources* mindestens 4 GB Arbeitsspeicher geben (zwei Keycloaks und Samba).
2. **Python und uv** über Homebrew installieren:
   ```bash
   brew install python uv
   ```
   Das `python3` von macOS (3.9) ist zu alt. `python3 --version` muss mindestens 3.11 zeigen. Zeigt es eine ältere Version, steht `/usr/bin` im `PATH` vor Homebrew (`/opt/homebrew/bin`).
3. **Ports prüfen:** 636, 1025, 8025, 8080 und 8081 müssen frei sein.
   ```bash
   lsof -nP -iTCP -sTCP:LISTEN | grep -E ':(636|1025|8025|8080|8081) '   # keine Ausgabe = frei
   ```
   Läuft das Lab gleichzeitig in der Sandbox und sind die Ports dorthin freigegeben, vorher die Freigaben entfernen (`sbx port unpublish keycloak-ad 8080:8080` usw.) oder das Sandbox-Lab mit `./lab.sh stop` beenden.

### Starten

```bash
cd ~/projekte/claude-projects/keycloak-ad/lab
./lab.sh start   # Container hochfahren, AD-Konten anlegen
```

Der erste Start dauert einige Minuten: Images laden, Samba-Domäne einrichten, danach starten die beiden Keycloaks. Fertig ist er, wenn `Lab läuft: …` erscheint.

`start` legt noch keine Realms an. Danach eins von beiden ausführen:

```bash
./lab.sh reset   # Realms + Lokale Benutzer, Stand vor Phase 2: zum Ausprobieren von Hand
./lab.sh test    # wie reset, danach automatischer Durchlauf für Variante F und B (PASS/FAIL)
```

### Im Browser

| Was | URL | Zugang |
|---|---|---|
| Keycloak der Anwendung (Admin) | http://localhost:8080 | admin / admin |
| Login als Benutzer, Variante F | http://localhost:8080/realms/app-f/account | siehe Testpersonen |
| Login als Benutzer, Variante B | http://localhost:8080/realms/app-b/account | siehe Testpersonen |
| IdP (simuliertes ADFS/Entra ID) | http://localhost:8081 | admin / admin |
| Mailpit (abgefangene Mails) | http://localhost:8025 | – |

### Beenden

```bash
./lab.sh stop    # Container und AD-Daten entfernen; die Images bleiben im Cache
```

### Wenn es hakt

- **Status und Logs:** `docker compose ps` und `docker compose logs -f samba` (bzw. `kc`, `idp`). `kc` und `idp` starten erst, wenn `samba` als *healthy* gilt.
- **„Keycloak antwortet nicht“:** `lab.sh` wartet höchstens 5 Minuten. Bei langsamem erstem Image-Download einfach `./lab.sh start` noch einmal aufrufen; die Schritte sind wiederholbar.
- **Zertifikate neu erzeugen** (z. B. nach Ablauf): `./lab.sh stop && rm certs/*.pem certs/*.key && ./lab.sh start`.
- **`permission denied` bei `./lab.sh`:** `chmod +x lab.sh certs/gen-certs.sh`.

## Bedienung

```bash
cd lab
./lab.sh start   # Zertifikate, Container, AD-Konten
./lab.sh test    # Realms neu einrichten, Lokale Benutzer registrieren, E2E für F und B
./lab.sh reset   # nur Realms + Lokale Benutzer neu (Stand: vor Phase 2), z. B. zum Ausprobieren von Hand
./lab.sh stop    # alles entfernen
```

Voraussetzungen: Docker mit Compose, Python ≥ 3.11, [uv](https://docs.astral.sh/uv/) (für `ldap3` im Verknüpfungs-Skript), `openssl`.

## Verknüpfungs-Skript

`scripts/verknuepfung.py` ist das Werkzeug für den echten Betrieb. Im Lab laufen die Standardwerte, sonst kommt die Konfiguration aus Umgebungsvariablen (siehe Kopf des Skripts).

Zwei Sicherungen gegen fehlende AD-Rechte, die sonst wie lauter Klärfälle aussähen:

- **Vorabprüfung:** Vor jedem Lauf liest das Skript das Referenzkonto `LDAP_TESTKENNUNG` (Lab: `itbc200002`). Fehlt es oder ist eines der Attribute `sAMAccountName`, `mail`, `objectGUID`, `userAccountControl` leer, bricht es ab (Exit-Code 1).
- **Plausibilitätswarnung:** Sind mehr als `PLAUSI_SCHWELLE` (Standard `0.3`) der geprüften Benutzer Klärfälle, weil das AD-Konto fehlt oder keine `mail` hat, gibt das Skript eine Warnung aus (Exit-Code 3). `probelauf --mails` versendet dann keine Mails, `stichtag` bricht vor dem ersten Eingriff an Benutzern ab. Übergehen mit `--trotz-warnung`.

```bash
uv run scripts/verknuepfung.py probelauf --realm app-f [--mails] [--csv bericht.csv]
uv run scripts/verknuepfung.py stichtag  --realm app-f --variante f --ja
uv run scripts/verknuepfung.py einzel    --realm app-f --variante f itbc123465 --neue-kennung itbc123456 --identitaet-geprueft
```

## Testpersonen

AD-Passwort aller Personen `Ad-Passw0rd!`, Keycloak-Passwort der Lokalen Benutzer `Lokal-Passw0rd!`.

| Person | AD-Konto (`mail` im AD) | Lokaler Benutzer | Erwartung |
|---|---|---|---|
| Anna | itbc123456 (anna.schmidt@) | **itbc123465**, anna.schmidt@ | Klärfall: Kennung gehört Bernd |
| Bernd | itbc123465 (bernd.meier@) | – | Kennung durch Anna blockiert, bis der Support Anna korrigiert |
| Clara | itbc200001 (clara.wolf@) | itbc200001 + Rolle `bearbeiter` + Gruppe `team-nord` | verknüpfbar, Rollen und Gruppen bleiben |
| David | itbc200002 (david.klein@) | itbc200002 | verknüpfbar |
| Emil | itbc200003 (**leer**) | itbc200003, emil.braun@ | Klärfall: `mail` im AD fehlt |
| Frieda | itbc200004 (**frieda.f@**) | itbc200004, frieda.fischer@ | Klärfall: E-Mail weicht ab |
| Gustav | itbc200005 (gustav.lang@) | itbc200005, E-Mail **nie bestätigt** | Unbestätigter Benutzer |
| Hanna | itbc200006 (hanna.roth@) | – | nur AD; meldet sich nach dem Stichtag direkt an |
| Ida | itbc200007 (**Ida.Berg@Firma.example**) | itbc200007, ida.berg@ | verknüpfbar (Groß-/Kleinschreibung egal) |
| Jonas | itbc300001 (jonas.vogel@) | **itbc300010** | Klärfall: Zahlendreher, Kennung gibt es im AD nicht |

Domain der Firmen-E-Mail im Lab: `firma.example`.

## Aus dem Browser ansehen (nur wenn das Lab in der Sandbox läuft)

Läuft das Lab auf dem Host, entfällt dieser Abschnitt. Läuft es in der Sandbox `keycloak-ad`, auf dem Host die Ports freigeben, um es dort im Browser zu öffnen:

```bash
sbx port publish keycloak-ad 8080:8080
sbx port publish keycloak-ad 8081:8081
sbx port publish keycloak-ad 8025:8025
```

Login-Seite der Anwendung: http://localhost:8080/realms/app-f/account (bzw. `app-b`).

## Dateien

- `docker-compose.yml`: Container
- `certs/gen-certs.sh`: Lab-CA und LDAPS-Zertifikat für `dc1.lab.local`
- `samba/seed-ad.sh`: AD-Konten und Service-Konto `svc-keycloak`
- `scripts/setup_lab.py`: Phase 0 (Realm, User Profile, Rollen, Meldungen) und Vorbereitung von Phase 2 (LDAP-Provider bzw. IdP, jeweils **deaktiviert**)
- `scripts/seed_lokale_benutzer.py`: registriert die Testpersonen über das echte Registrierungsformular
- `scripts/verknuepfung.py`: Probelauf, Stichtag, Einzelmodus
- `scripts/e2e.py`: End-to-End-Prüfung mit PASS/FAIL
- `scripts/kc.py`, `scripts/browser.py`: Admin-REST-Client und simulierter Browser (nur Standardbibliothek)
- `sicherungen/`: JSON-Sicherungen alter Benutzer bei Kennungswechsel (Variante F)
