# Verknüpfung selbstregistrierter Keycloak-Benutzer mit dem AD

Stand: 16.12.2026 · Status: fachlich abgestimmt, beide Varianten im Lab erprobt ([Lab-Ergebnisse](lab-ergebnisse.md))

Begriffe wie **ITBC-Kennung**, **Lokaler Benutzer**, **Verknüpfter Benutzer**, **Verknüpfung**, **Besitznachweis** und **Klärfall** sind in [GLOSSARY.md](../GLOSSARY.md) definiert. Die Kernentscheidung ist in [ADR 0001](adr/0001-stichtag-verknuepfung.md) festgehalten, die technische Umsetzung für Variante F in [ADR 0002](adr/0002-variante-f-partial-import.md).

---

## 1. Ausgangslage und Problem

- Die Anwendung soll live gehen, **bevor** das Firmen-AD an Keycloak angebunden werden kann. Die Anbindung braucht noch Zeit.
- Bis dahin registrieren sich die Benutzer selbst in einem **eigenen Keycloak-Realm** (Keycloak 26.8.3). Sie melden sich mit einem eigenen Keycloak-Passwort an.
- Jede Person hat bereits ein **AD-Konto**, das über ihre **ITBC-Kennung** (`^itbc[0-9]{6}$`) eindeutig ist. Die Anwendungen referenzieren Benutzer über diese Kennung, nicht über die Keycloak-ID (`sub`).
- Später soll sich jede Person weiterhin über Keycloak anmelden, aber **nur noch mit ihrem AD-Konto**. Das Keycloak-Passwort gilt dann nicht mehr.

**Das eigentliche Problem:** Die ITBC-Kennung tippt die Person bei der Registrierung selbst ein. Ein Zahlendreher (z. B. `itbc123465` statt `itbc123456`) ist nicht auszuschließen. Würde man allein über den Benutzernamen verknüpfen, bekäme eine fremde Person das Konto mitsamt allen Daten in den Anwendungen. Die zu klärende Frage ist also: **Wie weisen wir nach, dass ein AD-Konto wirklich der Person hinter einem Lokalen Benutzer gehört?**

**Noch offen:** Ob das AD als **LDAP (User Federation)** oder über einen Identity Provider wie **ADFS/Entra ID (Identity Brokering)** angebunden wird. Deshalb ist der Ablauf für beide Varianten beschrieben. Fachlich ist er in beiden Fällen gleich.

---

## 2. Ergebnis (Zielzustand)

Nach dem Stichtag gilt:

- Jeder Lokale Benutzer, dessen ITBC-Kennung **und** Firmen-E-Mail zu einem AD-Konto passen, ist ein **Verknüpfter Benutzer**. Er meldet sich **ausschließlich** mit ITBC-Kennung und AD-Passwort an.
- **Rollen und Gruppen** in Keycloak bleiben erhalten. Die ITBC-Kennung (der Benutzername) bleibt unverändert, sodass die Anwendungen nichts anpassen müssen.
- Es gibt keine gültigen Keycloak-Passwörter mehr (nur deaktivierte Klärfälle behalten ihres bis zur Klärung, siehe E7). Selbstregistrierung und „Passwort vergessen“ sind abgeschaltet. Passwörter verwaltet die Firma über ihren AD-Prozess.
- Wer nicht automatisch verknüpft werden konnte, ist ein **Klärfall**. Sein Konto ist deaktiviert (nicht gelöscht), und er wird manuell durch den Support geklärt.
- **Unbestätigte Benutzer** (E-Mail nie bestätigt) werden ohne Benachrichtigung deaktiviert und behalten zur Übersicht ihre Daten. Ihr Passwort wird gelöscht. Sie sind kein Klärfall.

---

## 3. Entscheidungen und Begründung

| # | Entscheidung | Begründung |
|---|---|---|
| E1 | **Besitznachweis = ITBC-Kennung + bestätigte Firmen-E-Mail + erster AD-Login.** Der Benutzername allein reicht nie. | Eine fremde Kennung zu treffen und **gleichzeitig** deren Firmenpostfach zu kontrollieren ist praktisch ausgeschlossen. Der erste Login nach dem Stichtag ist nur mit dem AD-Passwort möglich und bestätigt den Besitz endgültig. |
| E2 | **Verknüpfung aller Benutzer an einem angekündigten Stichtag per Skript**, nicht geführt nach dem Login. | Das ist der einfachste und unkomplizierteste Weg: keine Keycloak-Eigenentwicklung (kein Java-SPI) und keine Nachzügler, die sich nie anmelden und deshalb nie verknüpft würden. Vertretbar, weil die Benutzer vorher per Mail **und** in der Anwendung informiert werden. → [ADR 0001](adr/0001-stichtag-verknuepfung.md) |
| E3 | **Abweichungen werden nie automatisch korrigiert**, sondern sind immer ein Klärfall für den Support. | Die Anwendungen referenzieren über die ITBC-Kennung. Eine automatische Umbenennung würde dort Daten still falsch zuordnen. |
| E4 | **Der bestehende Keycloak-Benutzer wird verknüpft**, nicht gelöscht und neu angelegt. Variante F: technisch per Partial Import mit **gleicher ID** ([ADR 0002](adr/0002-variante-f-partial-import.md)). Nur beim Kennungswechsel nach dem Stichtag wird ausgewichen (neue ID, Rollen und Gruppen werden übertragen). | Rollen und Gruppen müssen erhalten bleiben. (Die `sub`-ID ist zwar egal, aber Neuanlage hieße, Rollen und Gruppen per Skript wiederherzustellen. Das ist nur die Ausweichlösung.) |
| E5 | **Schon ab Go-live:** Benutzername muss `^itbc[0-9]{6}$` entsprechen, E-Mail muss zur Firmendomain gehören und bestätigt sein. Benutzername und Firmen-E-Mail kann der Benutzer **nicht** ändern, nur der Support. Technisch: `editUsernameAllowed=true` mit Schreibrecht auf `username` nur für `admin`; Benutzer ohne Rolle `manage-account` und Required Action `UPDATE_PROFILE` aus (ein reines Admin-Schreibrecht auf `email` geht nicht, siehe Lab-Befund A4). | Jeder falsch registrierte Benutzer ist später ein Klärfall. Wäre der Benutzername änderbar, könnte jemand nachträglich eine fremde Kennung eintragen und den Besitznachweis aushebeln. |
| E6 | **Keycloak schreibt nie ins Firmen-AD** (Variante F: Edit Mode READ_ONLY). | Das AD gehört einem anderen Team. Keycloak prüft nur Anmeldedaten. |
| E7 | **Klärfälle behalten ihr Keycloak-Passwort bis zur Klärung.** Am Stichtag werden sie nur deaktiviert, sonst bleibt alles unberührt. Das Passwort entfällt erst bei der Verknüpfung im Einzelmodus. | Das Konto ist gesperrt, das Passwort also nutzlos. Mit ihm sieht die Person aber „Konto gesperrt, bitte Support“ statt „Passwort falsch“ und meldet sich gezielt. (Entschieden am 16.12.2026.) |

**Verworfene Alternativen**

- *Geführte Verknüpfung* (Hinweis nach dem Login, AD-Passwort eingeben, dann verknüpfen): Dafür wäre ein eigenes Keycloak-SPI nötig. Für alle, die sich nie anmelden, braucht man trotzdem einen Stichtag.
- *Verknüpfung nur über den Benutzernamen*: Ein Tippfehler ordnet ein Konto einer fremden Person zu.
- *Automatische Korrektur der ITBC-Kennung aus dem AD*: Das würde die Referenzen in den Anwendungen verfälschen.

---

## 4. Fachlicher Ablauf in Phasen

### Phase 0: Vorbereitung vor dem Go-live
- Realm mit Selbstregistrierung und E-Mail-Bestätigung.
- User Profile: Pattern-Validator `^itbc[0-9]{6}$` auf den Benutzernamen und eine Domain-Einschränkung auf die Firmen-E-Mail.
- Benutzername und Firmen-E-Mail für Benutzer schreibgeschützt, für den Support änderbar. Benutzer haben keine Profiländerung in der Account-Konsole; ihr Keycloak-Passwort ändern sie in Phase 1 über „Passwort vergessen“.
- Ein Passwort wird in Keycloak 26.8 erst **nach** der Bestätigung der E-Mail festgelegt. Wer nie bestätigt, hat kein Passwort.

### Phase 1: Registrierungsphase (Go-live bis Ankündigung)
- Personen registrieren sich mit ITBC-Kennung, Firmen-E-Mail und eigenem Keycloak-Passwort und bestätigen ihre E-Mail.
- Die Anmeldung erfolgt **nur** mit dem Keycloak-Passwort.
- Korrekturen an Benutzername oder E-Mail macht ausschließlich der Support.

### Phase 2: Ankündigung und Probelauf (Stichtag − 14 Tage)
- Das AD ist technisch angebunden, aber noch nicht für den Login aktiv.
- **Ankündigung** per Mail an alle Lokalen Benutzer und als Hinweis in der Anwendung und auf der Login-Seite: „Ab dem TT.MM. meldest du dich mit deiner ITBC-Kennung und deinem AD-Passwort an.“
- **Probelauf:** Ein Skript prüft für jeden Lokalen Benutzer, ob ein AD-Konto mit dieser ITBC-Kennung existiert **und** ob die Firmen-E-Mail dem `mail`-Attribut dieses AD-Kontos entspricht. Ergebnis ist ein Bericht mit „verknüpfbar“, „Klärfall + Grund“ oder „unbestätigt, wird deaktiviert“. Unbestätigte Benutzer bekommen keine Mail, denn ihre Adresse ist nicht vertrauenswürdig.
- Jeder erkannte Klärfall bekommt **sofort** eine Mail mit der Bitte, sich beim Support zu melden. So lassen sich viele Fälle noch vor dem Stichtag lösen.
- Der Probelauf zeigt auch, ob `mail` im AD zuverlässig gepflegt ist (offener Punkt, siehe Abschnitt 8). Bei vielen Abweichungen wird das AD-Team vor dem Stichtag eingebunden.
- Der Probelauf kann beliebig oft wiederholt werden.

### Phase 3: Stichtag
Ein Skriptaufruf (`verknuepfung.py stichtag`). Die Reihenfolge ist festgelegt und für Variante B sicherheitskritisch:
1. Selbstregistrierung und „Passwort vergessen“ werden abgeschaltet.
2. Letzter Probelauf.
3. Offene Klärfälle werden **deaktiviert** (nicht gelöscht) und bekommen erneut die Klärfall-Mail. Ihr Keycloak-Passwort bleibt unberührt (E7).
4. Unbestätigte Benutzer werden **deaktiviert** (nicht gelöscht, ohne Mail), und ihr Passwort wird gelöscht. Benutzername, E-Mail und Registrierungsdatum bleiben zur Übersicht erhalten.
5. Das Skript **verknüpft** alle passenden Lokalen Benutzer: Der bestehende Benutzer wird mit dem AD-Konto verbunden, und das Keycloak-Passwort wird gelöscht. Rollen und Gruppen bleiben.
6. **Erst jetzt** wird die AD-Anbindung aktiviert (LDAP-Provider bzw. Identity Provider mit direkter Weiterleitung). Ab jetzt ist die Anmeldung nur noch mit ITBC-Kennung und AD-Passwort möglich.

### Phase 4: Betrieb nach dem Stichtag
- Verknüpfte Benutzer melden sich mit dem AD-Konto an.
- Personen, die sich nie registriert haben, müssen das auch nicht mehr tun: Ihr AD-Konto ist ihr Login. Wer sich anmelden darf, steuert das AD-Team. Das liegt außerhalb unseres Scopes.
- **Rollen** funktionieren wie vor dem Stichtag: Jeder Benutzer bekommt beim ersten Login automatisch die **Mitarbeiterrolle** (Default-Rolle des Realms). Das gilt auch für Benutzer, die erst nach dem Stichtag aus dem AD kommen, denn auch sie sind Keycloak-Benutzer. Weitere Rollen, z. B. die Bearbeitungsrolle, werden wie bisher nachträglich manuell zugewiesen.
- Klärfälle sehen beim Login statt einer technischen Fehlermeldung einen Hinweis mit Link zur Kontakt- bzw. Support-Seite.
- Der Support klärt die Fälle (siehe Abschnitt 6).

---

## 5. Sonderfälle

Beispielpersonen: **Anna** (echte Kennung `itbc123456`) und **Bernd** (echte Kennung `itbc123465`).

| Fall | Was passiert | Behandlung |
|---|---|---|
| **Zahlendreher, Kennung gehört niemandem** (Anna registriert sich als `itbc123457`) | Der Probelauf findet kein AD-Konto. | Klärfall, Mail an Anna. Der Support korrigiert den Benutzernamen auf `itbc123456`. |
| **Kennung gehört einer anderen Person** (Anna registriert sich als `itbc123465` = Bernd). *Häufigster Klärfall.* | Das AD-Konto existiert, aber Annas E-Mail passt nicht zu Bernds `mail`. Keine Verknüpfung. | Klärfall, Mail an Anna. Bernd kann sich nicht registrieren, weil die Kennung belegt ist. Nach dem Stichtag sieht er beim Login die Meldung „Konto deaktiviert“ mit Kontakt-Hinweis. Der Support korrigiert zuerst Annas Konto (`itbc123456`) und gibt damit die Kennung für Bernd frei. |
| **E-Mail weicht vom AD ab** (Tippfehler, andere Schreibweise, `mail` im AD leer) | Keine Verknüpfung. | Klärfall. Die E-Mail wird nach Prüfung durch den Support korrigiert, oder das AD-Team pflegt `mail` nach. |
| **Person meldet sich vor dem Stichtag nie an** | Spielt keine Rolle: Die Verknüpfung läuft über das Skript, nicht über einen Login. | Keine. Beim ersten Login nach dem Stichtag gilt das AD-Passwort. |
| **Person versucht nach dem Stichtag das alte Keycloak-Passwort** | Die Anmeldung schlägt fehl, weil es kein Keycloak-Passwort mehr gibt. | Der Hinweis auf der Login-Seite verweist auf das AD-Passwort. |
| **Person hat sich nie registriert** | Nach dem Stichtag meldet sie sich direkt mit dem AD-Konto an. | Keine. Zugangssteuerung über das AD-Team. |
| **Klärfall wird vor dem Stichtag gelöst** | Der Support korrigiert die Daten, und der Benutzer wird am Stichtag ganz normal verknüpft. | Kein Einzelmodus nötig. |
| **Unbestätigter Benutzer** (E-Mail nie bestätigt) | Er konnte sich nie in der Anwendung anmelden. Am Stichtag wird er ohne Mail deaktiviert. | Kein Klärfall. Ist es die echte Person, belegt der deaktivierte Benutzer aber ihre ITBC-Kennung: Beim AD-Login sieht sie „Konto deaktiviert“ mit Kontakt-Hinweis und meldet sich beim Support. Der Support prüft die Identität, löscht den unbestätigten Benutzer oder verknüpft ihn im Einzelmodus. |
| **Klärfall wird nach dem Stichtag gelöst** | Das Konto ist deaktiviert. | Der Support korrigiert die Daten und verknüpft den Benutzer mit dem Skript im **Einzelmodus**. Danach wird das Konto aktiviert. |

---

## 6. Klärung durch den Support

1. Die Person meldet sich auf die Klärfall-Mail hin oder über den Kontakt-Hinweis auf der Login-Seite.
2. Der Support **prüft die Identität**, z. B. per Rückruf über die bekannte Firmen-Telefonnummer.
3. **Vor dem Stichtag:** Der Support korrigiert ITBC-Kennung und/oder Firmen-E-Mail in der Admin-Konsole. Die Verknüpfung erfolgt am Stichtag.
4. **Nach dem Stichtag:** Korrektur, Verknüpfung und Aktivierung in **einem** Schritt mit dem Skript im Einzelmodus, z. B. `verknuepfung.py einzel itbc123465 --neue-kennung itbc123456 --identitaet-geprueft`. Die Admin-Konsole lehnt in Variante F Korrekturen auf Werte ab, die es im AD gibt. Der Einzelmodus verknüpft nur, wenn die korrigierten Daten zum AD-Konto passen.
5. **Hat sich die ITBC-Kennung geändert, werden die Verantwortlichen der Anwendungen informiert**, damit sie ihre Referenzen nachziehen. Das ist Pflicht, weil die Anwendungen über die Kennung referenzieren.

---

## 7. Technischer Ablauf je Anbindungsvariante

Die fachlichen Phasen sind identisch, nur die Technik unterscheidet sich. Beide Varianten sind im Lab erprobt ([Lab-Ergebnisse](lab-ergebnisse.md), [Lab](../lab/README.md)). Das Skript `lab/scripts/verknuepfung.py` (Modi `probelauf`, `stichtag`, `einzel`) arbeitet über die Keycloak Admin REST API und liest das AD per LDAPS (nur lesend).

### Variante F: LDAP User Federation
- In Phase 2 wird die LDAP-Federation eingerichtet, aber **deaktiviert** (LDAPS, Service-Konto mit Leserechten, Edit Mode **READ_ONLY**, Import an).
- Bei gleichem Benutzernamen gewinnt der lokale Eintrag (bestätigt). Keycloak verknüpft also nicht von selbst.
- Stichtag: Das Skript schreibt jeden passenden Benutzer per **Partial Import mit gleicher ID** neu, mit `federationLink`, `LDAP_ID` (objectGUID) und `LDAP_ENTRY_DN`, Rollen und Gruppen bleiben, ohne Passwort. Danach aktiviert es den Provider. Über die normale Admin-API geht das nicht ([ADR 0002](adr/0002-variante-f-partial-import.md)).
- Einen Benutzer nie von Hand mit `federationLink` versehen: Ohne passende `LDAP_ID` löscht Keycloak ihn und importiert ihn neu (neue ID, Rollen weg).
- Klärfälle bleiben lokal und deaktiviert. Wer mit der richtigen Kennung kommt, aber dessen E-Mail noch beim gesperrten Benutzer liegt, wird abgewiesen. Ein leeres Zweitkonto entsteht nicht.
- Einzelmodus: Eine E-Mail-Korrektur erfolgt zusammen mit der Verknüpfung (gleiche ID). Ein Kennungswechsel läuft über die Ausweichlösung: E-Mail freigeben, Keycloak importiert das AD-Konto, Rollen und Gruppen werden übertragen, der alte Benutzer wird mit JSON-Sicherung gelöscht. **Dabei gibt es eine neue ID.**

### Variante B: Identity Brokering (ADFS / Entra ID)
- In Phase 2 wird der Identity Provider eingerichtet, aber **deaktiviert**. Solange er deaktiviert ist, ist keine verfrühte Verknüpfung möglich, auch nicht über `kc_idp_hint`.
- First Broker Login: eigener Flow aus „Create User If Unique“ und „Automatically set existing user“ (beide ALTERNATIVE). Neue AD-Benutzer werden angelegt, bestehende automatisch verknüpft.
- **Sicherheitsregel:** Der Auto-Link verknüpft schon, wenn Kennung **oder** E-Mail passt. Im Lab landete Bernd so in Annas Konto, solange es aktiv war. Gegen deaktivierte Benutzer wird nicht verknüpft. Deshalb muss das Skript am Stichtag alle Klärfälle und Unbestätigten deaktivieren, **bevor** der IdP aktiviert wird. Den IdP nie vorher von Hand aktivieren.
- Stichtag: Das Skript löscht die Passwörter der passenden Benutzer, aktiviert den IdP und setzt im Browser-Flow den „Identity Provider Redirector“ auf den IdP (direkte Weiterleitung). Die eigentliche Verknüpfung entsteht beim ersten IdP-Login.
- Einzelmodus: Korrektur per Partial Import mit gleicher ID, Required Actions werden dabei entfernt. Die Verknüpfung folgt beim nächsten IdP-Login.

### Für beide Varianten
- Neue AD- bzw. IdP-Benutzer bekommen die Default-Rolle (Mitarbeiterrolle) automatisch (bestätigt).
- Meldungen mit Kontakt-Hinweis über Realm-Übersetzungen, ohne eigenes Theme: `accountDisabledMessage`, `emailExistsMessage`, `federatedIdentityExistsMessage`, `identityProviderUnexpectedErrorMessage` und ab dem Stichtag `invalidUserMessage`.
- Der E-Mail-Vergleich ignoriert die Groß- und Kleinschreibung. Gehört die Adresse im AD mehreren Konten, ist das ein Klärfall.
- Fehlende AD-Rechte erzeugen keinen Fehler, sondern scheinbare Klärfälle (Konto nicht gefunden, `mail` leer). Deshalb liest das Skript vor jedem Lauf ein **Referenzkonto** (`LDAP_TESTKENNUNG`) und bricht ab, wenn es fehlt oder ein Attribut nicht lesbar ist. Sind mehr als 30 % der geprüften Benutzer Klärfälle wegen fehlendem Konto oder fehlender `mail` (`PLAUSI_SCHWELLE`), warnt es: Der Probelauf versendet dann keine Klärfall-Mails, der Stichtag bricht vor dem ersten Eingriff an Benutzern ab. Übergehen lässt sich das nur mit `--trotz-warnung`.
- Nach jedem Keycloak-Update: `lab/lab.sh test` laufen lassen.

---

## 8. Offene Punkte

| Punkt | Wer klärt | Bis wann |
|---|---|---|
| Anbindung als LDAP (Variante F) oder über ADFS/Entra ID (Variante B)? LDAPS-Erreichbarkeit, Service-Konto? | Projekt mit AD-Team | vor Phase 2 |
| **Variante B: Claims des IdP.** Die ITBC-Kennung muss als Benutzername ankommen (Entra liefert als `preferred_username` meist den UPN, dann braucht es z. B. `onPremisesSamAccountName` und einen Username-Mapper), und `email` muss dem AD-Attribut `mail` entsprechen. Sonst greifen Probelauf und Auto-Link auf unterschiedliche Werte zu. | Projekt mit AD-/Entra-Team | vor Phase 2 |
| **Variante B: AD-Lesezugriff für das Skript.** Auch in Variante B braucht der Probelauf die AD-Daten (Kennung, `mail`). Entweder LDAPS mit Service-Konto oder ein Export vom AD-Team. Den Export müsste das Skript noch einlesen können (kleine Erweiterung). | Projekt mit AD-Team | vor Phase 2 |
| Ist `mail` im AD für alle Personen gepflegt und identisch mit der Firmen-E-Mail? | Probelauf zeigt es | Phase 2 |
| Konkreter Stichtag und Text der Ankündigung | Projekt | vor Phase 2 |
| Skript für den Betrieb: Service-Account-Client statt Admin-Passwort, SMTP und Mailtext final, Ablage und Ausführung | Projekt | vor Phase 2 |
| **AD-Zugriff für das Skript:** Darf es das Service-Konto von Keycloak nutzen oder braucht es ein eigenes Lese-Konto? Ist LDAPS vom Ausführungsrechner aus freigegeben? Welches Konto dient als Referenzkonto für die Vorabprüfung (`LDAP_TESTKENNUNG`, mit gepflegter `mail`)? Lauf mit dem SOC abstimmen, damit die LDAP-Abfragen nicht als Aufklärung gemeldet werden. | Projekt mit AD-Team und IT-Sicherheit | vor Phase 2 |

---

## 9. Lab

Das Lab liegt in [`lab/`](../lab/README.md): Keycloak 26.8.3, Samba AD DC und ein zweiter Keycloak als simulierter ADFS bzw. Entra ID, alles in Docker Compose. `lab/lab.sh test` spielt Phase 0 bis 4 und die Support-Fälle aus Abschnitt 5 und 6 für beide Varianten durch und prüft die Ergebnisse. Die Befunde stehen in [lab-ergebnisse.md](lab-ergebnisse.md).

**Nicht im Scope:** Pflege der AD-Konten und Steuerung, welche AD-Konten sich anmelden dürfen (AD-Team).
