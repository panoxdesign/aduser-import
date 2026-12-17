# Session-Handoff: Lab-Erprobung der Keycloak-AD-Verknüpfung

**Datum:** 2026-12-16 **Projekt:** /Users/patrick/projekte/claude-projects/keycloak-ad **Session-Dauer:** ~3–4 Stunden
**Vorgänger:** `.claude/handoffs/2026-12-16-keycloak-ad-verknuepfung-konzept.md`

## Aktueller Stand

**Aufgabe:** Den Ablauf aus `docs/ablauf-verknuepfung.md` im Lab für beide Anbindungsvarianten erproben und die Prüfpunkte beantworten.
**Phase:** Erprobung abgeschlossen. Als Nächstes folgen die Klärung mit dem AD-Team und die Vorbereitung für den Betrieb.
**Fortschritt:** Das Lab ist fertig. `lab/lab.sh test` besteht alle 84 Prüfungen (40 für Variante F, 44 für Variante B). Alle Prüfpunkte aus dem Konzept sind beantwortet und in die Doku eingearbeitet. Das Projekt ist weiterhin **kein Git-Repo**.

## Was wir gemacht haben

Das Lab läuft in Docker Compose mit Keycloak 26.8.3 (Docker Hub), Samba AD DC, einem zweiten Keycloak als simuliertem ADFS bzw. Entra ID und Mailpit. Wir haben das Verknüpfungs-Skript (`probelauf` / `stichtag` / `einzel`) und einen End-to-End-Test geschrieben. Dabei haben wir mehrere nicht offensichtliche Keycloak-Verhaltensweisen gefunden und das Konzept entsprechend angepasst: Partial Import für Variante F, Sicherheitsreihenfolge für Variante B, und Kennung sowie E-Mail kann nur noch der Support ändern.

## Getroffene Entscheidungen

- **Keycloak-Image von Docker Hub** (`keycloak/keycloak:26.8.3`) statt quay.io. Wunsch des Nutzers, außerdem ist das CDN von quay.io in der Sandbox gesperrt.
- **Variante F verknüpft per Partial Import (`OVERWRITE`) mit gleicher ID.** Dabei werden `federationLink`, `LDAP_ID` (objectGUID) und `LDAP_ENTRY_DN` gesetzt, Rollen und Gruppen übernommen. Der Grund: Über die Admin-API sind `LDAP_ID` und `LDAP_ENTRY_DN` schreibgeschützt, und ein Benutzer mit `federationLink` ohne `LDAP_ID` wird von Keycloak gelöscht und neu importiert. Siehe ADR 0002 (Status **proposed**, Bestätigung durch den Nutzer steht aus).
- **Kennungswechsel in Variante F nach dem Stichtag** läuft über die Ausweichlösung: E-Mail freigeben, Keycloak importiert das AD-Konto, Rollen und Gruppen werden übertragen, der alte Benutzer wird mit JSON-Sicherung gelöscht. Dabei entsteht eine neue ID. Anders geht es nicht, die Admin-API lehnt mit HTTP 409 ab. Vertretbar, weil die Anwendungen bei einem Kennungswechsel ohnehin informiert werden.
- **Reihenfolge am Stichtag** (für B sicherheitskritisch):
  1. Registrierung und „Passwort vergessen“ abschalten.
  2. Probelauf.
  3. Klärfälle und Unbestätigte deaktivieren.
  4. Verknüpfen.
  5. **Erst dann** die AD-Anbindung aktivieren.

  Der Grund: Der Auto-Link in B verknüpft schon, wenn Kennung **oder** E-Mail passt. Im Lab landete Bernd so in Annas Konto. Gegen deaktivierte Benutzer wird nicht verknüpft.
- **E7: Klärfälle behalten ihr Keycloak-Passwort bis zur Klärung**, am Stichtag werden sie nur deaktiviert (Entscheidung des Nutzers). So sieht die Person „Konto gesperrt, bitte Support“ statt „Passwort falsch“.
- **E5: Der Benutzer kann Kennung und Firmen-E-Mail nicht ändern, nur der Support** (Entscheidung des Nutzers). Umsetzung:
  - `editUsernameAllowed=true`, Schreibrecht auf `username` im User Profile nur für `admin`. Mit `false` wäre auch der Admin gesperrt.
  - Die Default-Rolle enthält kein `manage-account` mehr, und die Required Action `UPDATE_PROFILE` ist aus.
  - Ein reines Admin-Schreibrecht auf `email` ist **ungeeignet**: Dann legt die Registrierung Benutzer ohne E-Mail an. `UPDATE_EMAIL` zu aktivieren reicht nicht, weil man über `kc_action=UPDATE_EMAIL` weiter ändern kann.
  - Nebenwirkung: Benutzer ändern ihr Keycloak-Passwort in Phase 1 nur über „Passwort vergessen“.
- **Meldungen mit Support-Hinweis** laufen über Realm-Übersetzungen (Admin-API), ein eigenes Theme ist nicht nötig. `invalidUserMessage` setzt das Skript erst am Stichtag.
- **E-Mail-Vergleich ohne Groß-/Kleinschreibung.** Gehört eine `mail` im AD mehreren Konten, ist das ein Klärfall.

## Code-Änderungen

**Neue oder geänderte Dateien:**

- `lab/docker-compose.yml`: Container `samba`, `kc` (:8080), `idp` (:8081, `KC_HOSTNAME=http://localhost:8081`), `mailpit` (:8025/:1025). Samba bekommt das Lab-Zertifikat nach dem Provisioning.
- `lab/lab.sh`: `start` / `reset` / `test` / `stop`.
- `lab/certs/gen-certs.sh`: Lab-CA und LDAPS-Zertifikat für `dc1.lab.local`. Das selbst erzeugte Samba-Zertifikat lehnt Python 3.13+ ab, weil der Authority Key Identifier fehlt.
- `lab/samba/seed-ad.sh`: AD-Konten der Testpersonen und das Service-Konto `svc-keycloak`.
- `lab/scripts/setup_lab.py`: Phase 0 (Realms `app-f` und `app-b`, User Profile, Rollen, Gruppe, Client `lab-app`, Meldungen, E5-Sperren) und Vorbereitung von Phase 2 (LDAP-Provider bzw. IdP **deaktiviert**, First-Broker-Login-Flow `erstanmeldung-ad`). Realm `corp` im IdP.
- `lab/scripts/seed_lokale_benutzer.py`: registriert die Testpersonen über das echte Formular.
- `lab/scripts/verknuepfung.py`: **das Betriebswerkzeug** (PEP-723-Skript, `uv run`, nutzt `ldap3`). Kernfunktionen:
  - `pruefe()`: Besitznachweis
  - `ueberschreibe()`: Partial Import mit Nachkontrolle
  - `verknuepfe_f()`
  - `kennungswechsel_f()`
  - `aktiviere_idp()`: setzt den Redirector
  - `modus_stichtag()` und `modus_einzel()` mit `--neue-kennung` / `--neue-email` / `--identitaet-geprueft`
  - Konfiguration über Umgebungsvariablen (siehe Kopf der Datei).
- `lab/scripts/e2e.py`: End-to-End mit PASS/FAIL je Variante (`python3 scripts/e2e.py f|b`).
- `lab/scripts/kc.py`, `lab/scripts/browser.py`: Admin-Client und simulierter Browser, nur mit der Standardbibliothek. `browser.py` simuliert Login, Registrierung, Mailpit, Token und Account-API.
- `lab/README.md`, `lab/.gitignore`
- `docs/lab-ergebnisse.md`: **alle Befunde** (A1–A4, B1–B5, C1–C4, D1–D4) und die Antworten auf die Prüfpunkte.
- `docs/adr/0002-variante-f-partial-import.md`: neu, Status proposed.
- `docs/ablauf-verknuepfung.md`: Status, E4, E5, E7, Phase 0 und 3, Abschnitt 6 (Support nach dem Stichtag nur per Einzelmodus), Abschnitt 7 neu, Abschnitt 8 (offene Punkte), Abschnitt 9 (Lab).
- `GLOSSARY.md`: neue Begriffe Stichtag, Probelauf, Einzelmodus. Bei „Firmen-E-Mail“ ergänzt, dass nur der Support sie ändert.

**Wichtiger Code-Kontext:**

- PKCE ist am Client `lab-app` Pflicht. `browser.py` nutzt fest die Challenge und den Verifier aus dem RFC-7636-Beispiel.
- Python sendet `Secure`-Cookies nicht an `http://localhost`. `browser.py` hat dafür eine eigene Cookie-Policy.
- In Keycloak 26.8 fragt die Registrierung das Passwort erst nach der E-Mail-Bestätigung ab (`UPDATE_PASSWORD`). Das bildet `register_and_confirm()` nach.
- Der Flow aus „Create User If Unique“ und „Automatically set existing user“ (beide ALTERNATIVE) funktioniert. Kommt „Detect existing broker user“ hinzu, bricht der Flow ab.
- An Benutzern, die aus dem AD importiert wurden (READ_ONLY), lassen sich keine eigenen Attribute (`verknuepfungStatus`) setzen, außer per Partial Import.

## Offene Fragen

- [ ] Anbindung als LDAP (F) oder über ADFS/Entra ID (B)? Ist LDAPS erreichbar, gibt es ein Service-Konto? (Nutzer klärt das mit dem AD-Team.)
- [ ] Variante B: Liefert der IdP die ITBC-Kennung als Benutzernamen? Bei Entra ist `preferred_username` meist der UPN, dann wird z. B. `onPremisesSamAccountName` mit einem Username-Mapper gebraucht. Entspricht `email` der AD-`mail`?
- [ ] Variante B: Wie kommt das Skript an die AD-Daten, per LDAPS oder als Export? Für einen Export müsste das Skript eine CSV einlesen können (noch nicht gebaut).
- [ ] Ist `mail` im AD vollständig gepflegt? Das zeigt der Probelauf in Phase 2.
- [ ] Bestätigt der Nutzer ADR 0002 (Partial Import)? Status von proposed auf accepted setzen.
- [ ] Konkreter Stichtag und Text der Ankündigung.
- [ ] Betrieb des Skripts: Service-Account-Client (`KC_CLIENT_ID`/`KC_CLIENT_SECRET`) statt Admin-Passwort, SMTP, finaler Mailtext, Ablage und Ausführung. Vor dem Stichtag ein DB-Backup von Keycloak einplanen.

## Blocker / Probleme

- Keine. Bekannte Einschränkung: Ein erneuter Stichtag-Lauf schickt den Klärfällen erneut eine Mail (nicht idempotent bei Mails).

## Kontext zum Merken

- Kommunikation auf Deutsch. Der Nutzer will den einfachsten Weg ohne Eigenentwicklung (kein SPI). Erst dokumentieren, dann bauen. Begriffe aus `GLOSSARY.md` konsequent verwenden.
- Die Anwendungen referenzieren Benutzer **nur über die ITBC-Kennung**, `sub` ist egal.
- Sandbox-Name: `keycloak-ad`, Direct Mode. Der Projektordner ist vom Host gemountet, die Lab-Dateien liegen also auch auf dem Mac.
- Lab-Zugang: Keycloak `admin/admin`. AD-Passwort der Testpersonen `Ad-Passw0rd!`, lokales Passwort `Lokal-Passw0rd!`, Domain der Firmen-E-Mail `firma.example`.
- Testpersonen und Erwartungen: Tabelle in `lab/README.md`.
- Nach jedem Keycloak-Update `lab/lab.sh test` laufen lassen, denn Variante F hängt an Keycloak-Interna (Partial Import, LDAP-Attribute).
- Ein vollständiger Testlauf (`./lab.sh test`) dauert einige Minuten. Vor jedem Lauf werden Realms und Benutzer zurückgesetzt, das AD bleibt.

## Nächste Schritte

1. [ ] Mit dem Nutzer klären, welche Anbindungsvariante kommt (Ergebnis des Gesprächs mit dem AD-Team).
2. [ ] Bei Variante B: Claims klären und ggf. Username-Mapper im Lab nachbauen und testen. Falls kein LDAPS möglich ist, CSV-Export als AD-Quelle in `verknuepfung.py` ergänzen (Klasse `Ad` austauschbar machen).
3. [ ] ADR 0002 mit dem Nutzer besprechen und den Status setzen.
4. [ ] Skript betriebsfertig machen: Service-Account-Client in Keycloak, finaler Mailtext, Konfiguration für die Zielumgebung.
5. [ ] Realm-Konfiguration für die Produktion ableiten, z. B. aus `setup_lab.py` ein Konfigurations-Skript bzw. eine Checkliste für den Go-live (Phase 0).
6. [ ] Text der Ankündigung (Mail und Hinweis in der Anwendung) entwerfen.

## Beim Wiedereinstieg zu prüfende Dateien

- `docs/lab-ergebnisse.md`: alle Befunde, die Begründung für die technische Umsetzung.
- `docs/ablauf-verknuepfung.md`: maßgeblicher Ablauf, Abschnitt 7 (Technik) und Abschnitt 8 (offene Punkte).
- `docs/adr/0002-variante-f-partial-import.md`: offene Bestätigung.
- `lab/README.md`: Bedienung des Labs und die Testpersonen.
- `lab/scripts/verknuepfung.py`: das Betriebswerkzeug.
