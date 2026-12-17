# Lab-Ergebnisse: Verknüpfung Lokaler Benutzer mit dem AD

Stand: 16.12.2026 · Keycloak 26.8.3 (`keycloak/keycloak:26.8.3` von Docker Hub), Samba AD DC 4.25 als AD-Ersatz
Lab und Bedienung: [lab/README.md](../lab/README.md) · Ablauf: [ablauf-verknuepfung.md](ablauf-verknuepfung.md)

In diesem Dokument und im Skript steht **Variante F** für User Federation (LDAP) und **Variante B** für Identity Brokering (ADFS oder Entra ID).

**Ergebnis:** Der Ablauf funktioniert in **beiden Varianten** ohne Keycloak-Eigenentwicklung. Der End-to-End-Test (`lab/lab.sh test`) spielt Phase 0 bis 4 und die Support-Fälle durch, mit 47 Prüfungen für Variante F und 51 für Variante B, alle bestanden. Es gab aber Befunde, die das Konzept präzisieren. Am wichtigsten sind **B2** (Verknüpfung in Variante F nur per Partial Import) und **C1** (Variante B ist nur durch die Reihenfolge am Stichtag sicher).

---

## Antworten auf die Prüfpunkte

| Prüfpunkt | Ergebnis |
|---|---|
| Variante F: Lässt sich ein bestehender Benutzer verknüpfen, ohne ihn neu zu importieren? Bleiben Rollen und Gruppen? | **Ja, aber nicht über die normale Admin-API.** Es geht per *Partial Import* (OVERWRITE) mit **gleicher ID**. Rollen, Gruppen, ID und `createdTimestamp` bleiben erhalten (B2, [ADR 0002](adr/0002-variante-f-partial-import.md)). |
| Variante B: Verhalten des First Broker Login, wenn Kennung bzw. E-Mail abweichen? | Der Auto-Link verknüpft schon, wenn **eines** von beiden passt (Kennung **oder** E-Mail). Gegen deaktivierte Benutzer wird nicht verknüpft. Sicher ist das nur, weil das Skript vorher alle Klärfälle deaktiviert (C1). |
| Variante B: Lässt sich eine verfrühte Verknüpfung vor dem Stichtag verhindern? | **Ja.** Solange der IdP deaktiviert ist, wird auch `kc_idp_hint` ignoriert (C2). |
| Bekommen neue AD- bzw. IdP-Benutzer die Default-Rolle? | **Ja**, in beiden Varianten (Hanna bekommt `mitarbeiter`). |
| Zeigen die Login-Meldungen den Kontakt-Hinweis? | **Ja**, über Realm-Übersetzungen (Admin-API), ganz ohne eigenes Theme (D1). |
| Gibt es Keycloak 26.8.3 als Image? | **Ja**, auf Docker Hub (`keycloak/keycloak:26.8.3`, auch arm64) und auf quay.io. |

---

## A. Registrierung und Selbstbedienung (Phase 0/1)

**A1. Ohne bestätigte E-Mail gibt es kein Passwort.** Ist Verify Email aktiv, zeigt das Registrierungsformular in 26.8.3 **kein Passwortfeld**. Das Passwort wird erst nach Klick auf den Bestätigungslink festgelegt (Required Action `UPDATE_PASSWORD`). Unbestätigte Benutzer haben also nie ein Passwort und konnten sich nie anmelden. Für den Besitznachweis ist das günstig.

**A2. Die Validatoren greifen** bei der Registrierung und in der Account-Konsole: Die Kennung muss `^itbc[0-9]{6}$` entsprechen, die E-Mail muss zur Firmendomain gehören. Großbuchstaben (`ITBC777777`) normalisiert Keycloak zu Kleinbuchstaben. Die Fehlertexte kommen aus eigenen Message-Keys.

**A3. `editUsernameAllowed=false` sperrt auch den Admin.** Damit kann der Support keine Kennung korrigieren (`error-user-attribute-read-only`). **Lösung:** `editUsernameAllowed=true` setzen und im User Profile beim Attribut `username` das Schreibrecht nur für `admin` vergeben. So kann der Benutzer die Kennung nicht ändern (HTTP 400), der Support schon. Beides ist getestet.

**A4. Die Firmen-E-Mail darf der Benutzer nicht ändern** (Entscheidung vom 16.12.2026, nur der Support ändert sie). Im Lab gezeigt:
- Standardmäßig greift eine E-Mail-Änderung in der Account-Konsole **sofort** (`emailVerified=false`, Bestätigung erst beim nächsten Login).
- Ein Schreibrecht nur für `admin` im User Profile ist **ungeeignet**: Dann legt die Registrierung den Benutzer **ohne E-Mail** an, und die E-Mail-Bestätigung entfällt. Das würde den Besitznachweis aushebeln.
- Die Required Action `UPDATE_EMAIL` zu aktivieren reicht nicht: Über `kc_action=UPDATE_EMAIL` kann der Benutzer die Adresse weiter ändern.
- **Lösung:** Die Default-Rolle enthält `manage-account` nicht mehr, und die Required Action `UPDATE_PROFILE` ist deaktiviert. Ergebnis: Die Account-API lehnt ab (HTTP 403), `kc_action=UPDATE_EMAIL` und `kc_action=UPDATE_PROFILE` zeigen kein Formular, Registrierung und Bestätigung funktionieren, der Support kann ändern. Nebenwirkung: Benutzer können in der Account-Konsole nichts mehr ändern, auch ihr Keycloak-Passwort nicht (in Phase 1 geht das über „Passwort vergessen“).

## B. Variante F (LDAP User Federation)

**B1. Bestätigt: Der lokale Benutzer gewinnt.** Bei aktivem Provider meldet sich ein unverknüpfter Lokaler Benutzer weiterhin nur mit dem Keycloak-Passwort an. Mit dem AD-Passwort klappt es nicht.

**B2. Über die normale Admin-API ist keine Verknüpfung möglich.**
- `LDAP_ID` und `LDAP_ENTRY_DN` sind in Keycloak fest als admin-read-only hinterlegt (`updateReadOnlyAttributesRejectedMessage`).
- `federationLink` lässt sich zwar per PUT setzen, das ist aber **gefährlich**. Ein Benutzer mit `federationLink`, aber ohne passende `LDAP_ID`, gilt bei aktivem Provider als ungültig. Keycloak **löscht ihn und importiert ihn neu**, mit neuer ID und ohne Rollen und Gruppen (im Lab an David beobachtet). Bei deaktiviertem Provider ist er schreibgeschützt.
- **Funktioniert:** `POST /admin/realms/{realm}/partialImport` mit `ifResourceExists=OVERWRITE` und der Benutzer-Repräsentation, die gleiche `id`, `federationLink`, `LDAP_ID` (objectGUID) und `LDAP_ENTRY_DN` sowie die Rollen und Gruppen enthält. Danach sind ID, `createdTimestamp`, Rollen und Gruppen gleich, das lokale Passwort ist weg und der Login mit dem AD-Passwort klappt. Das GUID-Format von ldap3 stimmt mit dem von Keycloak überein.
- Zu beachten: Technisch wird der Benutzer gelöscht und mit gleicher ID neu angelegt. Sitzungen, Consents und weitere Credentials (z. B. OTP) gehen dabei verloren. Das Skript bricht ab, wenn ein Benutzer weitere Credentials oder IdP-Links hat, und prüft hinterher ID, Rollen, Gruppen und Passwort. → [ADR 0002](adr/0002-variante-f-partial-import.md)

**B3. Klärfälle bleiben sicher gesperrt.**
- Anna mit ihrem alten Keycloak-Passwort sieht „Konto gesperrt“ mit Support-Hinweis.
- Bernd (dessen Kennung Anna belegt) bekommt mit dem AD-Passwort eine Fehlermeldung mit Support-Hinweis. Annas Daten bleiben unverändert.
- Anna und Jonas mit ihrer **echten** Kennung werden ebenfalls abgewiesen. Keycloak will das AD-Konto importieren, aber ihre E-Mail gehört schon zum gesperrten Lokalen Benutzer (`emailExistsMessage`). So entsteht **kein leeres Zweitkonto**.

**B4. Nach dem Stichtag kann der Support in der Admin-Konsole nicht mehr korrigieren.** Eine Kennung oder E-Mail, die es im AD gibt, lehnt Keycloak mit HTTP 409 ab, weil es bei der Prüfung das AD-Konto importieren will. Deshalb macht der **Einzelmodus des Skripts** die Korrektur gleich mit:
- *E-Mail-Korrektur* (`--neue-email`): Korrektur und Verknüpfung erfolgen in einem Partial Import, die **ID bleibt gleich**.
- *Kennungswechsel* (`--neue-kennung`): Das geht nur über die Ausweichlösung. Die E-Mail des alten Benutzers wird freigegeben, Keycloak importiert das AD-Konto, Rollen und Gruppen werden übertragen, und der alte Benutzer wird gelöscht. Vorher legt das Skript eine JSON-Sicherung an. **Die ID ändert sich.** Das ist vertretbar, weil bei einem Kennungswechsel die Anwendungen ohnehin informiert werden.

**B5. Eigene Attribute** (`verknuepfungStatus`) lassen sich an einem aus dem AD importierten Benutzer (READ_ONLY) nicht setzen, per Partial Import aber schon.

## C. Variante B (Identity Brokering, IdP simuliert mit zweitem Keycloak)

**C1. Der Auto-Link ist nur durch die Reihenfolge am Stichtag sicher.** Der Flow „Create User If Unique“ + „Automatically set existing user“ sucht einen bestehenden Benutzer über die Kennung **oder** über die E-Mail.
- Waren die Lokalen Benutzer aktiv, wurden **Bernd in Annas Konto** und Jonas in sein Zahlendreher-Konto verknüpft. Das wäre genau der Fehler, den der Besitznachweis verhindern soll.
- Bei **deaktivierten** Benutzern wird der Login abgelehnt, und es bleibt **kein** IdP-Link hängen.
- **Regel:** Der IdP wird erst aktiviert, nachdem das Skript alle Klärfälle und Unbestätigten deaktiviert hat. Das Stichtag-Skript hält diese Reihenfolge ein. Den IdP niemals vorher von Hand aktivieren.
- „Detect existing broker user“ ist als *Ersatz* für „Create User If Unique“ gedacht. Zusammen mit diesem bricht der Flow ab, deshalb wird er nicht verwendet.

**C2. Keine verfrühte Verknüpfung:** Solange der IdP deaktiviert ist, führt auch `kc_idp_hint=ad` nicht zum IdP.

**C3. Am Stichtag** setzt das Skript im Browser-Flow beim „Identity Provider Redirector“ den `defaultProvider`. Danach gibt es kein Passwortformular mehr, die Anmeldeseite leitet direkt zum IdP weiter.

**C4. Einzelmodus:** Korrekturen von Kennung oder E-Mail laufen per Partial Import mit **gleicher ID**. Dabei werden Required Actions entfernt. Das ist nötig für Unbestätigte Benutzer, die sonst nach dem IdP-Login noch an `VERIFY_EMAIL` hängen (im Lab an Gustav gesehen).

## D. Allgemein

**D1. Meldungen mit Support-Hinweis** werden über Realm-Übersetzungen gesetzt (`POST /admin/realms/{realm}/localization/{locale}`), ein eigenes Theme ist nicht nötig. Betroffen sind:
- `accountDisabledMessage`
- `emailExistsMessage`
- `federatedIdentityExistsMessage`
- `identityProviderUnexpectedErrorMessage`
- `invalidUserMessage`: Die setzt das Skript erst am Stichtag, weil ihr Text („AD-Passwort“) vorher nicht stimmt. Diese Meldung sehen auch gesperrte Benutzer beim IdP-Login.

**D2. Der E-Mail-Vergleich** ignoriert die Groß- und Kleinschreibung (Ida, `Ida.Berg@Firma.example`). Zusätzlich prüft das Skript, ob die Adresse im AD **nur einem** Konto gehört. Sonst würde in Variante B der Auto-Link über die E-Mail greifen.

**D3. Das LDAPS-Zertifikat muss sauber sein.** Python ab 3.13 lehnt das selbst erzeugte Samba-Zertifikat ab, weil ihm der Authority Key Identifier fehlt. Im Lab gibt es deshalb eine eigene CA (`lab/certs/gen-certs.sh`). Für den Betrieb heißt das: Das Skript braucht die CA des Firmen-AD (`LDAP_CA_FILE`).

**D4. Passwort der Klärfälle** (entschieden am 16.12.2026): Das Skript lässt es am Stichtag unberührt. Der Benutzer ist ja deaktiviert, und so sieht die Person mit ihrem alten Passwort „Konto gesperrt, bitte Support“ statt „Passwort falsch“. Entfernt wird es erst bei der Verknüpfung im Einzelmodus. Bei Unbestätigten wird es gelöscht, dort gibt es aber ohnehin keins (A1).

---

## Folgen für das Konzept

In [ablauf-verknuepfung.md](ablauf-verknuepfung.md) eingearbeitet:

1. Verknüpfung präzisiert: In Variante F heißt „verknüpfen“ technisch Partial Import mit gleicher ID ([ADR 0002](adr/0002-variante-f-partial-import.md)). Bei einem Kennungswechsel nach dem Stichtag bekommt der Benutzer eine neue ID.
2. Sperre der Kennung für Benutzer technisch präzisiert: `editUsernameAllowed=true`, Schreibrecht für `username` nur `admin`.
3. Stichtag-Reihenfolge festgelegt: erst deaktivieren, dann verknüpfen, zuletzt die AD-Anbindung aktivieren. Für Variante B ist das sicherheitskritisch.
4. Support nach dem Stichtag: Korrekturen nur über den Einzelmodus des Skripts.
5. Firmen-E-Mail für Benutzer gesperrt (A4), Passwort der Klärfälle bleibt unberührt (D4).
6. Neue offene Punkte: Claims in Variante B, AD-Lesezugriff für das Skript in Variante B.
