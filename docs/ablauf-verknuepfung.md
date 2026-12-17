# Umstellung der Anmeldung auf das Firmen-AD

| | |
|---|---|
| **Stand** | 17.12.2026 |
| **Status** | Entwurf zur Abstimmung |
| **Repository** | `<URL des Repositorys eintragen>` |

Alle Dateipfade in diesem Dokument beziehen sich auf dieses Repository. Die Diagramme liegen dort als Bilder im Ordner `docs/diagramme/`. Daneben liegt jedes Diagramm zusätzlich als Textbeschreibung (Dateiendung `.mmd`, Format „Mermaid“). Wer ein Diagramm ändern will, ändert diesen Text und erzeugt das Bild mit `docs/diagramme/render.sh` neu. Fachbegriffe wie „Klärfall“ oder „Verknüpfter Benutzer“ sind im Glossar am Ende erklärt.

---

## TL;DR

- **Ausgangslage:** Die Anwendung geht live, bevor das Firmen-AD an Keycloak angebunden ist. Bis dahin registrieren sich die Personen selbst und melden sich mit einem eigenen Keycloak-Passwort an.
- **Ziel:** Später meldet sich jede Person nur noch mit ihrem AD-Konto an. Bestehende Benutzer behalten dabei ihre ITBC-Kennung, ihre Rollen und ihre Gruppen. Für die Anwendungen ändert sich nichts.
- **Risiko:** Die ITBC-Kennung tippt jede Person bei der Registrierung selbst ein. Ein Zahlendreher könnte dazu führen, dass jemand das Konto einer fremden Person bekommt.
- **Lösung:** Ein Benutzer wird nur dann automatisch mit einem AD-Konto verknüpft, wenn **ITBC-Kennung und bestätigte Firmen-E-Mail** beide zu diesem AD-Konto passen. Alles andere ist ein Klärfall für den Support. Daten werden nie automatisch korrigiert.
- **Vorbedingung:** Ab dem Go-live gelten feste Regeln für die Registrierung, zum Beispiel das Format der Kennung, nur Firmen-E-Mail und Bestätigung der E-Mail. Außerdem müssen die Anwendungen Benutzer über die ITBC-Kennung identifizieren.
- **Ablauf:** Ankündigung und Probelauf 14 Tage vor einem festen Stichtag. Am Stichtag stellt ein Skript alle Benutzer in einem Lauf um.
- **Technik:** Es gibt zwei Varianten. Welche wir nutzen, hängt davon ab, was das AD-Team anbietet: **User Federation** (Keycloak spricht direkt per LDAP mit dem AD) oder **Identity Brokering** (Anmeldung über ADFS oder Entra ID). Beide sind in einem Testaufbau vollständig erprobt und kommen ohne Eigenentwicklung in Keycloak aus.
- **Empfehlung:** User Federation, wenn das AD-Team einen LDAPS-Zugang mit Service-Konto bereitstellt. Identity Brokering, wenn die Anmeldung über Entra ID im Unternehmen gesetzt ist.
- **Offen:** Welche Variante, der konkrete Stichtag und einige Fragen an das AD-Team (Kapitel 9).

| Wann | Was |
|---|---|
| vor dem Go-live | Regeln für die Registrierung in Keycloak einrichten (Kapitel 2) |
| Go-live | Personen registrieren sich selbst |
| Stichtag minus 14 Tage | Ankündigung, Probelauf, Klärfall-Mails, Support klärt Fälle |
| Stichtag | Backup, Skript stellt alle Benutzer um, AD-Anmeldung wird aktiviert |
| danach | Anmeldung nur mit AD-Konto, Support klärt Restfälle |

---

## 1. Problemstellung und Ziel

### 1.1 Ausgangslage

- Die Anwendung soll live gehen, **bevor** das Firmen-AD an Keycloak angebunden werden kann. Die Anbindung braucht noch Zeit.
- Bis dahin registrieren sich die Benutzer selbst in einem eigenen Keycloak-Realm (Keycloak 26.8.3). Sie melden sich mit einem eigenen Keycloak-Passwort an.
- Jede Person hat bereits ein AD-Konto. Es ist über ihre ITBC-Kennung (`itbc` und 6 Ziffern, zum Beispiel `itbc123456`) eindeutig.
- Später soll sich jede Person weiterhin über Keycloak anmelden, aber **nur noch mit ihrem AD-Konto**. Das Keycloak-Passwort gilt dann nicht mehr.

### 1.2 Das eigentliche Problem

Die ITBC-Kennung tippt die Person bei der Registrierung selbst ein. Ein Zahlendreher ist nicht auszuschließen, zum Beispiel `itbc123465` statt `itbc123456`. Würde man allein über den Benutzernamen verknüpfen, bekäme eine fremde Person das Konto samt allen Daten in den Anwendungen.

Die zentrale Frage ist deshalb: **Wie weisen wir nach, dass ein AD-Konto wirklich der Person hinter einem selbstregistrierten Benutzer gehört?**

Unsere Antwort, der **Besitznachweis**, besteht aus drei Teilen:

1. Die ITBC-Kennung passt zu einem AD-Konto.
2. Die Firmen-E-Mail, die die Person bei der Registrierung bestätigt hat, ist genau die E-Mail, die in diesem AD-Konto hinterlegt ist.
3. Nach der Umstellung ist die Anmeldung nur noch mit dem AD-Passwort möglich. Der erste Login bestätigt den Besitz endgültig.

Eine fremde Kennung zu erwischen und **gleichzeitig** das Postfach genau dieser fremden Person zu kontrollieren, ist praktisch ausgeschlossen.

### 1.3 Ziel

Nach dem Stichtag gilt:

- Jeder selbstregistrierte Benutzer, dessen ITBC-Kennung und Firmen-E-Mail zu einem AD-Konto passen, ist mit diesem AD-Konto verknüpft. Er meldet sich nur noch mit seinen AD-Anmeldedaten an.
- Rollen, Gruppen und ITBC-Kennung bleiben erhalten. Die Anwendungen müssen nichts anpassen.
- Es gibt keine gültigen Keycloak-Passwörter mehr. Selbstregistrierung und „Passwort vergessen“ sind abgeschaltet. Passwörter verwaltet die Firma über ihren gewohnten AD-Prozess.
- Wer nicht automatisch verknüpft werden konnte, ist ein Klärfall. Sein Konto ist gesperrt, aber nicht gelöscht, und der Support klärt den Fall.
- Personen, die sich nie registriert haben, melden sich direkt mit ihrem AD-Konto an. Keycloak legt sie beim ersten Login automatisch an.
- Es gibt keine Eigenentwicklung in Keycloak. Alles läuft über Konfiguration und ein Skript, das die offizielle Verwaltungsschnittstelle von Keycloak nutzt.

### 1.4 Nicht Teil dieses Vorhabens

- Pflege der AD-Konten, zum Beispiel der E-Mail-Adressen im AD. Das macht das AD-Team.
- Steuerung, welche AD-Konten sich anmelden dürfen. Nach der Umstellung darf sich jedes gültige AD-Konto anmelden. Wer Zugang bekommt, steuert das AD-Team.
- Keycloak schreibt nie ins Firmen-AD. Es liest nur und prüft Anmeldedaten.

---

## 2. Vorbedingungen

Diese Regeln müssen **vor dem Go-live** eingerichtet sein. Was sich bis zur Umstellung falsch registriert hat, lässt sich später nicht automatisch korrigieren. Jeder Verstoß wird am Stichtag zum Klärfall und damit zu Arbeit für den Support.

Die Einstellungen sind unabhängig davon, welche Variante später kommt. Sie hängen also nicht von den Antworten des AD-Teams ab.

### 2.1 Selbstregistrierung in Keycloak

| Regel | Einstellung in Keycloak | Begründung |
|---|---|---|
| Der Benutzername ist die ITBC-Kennung im Format `itbc` und 6 Ziffern. | Prüfregel im Benutzerprofil (User Profile) mit dem Muster `^itbc[0-9]{6}$`. Großbuchstaben wandelt Keycloak automatisch in Kleinbuchstaben um. | Falsche Formate fallen schon bei der Registrierung auf. Die Kennung ist der Schlüssel, über den wir das AD-Konto finden. |
| Als E-Mail ist nur eine Adresse der Firmendomain erlaubt. | Prüfregel im Benutzerprofil für die Domain. | Die Firmen-E-Mail ist Teil des Besitznachweises. Eine private Adresse ließe sich nicht mit dem AD abgleichen. |
| Die E-Mail muss bestätigt werden. | „E-Mail bestätigen“ (Verify Email) ist eingeschaltet. In Keycloak 26.8 vergibt die Person ihr Passwort erst nach der Bestätigung. | Nur wer das Firmenpostfach kontrolliert, kommt in die Anwendung. Wer nie bestätigt, hat kein Passwort und konnte sich nie anmelden. |
| Kennung und Firmen-E-Mail kann nur der Support ändern, nicht der Benutzer selbst. | Benutzername änderbar (`editUsernameAllowed`), aber Schreibrecht im Benutzerprofil nur für Administratoren. Benutzer haben die Rolle `manage-account` nicht, und die Aktion „Profil aktualisieren“ (`UPDATE_PROFILE`) ist ausgeschaltet. | Könnte der Benutzer seine Kennung ändern, könnte er nachträglich eine fremde Kennung eintragen und den Besitznachweis aushebeln. |
| Jeder Benutzer bekommt automatisch die Mitarbeiterrolle. | Standardrolle des Realms (Default-Rolle). | Das gilt später genauso für Personen, die direkt aus dem AD kommen. Beide Wege führen zu denselben Grundrechten. |
| Fehlermeldungen enthalten einen Kontakt zum Support. | Eigene Meldungstexte über die Übersetzungen des Realms, kein eigenes Design (Theme) nötig. | Die Person sieht „Bitte wende dich an den Support“ statt einer technischen Meldung und meldet sich gezielt. |

**Nebenwirkung:** Benutzer können in der Kontoverwaltung von Keycloak nichts mehr selbst ändern. Ihr Keycloak-Passwort ändern sie bis zur Umstellung über „Passwort vergessen“.

**Warum nicht einfach „E-Mail nur für Administratoren änderbar“?** Das haben wir getestet. Dann legt die Registrierung Benutzer **ohne** E-Mail an, und die Bestätigung entfällt. Das würde den Besitznachweis aushebeln.

Die Einstellungen sind im Testaufbau vollständig umgesetzt (`lab/scripts/setup_lab.py`). Dieses Skript ist aber nur für den Testaufbau gedacht und **löscht vorhandene Realms**. Für die Produktion braucht es eine eigene Checkliste oder ein Skript, das nichts löscht (siehe Kapitel 9).

### 2.2 Anforderungen an die Anwendungen

| Anforderung | Begründung |
|---|---|
| Benutzer werden über die **ITBC-Kennung** identifiziert, nicht über die interne Keycloak-ID (`sub`). Die Kennung steht im Anmelde-Token im Feld `preferred_username`. | Die Kennung ist firmenweit eindeutig und bleibt über die Umstellung gleich. Die interne Keycloak-ID kann sich in Sonderfällen ändern, zum Beispiel bei einem Kennungswechsel durch den Support (Kapitel 4.7). |
| Die Kennung wird in **Kleinbuchstaben** gespeichert und verglichen. | Keycloak liefert sie immer klein. So gibt es keine Doppelungen wie `ITBC123456` und `itbc123456`. |
| Die **E-Mail-Adresse ist kein Schlüssel**. | Sie kann sich ändern, zum Beispiel bei einer Namensänderung. |
| Bei einem **Kennungswechsel** ziehen die Anwendungsverantwortlichen ihre Daten nach. Der Support informiert sie. | Hat sich jemand mit einer falschen Kennung registriert und Daten in einer Anwendung erzeugt, hängen diese Daten an der falschen Kennung. Das kommt selten vor, muss dann aber zuverlässig passieren. |

### 2.3 Was in Keycloak zu einem Benutzer gespeichert ist

| Feld | Inhalt | Bemerkung |
|---|---|---|
| Benutzername | ITBC-Kennung | wird nie automatisch geändert |
| E-Mail | Firmen-E-Mail | bestätigt ja oder nein |
| Rollen und Gruppen | Mitarbeiterrolle und weitere, manuell vergebene Rollen | bleiben bei der Umstellung erhalten |
| Status der Verknüpfung | zum Beispiel „verknüpfbar“, „Klärfall“, „unbestätigt“, „verknüpft“, mit Grund | setzt das Skript zur Übersicht für den Support |
| Verbindung zum AD-Konto | bei User Federation: eindeutige ID des AD-Kontos; bei Identity Brokering: Verbindung zur Firmenanmeldung | entsteht am Stichtag bzw. beim ersten Login |

---

## 3. Organisatorischer Ablauf

![Zeitstrahl der Umstellung](diagramme/01-zeitstrahl.png)

### 3.1 Phasen

**Phase 0: Vor dem Go-live**
- Realm mit Selbstregistrierung und allen Regeln aus Kapitel 2 einrichten.
- Hinweis auf der Registrierungsseite: Kennung sorgfältig eintragen, nur die Firmen-E-Mail verwenden.

**Phase 1: Registrierung (Go-live bis zur Ankündigung)**
- Personen registrieren sich mit ITBC-Kennung, Firmen-E-Mail und eigenem Passwort und bestätigen ihre E-Mail.
- Korrekturen an Kennung oder E-Mail macht ausschließlich der Support.

**Phase 2: Ankündigung und Probelauf (Stichtag minus 14 Tage)**
- Das AD ist technisch angebunden, aber noch **ausgeschaltet**.
- Alle Benutzer bekommen die Ankündigung per Mail, zusätzlich als Hinweis in der Anwendung und auf der Login-Seite.
- Der **Probelauf** prüft jeden Benutzer und erstellt einen Bericht. Jeder erkannte Klärfall bekommt sofort eine Mail mit der Bitte, sich beim Support zu melden. So lösen sich viele Fälle noch vor dem Stichtag.
- Der Probelauf zeigt auch, wie gut die E-Mail-Adressen im AD gepflegt sind. Gibt es viele Abweichungen, binden wir das AD-Team vor dem Stichtag ein.
- Der Probelauf darf beliebig oft wiederholt werden. Mails versenden wir nur beim ersten Lauf, sonst bekommen Klärfälle mehrere Mails.

**Phase 3: Stichtag**
- Datenbank-Backup von Keycloak (Kapitel 5).
- Das Skript stellt alle Benutzer in einem Lauf um (Kapitel 4.6).
- Kurzer Funktionstest, danach Freigabe.

**Phase 4: Betrieb nach der Umstellung** (Kapitel 6)

### 3.2 Kommunikationsplan

| Zeitpunkt | Wer | Was | Kanal |
|---|---|---|---|
| Go-live | alle, die sich registrieren | Kennung sorgfältig eintragen, Firmen-E-Mail verwenden | Hinweis auf der Registrierungsseite |
| Stichtag minus 14 Tage | alle Benutzer mit bestätigter E-Mail | „Ab dem TT.MM. meldest du dich mit deinem AD-Konto an.“ Der genaue Text hängt von der Variante ab (siehe unten). | Mail, Hinweis in der Anwendung und auf der Login-Seite |
| Stichtag minus 14 Tage | jeder Klärfall | Was nicht passt, und die Bitte, sich beim Support zu melden | Mail (automatisch durch den Probelauf) |
| Stichtag minus 14 Tage | Support | Briefing zu Klärfällen und Ablauf | intern |
| Stichtag minus 14 Tage | Anwendungsverantwortliche | Termin der Umstellung, Hinweis auf mögliche Kennungswechsel | Mail |
| Stichtag | jeder noch offene Klärfall | Konto ist gesperrt, bitte beim Support melden | Mail (automatisch durch das Skript) |
| Stichtag | alle | Neuer Hinweis auf der Login-Seite | Login-Seite (setzt das Skript) |
| nach dem Stichtag | Anwendungsverantwortliche | einzelne Kennungswechsel | Mail durch den Support |

Unbestätigte Benutzer bekommen keine Mails, weil ihre Adresse nicht bestätigt und damit nicht vertrauenswürdig ist.

**Text der Ankündigung je Variante:**
- *User Federation:* „Melde dich mit deiner ITBC-Kennung und deinem AD-Passwort an.“
- *Identity Brokering:* „Du wirst zur Firmenanmeldung weitergeleitet. Melde dich dort an wie bei anderen Firmenanwendungen.“ Bei Entra ID ist der Anmeldename meist die Firmen-E-Mail, nicht die ITBC-Kennung.

### 3.3 Zuständigkeiten

| Wer | Aufgaben |
|---|---|
| AE-Team | Keycloak einrichten, Skript betreiben, Probelauf und Stichtag durchführen, Backup, Einzelmodus nach Freigabe durch den Support |
| Support | Klärfälle annehmen, Identität prüfen, Daten korrigieren (vor dem Stichtag in der Keycloak-Verwaltung), Einzelmodus anstoßen, Anwendungsverantwortliche bei Kennungswechsel informieren |
| AD-Team | Anbindung bereitstellen (Kapitel 7.3), E-Mail-Adressen im AD pflegen, steuern, wer sich anmelden darf |
| Anwendungsverantwortliche | Benutzer über die ITBC-Kennung referenzieren, Hinweis in der Anwendung zeigen, Daten bei Kennungswechsel nachziehen |
| Projektleitung und Management | Stichtag und Variante freigeben |

### 3.4 Klärung durch den Support

![Ablauf der Klärung durch den Support](diagramme/10-klaerfall-support.png)

1. Die Person meldet sich auf die Klärfall-Mail hin oder über den Hinweis auf der Login-Seite.
2. Der Support **prüft die Identität**, zum Beispiel per Rückruf über die bekannte Firmen-Telefonnummer. Ohne geprüfte Identität wird nichts geändert.
3. **Vor dem Stichtag:** Der Support korrigiert Kennung oder E-Mail in der Keycloak-Verwaltung. Die Verknüpfung passiert dann ganz normal am Stichtag.
4. **Nach dem Stichtag:** Korrektur, Verknüpfung und Entsperren erfolgen in einem Schritt über das Skript im **Einzelmodus**. Das Skript verknüpft nur, wenn die korrigierten Daten zum AD-Konto passen.
5. **Hat sich die ITBC-Kennung geändert, informiert der Support die Anwendungsverantwortlichen.**

**Wichtig:** Ein gesperrter Benutzer darf nach dem Stichtag **nie von Hand in der Keycloak-Verwaltung entsperrt werden**, sondern nur über den Einzelmodus. Die Begründung steht in Kapitel 6.

---

## 4. Technische Umsetzung

### 4.1 Überblick

Die fachlichen Phasen sind in beiden Varianten gleich. Unterschiedlich ist nur, wie Keycloak mit dem AD spricht:

- **User Federation:** Keycloak greift direkt per LDAP auf das AD zu und prüft dort das Passwort. Die Person gibt ITBC-Kennung und AD-Passwort auf der Keycloak-Anmeldeseite ein.
- **Identity Brokering:** Keycloak leitet zur Firmenanmeldung weiter (ADFS oder Entra ID). Dort meldet sich die Person an, und Keycloak bekommt eine Bestätigung mit Kennung und E-Mail zurück.

Für beide Varianten gibt es **ein Skript** mit drei Betriebsarten (`lab/scripts/verknuepfung.py`):

| Betriebsart | Wann | Was |
|---|---|---|
| Probelauf | ab 14 Tage vor dem Stichtag, beliebig oft | prüft alle Benutzer, ändert nichts, schreibt einen Bericht, verschickt auf Wunsch Klärfall-Mails |
| Stichtag | einmal am Stichtag | stellt alle Benutzer um und schaltet die AD-Anmeldung ein |
| Einzelmodus | nach dem Stichtag, je Klärfall | verknüpft genau einen Benutzer nach geprüfter Identität, bei Bedarf mit Korrektur |

Das Skript liest das AD nur (über LDAPS) und arbeitet in Keycloak über dessen offizielle Verwaltungsschnittstelle (Admin-API). Es braucht also Netzwerkzugriff auf beide.

**Zu den Ablaufdiagrammen (Sequenzdiagramme):** Die Kästen sind die Beteiligten, die Pfeile die Schritte in zeitlicher Reihenfolge von oben nach unten. `loop` bedeutet „wird für jeden Benutzer wiederholt“, `alt` ist eine Fallunterscheidung und `opt` ein Schritt, der nur unter einer Bedingung passiert.

### 4.2 Zustände eines Benutzers

![Zustände eines Benutzers](diagramme/02-benutzer-zustaende.png)

Jeder Benutzer ist zu jedem Zeitpunkt in genau einem Zustand. Die einzigen Wege zum Verknüpften Benutzer sind der Stichtag, der Einzelmodus nach geprüfter Identität und der erste Login einer Person, die sich nie registriert hat. Bei Identity Brokering bereitet der Stichtag die Verknüpfung nur vor, die Verbindung entsteht beim ersten Login.

### 4.3 Prüfung eines Benutzers

Probelauf, Stichtag und Einzelmodus prüfen jeden Benutzer nach demselben Schema:

![Prüfung eines Benutzers](diagramme/03-pruefung-benutzer.png)

| Ergebnis | Bedeutung | Was am Stichtag passiert |
|---|---|---|
| verknüpfbar | Kennung und Firmen-E-Mail passen eindeutig zu einem aktiven AD-Konto | wird verknüpft, das Keycloak-Passwort wird gelöscht |
| Klärfall | etwas passt nicht, der Grund steht im Bericht | wird gesperrt und bekommt eine Mail, das Keycloak-Passwort bleibt (siehe unten) |
| unbestätigt | Firmen-E-Mail nie bestätigt | wird ohne Mail gesperrt |
| bereits verknüpft | schon erledigt | nichts |

**Warum behalten Klärfälle ihr Keycloak-Passwort?** Das Konto ist gesperrt, das Passwort also nutzlos. Mit ihm sieht die Person beim Login aber „Konto gesperrt, bitte an den Support wenden“ statt „Passwort falsch“ und meldet sich gezielt. Das Passwort wird bei der Verknüpfung im Einzelmodus gelöscht.

**Warum wird die E-Mail auch auf Eindeutigkeit im AD geprüft?** Gehört dieselbe Adresse im AD mehreren Konten, ist der Besitznachweis nicht eindeutig. Bei Identity Brokering könnte Keycloak sonst über die E-Mail mit dem falschen Konto verbinden.

### 4.4 Sicherungen im Skript

| Sicherung | Schützt vor |
|---|---|
| **Vorabprüfung:** Vor jedem Lauf liest das Skript ein festgelegtes Referenzkonto im AD. Fehlt es oder ist ein Feld nicht lesbar, bricht es ab. | Fehlende Leserechte erzeugen im AD keinen Fehler, sondern leere Ergebnisse. Ohne diese Prüfung sähe das aus wie lauter Klärfälle. |
| **Plausibilitätswarnung:** Fehlt bei mehr als 30 % der geprüften Benutzer das AD-Konto oder die E-Mail im AD, warnt das Skript. Der Probelauf verschickt dann keine Mails, der Stichtag bricht ab, bevor ein Benutzer verändert wird. | falscher Suchbereich im AD oder fehlende Rechte, die hunderte falsche Klärfall-Mails auslösen würden |
| **Ausdrückliche Bestätigung:** Der Stichtag läuft nur mit dem Schalter `--ja`, der Einzelmodus nur mit `--identitaet-geprueft`. | versehentlichen Start |
| **Nachkontrolle:** Nach jeder Verknüpfung (User Federation) prüft das Skript, ob interne ID, Rollen und Gruppen gleich geblieben sind und kein Keycloak-Passwort mehr existiert. Wenn nicht, wird der Benutzer als Klärfall gesperrt. | stillen Datenverlust |
| **Abbruch bei weiteren Anmeldemerkmalen:** Hat ein Benutzer zusätzlich zum Passwort zum Beispiel einen zweiten Faktor eingerichtet, verknüpft das Skript ihn nicht, sondern sperrt ihn als Klärfall (nur User Federation). | Verlust dieser Merkmale (siehe 4.7) |
| **Bericht:** Jeder Lauf endet mit einem Bericht, auf Wunsch als CSV-Datei. | fehlende Nachvollziehbarkeit |

### 4.5 Ablauf des Probelaufs

![Ablauf des Probelaufs](diagramme/05-sequenz-probelauf.png)

### 4.6 Ablauf am Stichtag

![Ablauf am Stichtag](diagramme/04-stichtag-ablauf.png)

**Die Reihenfolge ist festgelegt und darf nicht geändert werden.** Zuerst werden alle unpassenden Benutzer gesperrt, dann die passenden verknüpft, und **erst ganz zum Schluss** wird die AD-Anmeldung eingeschaltet. Bei Identity Brokering ist das sicherheitskritisch (Kapitel 4.8). Die AD-Anbindung darf deshalb nie vorher von Hand eingeschaltet werden.

Bricht das Skript wegen der Vorabprüfung oder der Plausibilitätswarnung ab, ist kein Benutzer verändert. Lediglich Selbstregistrierung und „Passwort vergessen“ sind dann schon abgeschaltet. Das Skript kann nach Klärung der Ursache erneut gestartet werden.

### 4.7 Variante User Federation (LDAP)

**Was das ist:** Keycloak verbindet sich direkt mit dem AD und prüft dort Benutzername und Passwort. Keycloak übernimmt die Benutzer aus dem AD in seine eigene Datenbank, schreibt aber nie zurück.

**Einrichtung in Phase 2** (eingerichtet, aber ausgeschaltet):

| Einstellung | Wert | Bemerkung |
|---|---|---|
| Verbindung | LDAPS (verschlüsselt) zum Domain Controller | Keycloak braucht das Zertifikat der Firmen-Zertifizierungsstelle |
| Anmeldung am AD | Service-Konto mit Leserechten | vom AD-Team |
| Bearbeitungsmodus | nur lesen (READ_ONLY) | Keycloak schreibt nie ins AD |
| Benutzer übernehmen | ja | nötig, damit Rollen und Gruppen in Keycloak vergeben werden können |
| Suchbereich | Ordner der Benutzerkonten im AD, mit Unterordnern | vom AD-Team; im Testaufbau nur ein Ordner ohne Unterordner |
| Benutzername | AD-Feld `sAMAccountName` | muss die ITBC-Kennung enthalten |
| Eindeutige ID | AD-Feld `objectGUID` | ändert sich nie, auch nicht bei Umbenennung |
| Regelmäßiger Abgleich | aus | Benutzer werden erst beim ersten Login übernommen |
| E-Mail aus dem AD vertrauen | ja | sonst müssten AD-Benutzer ihre E-Mail noch einmal bestätigen |

**Am Stichtag:**

![Stichtag bei User Federation](diagramme/06-sequenz-stichtag-federation.png)

**Wie die Verknüpfung technisch funktioniert:** Keycloak bietet keinen direkten Weg, einen bestehenden Benutzer an ein AD-Konto zu binden. Die nötigen Felder sind in der normalen Verwaltungsschnittstelle schreibgeschützt. Setzt man die Verbindung nur halb, löscht Keycloak den Benutzer und legt ihn aus dem AD neu an, ohne Rollen und Gruppen. Das haben wir im Testaufbau beobachtet.

Der funktionierende Weg ist die **Import-Funktion von Keycloak** (Partial Import). Das Skript schreibt den Benutzer mit **derselben internen ID** neu, mit Verbindung zum AD-Konto, denselben Rollen und Gruppen und ohne Passwort. Diese Entscheidung ist als Architekturentscheidung festgehalten (`docs/adr/0002-variante-f-partial-import.md`).

Folgen:
- Technisch wird der Benutzer dabei gelöscht und mit gleicher ID neu angelegt. Laufende Sitzungen und weitere Anmeldemerkmale, zum Beispiel ein zweiter Faktor, gehen verloren. Deshalb verknüpft das Skript Benutzer mit solchen Merkmalen nicht automatisch, sondern sperrt sie als Klärfall.
- Das Verhalten hängt an Interna von Keycloak. Nach jedem Keycloak-Update muss der Testaufbau erneut laufen (Kapitel 6).

**Anmeldung nach dem Stichtag:**

![Anmeldung bei User Federation](diagramme/08-sequenz-login-federation.png)

**Klärfälle bleiben sicher gesperrt.** Versucht Bernd sich anzumelden, während Anna seine Kennung belegt, bekommt er eine Meldung mit Support-Kontakt. Meldet sich Anna mit ihrer echten Kennung an, wird sie ebenfalls abgewiesen, weil ihre E-Mail noch beim gesperrten Benutzer liegt. Ein leeres Zweitkonto entsteht also nicht.

**Einzelmodus bei User Federation:**
- *E-Mail-Korrektur:* Korrektur und Verknüpfung erfolgen in einem Schritt, die interne ID bleibt gleich.
- *Kennungswechsel:* Hier lehnt Keycloak jeden direkten Weg ab. Das Skript legt deshalb eine Sicherung des alten Benutzers als Datei an, lässt Keycloak das richtige AD-Konto übernehmen, überträgt Rollen und Gruppen und löscht den alten Benutzer. **Die interne ID ändert sich dabei.** Das ist vertretbar, weil die Anwendungen über die Kennung referenzieren und bei einem Kennungswechsel ohnehin informiert werden.
- Nach dem Stichtag kann der Support Kennung oder E-Mail nicht mehr in der Keycloak-Verwaltung korrigieren, wenn der neue Wert im AD existiert. Korrekturen laufen deshalb immer über den Einzelmodus.

### 4.8 Variante Identity Brokering (ADFS oder Entra ID)

**Was das ist:** Keycloak prüft selbst kein Passwort. Es leitet zur Firmenanmeldung weiter und vertraut deren Bestätigung. Die Firmenanmeldung liefert dabei Kennung und E-Mail der Person mit.

**Einrichtung in Phase 2** (eingerichtet, aber ausgeschaltet):

| Einstellung | Wert | Bemerkung |
|---|---|---|
| Anbindung | OpenID Connect zu ADFS oder Entra ID | Keycloak wird dort als Anwendung registriert (AD-Team) |
| Benutzername | ITBC-Kennung aus der Anmeldebestätigung | Bei Entra ID kommt standardmäßig der Anmeldename (meist die E-Mail), nicht die Kennung. Dann braucht es eine Zuordnung, zum Beispiel aus dem Feld `onPremisesSamAccountName`. |
| E-Mail | muss der E-Mail im AD entsprechen | sonst prüft der Probelauf gegen andere Werte als Keycloak beim Login |
| Ablauf beim ersten Login | „Neu anlegen, wenn eindeutig“ und „Automatisch mit bestehendem Benutzer verbinden“ | Neue Personen werden angelegt, bestehende automatisch verbunden. |
| E-Mail vertrauen | ja | |
| Ausgeschaltet bis zum Stichtag | ja | Solange ausgeschaltet, ist keine verfrühte Verbindung möglich, auch nicht über Umwege. Das ist getestet. |

**Die wichtigste Sicherheitsregel:** Beim ersten Login verbindet Keycloak automatisch mit einem bestehenden Benutzer, wenn **Kennung oder E-Mail** passen. Eines von beiden reicht. Im Testaufbau landete Bernd so in Annas Konto, solange Annas Konto aktiv war. Mit **gesperrten** Benutzern verbindet Keycloak nicht. Deshalb ist die Reihenfolge am Stichtag zwingend: erst alle unpassenden Benutzer sperren, dann die Anmeldung einschalten. Und deshalb darf ein gesperrter Benutzer nie von Hand entsperrt werden.

**Am Stichtag:**

![Stichtag bei Identity Brokering](diagramme/07-sequenz-stichtag-brokering.png)

**Anmeldung nach dem Stichtag:**

![Anmeldung bei Identity Brokering](diagramme/09-sequenz-login-brokering.png)

**AD-Daten für das Skript:** Auch bei Identity Brokering braucht der Probelauf Kennung und E-Mail aus dem AD. Das geht entweder über einen LDAPS-Lesezugang oder über einen Export des AD-Teams. Für den Export müsste das Skript noch erweitert werden, damit es eine CSV-Datei einlesen kann.

**Einzelmodus bei Identity Brokering:** Das Skript korrigiert Kennung oder E-Mail mit **gleicher interner ID**, entfernt das Passwort und entsperrt den Benutzer. Die Verbindung entsteht beim nächsten Login.

### 4.9 Was für den Betrieb fertig ist und was noch fehlt

**Fertig:** Das Skript `lab/scripts/verknuepfung.py` ist für den echten Betrieb geschrieben. Alle Werte, die sich je Umgebung unterscheiden, kommen aus Umgebungsvariablen:

| Bereich | Werte | Woher |
|---|---|---|
| Keycloak | Adresse, Zugang über einen technischen Client (Service-Account) | AE-Team |
| AD | Adresse (LDAPS), Service-Konto und Passwort, Suchbereich, Zertifikat der Zertifizierungsstelle, Referenzkonto für die Vorabprüfung | AD-Team |
| Mail | Mailserver, Absender, Support-Kontakt | AE-Team |
| Anbindung | Name der LDAP-Anbindung bzw. des Identity Providers in Keycloak | AE-Team |

**Noch zu erledigen vor dem ersten echten Lauf:**
- Mailversand: Das Skript verschickt derzeit ohne Anmeldung und ohne Verschlüsselung am Mailserver. Falls der Firmen-Mailserver beides verlangt, ist das eine kleine Erweiterung.
- Texte der Klärfall-Mail und der Login-Meldung festlegen. Die Login-Meldung muss zur Variante passen.
- Zugang über den technischen Client einmal mit den nötigen Rechten testen. Im Testaufbau lief das Skript mit dem Administrator-Konto.
- Ein Fehler beim Mailversand bricht den Stichtag derzeit mitten im Lauf ab. Das Skript kann zwar erneut gestartet werden, es sollte aber robuster werden (Kapitel 8.2).
- Nur bei Identity Brokering ohne LDAPS-Lesezugang: das Einlesen eines AD-Exports.
- Eine Checkliste oder ein Skript für die Einstellungen aus Kapitel 2, das in der Produktion nichts löscht.

### 4.10 Testaufbau

Der Testaufbau liegt im Ordner `lab/`. Er besteht aus Keycloak 26.8.3, einem Samba-Server als Ersatz für das Firmen-AD, einem zweiten Keycloak als Ersatz für ADFS bzw. Entra ID und einem Mailserver, der alle Mails abfängt. Alles läuft in Docker.

Der Befehl `lab/lab.sh test` spielt den kompletten Ablauf mit zehn Testpersonen für beide Varianten durch und prüft die Ergebnisse automatisch. Alle Prüfungen sind bestanden. Die Testpersonen und ihre Fälle stehen in `lab/README.md`, die einzelnen Befunde in `docs/lab-ergebnisse.md`.

---

## 5. Backup

### 5.1 Warum

Der Stichtag verändert alle Benutzer in einem Lauf. Bei User Federation lässt sich die Verknüpfung nicht rückgängig machen. Bei beiden Varianten werden die Keycloak-Passwörter gelöscht. Der einzige vollständige Weg zurück ist das Backup.

### 5.2 Vor dem Stichtag

- **Generalprobe:** Ein aktuelles Backup der Produktion in eine Testumgebung einspielen und dort den Stichtag gegen das echte AD durchspielen. Das zeigt Laufzeit, Klärfall-Quote und Fehler vor dem eigentlichen Termin. Mails gehen dabei an einen Testmailserver.
- **Datenbank-Backup von Keycloak** direkt vor dem Lauf. Ein Export über die Keycloak-Verwaltung reicht nicht, weil er keine Passwörter enthält.
- Den Bericht des letzten Probelaufs als CSV-Datei aufbewahren.
- Den Stichtag in einem angekündigten Zeitfenster außerhalb der Hauptarbeitszeit durchführen.

### 5.3 Nach dem Lauf: Funktionstest und Freigabe

1. Bericht prüfen: Anzahl verknüpft, Klärfälle, unbestätigt, Fehler.
2. Anmeldung mit einem verknüpften Testkonto: Rollen und Gruppen vorhanden?
3. Anmeldung mit einer Person, die sich nie registriert hat: wird sie angelegt und bekommt sie die Mitarbeiterrolle?
4. Ein gesperrter Klärfall sieht die Meldung mit Support-Kontakt.
5. Danach Freigabe oder Rückweg.

### 5.4 Rückweg

| Situation | Was ist verändert | Rückweg |
|---|---|---|
| Abbruch durch Vorabprüfung | nichts | Ursache klären, erneut starten |
| Abbruch durch Plausibilitätswarnung | nur Selbstregistrierung und „Passwort vergessen“ abgeschaltet, Login-Meldung geändert | Ursache klären und erneut starten, oder die Schalter in der Keycloak-Verwaltung wieder einschalten |
| Fehler bei einzelnen Benutzern | diese Benutzer sind als Klärfall gesperrt, der Rest ist umgestellt | kein Rückweg nötig, Einzelfälle über den Einzelmodus |
| Skript bricht mitten im Lauf ab | ein Teil der Benutzer ist umgestellt | Ursache beheben und erneut starten. Bereits Verknüpfte werden übersprungen, Klärfälle bekommen allerdings erneut eine Mail. |
| Funktionstest schlägt grundsätzlich fehl | alles | Datenbank-Backup einspielen. Änderungen seit dem Backup gehen verloren, das sind dank abgeschalteter Registrierung aber kaum welche. |

### 5.5 Sicherungen im Einzelmodus

Beim Kennungswechsel (User Federation) legt das Skript vor dem Löschen eine Sicherung des alten Benutzers als JSON-Datei an. Diese Dateien enthalten personenbezogene Daten und müssen geschützt abgelegt werden.

---

## 6. Betrieb nach der Umstellung

- **Anmeldung:** Verknüpfte Benutzer melden sich mit ihrem AD-Konto an. Personen, die sich nie registriert haben, melden sich ebenfalls direkt an. Keycloak legt sie dabei an und vergibt die Mitarbeiterrolle. Das ist für beide Varianten getestet.
- **Rollen:** Weitere Rollen, zum Beispiel eine Bearbeitungsrolle, werden wie bisher von Hand vergeben.
- **Passwörter:** Passwörter verwaltet die Firma über ihren AD-Prozess. In Keycloak gibt es kein „Passwort vergessen“ mehr.
- **Zugang:** Wer sich anmelden darf, steuert das AD-Team.
- **Klärfälle:** Nur über den Einzelmodus (Kapitel 3.4).
- **Nie von Hand entsperren:** Ein gesperrter Benutzer darf nicht in der Keycloak-Verwaltung entsperrt werden.
  - *Identity Brokering:* Entsperrt der Support zum Beispiel Annas Konto, das noch Bernds Kennung trägt, verbindet Keycloak Bernd beim nächsten Login automatisch mit Annas Konto. Bernd sähe dann Annas Daten.
  - *User Federation:* Anna könnte sich wieder mit ihrem alten Keycloak-Passwort anmelden.
  - Der Einzelmodus verhindert beides, weil er vor dem Entsperren prüft und korrigiert. Empfehlung: die Rechte des Supports in Keycloak so einschränken, dass Entsperren von Hand gar nicht möglich ist (offene Frage, Kapitel 9).
- **Keycloak-Updates:** Vor jedem Update den Testaufbau mit der neuen Version laufen lassen (`lab/lab.sh test`). Das ist besonders bei User Federation wichtig, weil die Verknüpfung dort an Keycloak-Interna hängt. Das betrifft auch noch offene Einzelmodus-Fälle nach dem Stichtag.
- **Gesperrte Unbestätigte Benutzer** bleiben zur Übersicht erhalten. Ob und wann sie gelöscht werden, ist noch offen.

---

## 7. Empfehlung und Vergleich der Varianten

### 7.1 Vergleich

| Kriterium | User Federation (LDAP) | Identity Brokering (ADFS oder Entra ID) |
|---|---|---|
| Was das AD-Team liefern muss | LDAPS-Zugang, Service-Konto mit Leserechten, Zertifikat | Registrierung von Keycloak als Anwendung, Kennung und E-Mail in der Anmeldebestätigung, **zusätzlich** AD-Daten für den Probelauf (LDAPS oder Export) |
| Wie die Verknüpfung entsteht | Das Skript verknüpft am Stichtag vollständig. | Das Skript bereitet vor, Keycloak verbindet beim ersten Login automatisch. |
| Sicherheit der Verknüpfung | Verknüpft wird nur, was das Skript mit beiden Merkmalen geprüft hat. | Keycloak verbindet schon bei passender Kennung **oder** E-Mail. Sicher nur durch die Reihenfolge am Stichtag und die Regel „nie von Hand entsperren“. |
| Abhängigkeit von Keycloak-Interna | Ja, die Verknüpfung nutzt die Import-Funktion. Nach jedem Update testen. | Nein, nur Standardfunktionen |
| Anmeldung für Benutzer | Keycloak-Anmeldeseite mit ITBC-Kennung und AD-Passwort | Firmenanmeldung wie bei anderen Firmenanwendungen, eventuell mit zweitem Faktor und ohne erneute Anmeldung (Single Sign-on) |
| Kennungswechsel nach dem Stichtag | möglich, die interne ID ändert sich | möglich, die interne ID bleibt |
| Weg zurück nach dem Stichtag | nur über das Backup | nur über das Backup |
| Abhängigkeit im Betrieb | Keycloak muss das AD per LDAPS erreichen | Keycloak muss die Firmenanmeldung erreichen |

### 7.2 Empfehlung

- **User Federation**, wenn das AD-Team einen LDAPS-Zugang mit Service-Konto anbietet. Es braucht nur diesen einen Zugang, und den braucht das Skript ohnehin. Die Verknüpfung ist streng: Nur das Skript verknüpft, und nur nach Prüfung beider Merkmale. Die Abhängigkeit von Keycloak-Interna fängt der Testaufbau nach jedem Update ab.
- **Identity Brokering**, wenn die Anmeldung über Entra ID oder ADFS im Unternehmen gesetzt ist, zum Beispiel wegen eines zweiten Faktors, oder wenn LDAPS nicht erlaubt ist. Dann müssen die Anmeldebestätigung (Kennung und E-Mail) und die AD-Daten für den Probelauf geklärt sein, und die Regel „nie von Hand entsperren“ muss im Support fest verankert sein.

### 7.3 Was wir vom AD-Team brauchen

**Für User Federation:**
- [ ] Adresse des Domain Controllers für LDAPS (Port 636), erreichbar von Keycloak und vom Rechner, auf dem das Skript läuft
- [ ] Zertifikat der Zertifizierungsstelle, die das LDAPS-Zertifikat ausgestellt hat
- [ ] Service-Konto mit Leserechten auf die Felder `sAMAccountName`, `mail`, `objectGUID` und `userAccountControl`
- [ ] Suchbereich: in welchen Ordnern (OUs) die Benutzerkonten liegen, eventuell ein Filter für echte Personenkonten
- [ ] Ein Referenzkonto mit gepflegter E-Mail für die Vorabprüfung
- [ ] Bestätigung, dass `sAMAccountName` die ITBC-Kennung ist und `mail` die Firmen-E-Mail
- [ ] Abstimmung mit der IT-Sicherheit, damit die LDAP-Abfragen des Skripts nicht als Angriff gemeldet werden

**Für Identity Brokering:**
- [ ] Registrierung von Keycloak als Anwendung in ADFS oder Entra ID (Client-ID, Secret, Adressen)
- [ ] ITBC-Kennung und E-Mail in der Anmeldebestätigung. Bei Entra ID zum Beispiel aus `onPremisesSamAccountName`.
- [ ] Bestätigung, dass die gelieferte E-Mail dem AD-Feld `mail` entspricht
- [ ] Wie sich die Personen dort anmelden (Anmeldename), für den Text der Ankündigung
- [ ] AD-Daten für den Probelauf: LDAPS-Lesezugang wie oben oder ein Export mit Kennung, E-Mail und Kontostatus

---

## 8. Sonderfälle und Störfälle

Beispielpersonen: **Anna** (echte Kennung `itbc123456`) und **Bernd** (echte Kennung `itbc123465`).

### 8.1 Fachliche Sonderfälle

| Fall | Was passiert | Behandlung |
|---|---|---|
| **Zahlendreher, die Kennung gehört niemandem** (Anna registriert sich als `itbc123457`) | Der Probelauf findet kein AD-Konto. | Klärfall, Mail an Anna. Der Support korrigiert die Kennung auf `itbc123456`. |
| **Die Kennung gehört einer anderen Person** (Anna registriert sich als `itbc123465`, das ist Bernds Kennung). Das ist der häufigste Klärfall. | Das AD-Konto existiert, aber Annas E-Mail passt nicht zu Bernds E-Mail im AD. Keine Verknüpfung. | Klärfall, Mail an Anna. Bernd kann sich vorher nicht registrieren, weil die Kennung belegt ist. Nach dem Stichtag sieht er eine Meldung mit Support-Kontakt. Der Support korrigiert zuerst Annas Kennung und gibt damit die Kennung für Bernd frei. |
| **Die E-Mail weicht vom AD ab** (Tippfehler, andere Schreibweise) | Keine Verknüpfung. | Klärfall. Der Support korrigiert die E-Mail nach Prüfung, oder das AD-Team korrigiert sie im AD. |
| **Im AD ist keine E-Mail hinterlegt** | Keine Verknüpfung. | Klärfall. Das AD-Team pflegt die E-Mail nach, danach Einzelmodus bzw. Verknüpfung am Stichtag. |
| **Die E-Mail gehört im AD mehreren Konten** | Keine Verknüpfung, weil nicht eindeutig. | Klärfall, das AD-Team bereinigt die Daten. |
| **Das AD-Konto ist im AD deaktiviert** | Keine Verknüpfung. | Klärfall. Klären, ob die Person noch Zugang haben soll (AD-Team). |
| **Groß- und Kleinschreibung der E-Mail weicht ab** | Wird ignoriert, der Benutzer ist verknüpfbar. | keine |
| **Unbestätigter Benutzer** (E-Mail nie bestätigt) | Er konnte sich nie anmelden. Am Stichtag wird er ohne Mail gesperrt. | Kein Klärfall. Ist es die echte Person, belegt der gesperrte Benutzer aber ihre Kennung, und sie sieht beim Login eine Meldung mit Support-Kontakt. Der Support prüft die Identität und löscht den Benutzer oder verknüpft ihn im Einzelmodus. |
| **Klärfall wird vor dem Stichtag gelöst** | Der Support korrigiert, der Benutzer wird am Stichtag normal verknüpft. | Kein Einzelmodus nötig. |
| **Klärfall wird nach dem Stichtag gelöst** | Das Konto ist gesperrt. | Einzelmodus nach Identitätsprüfung |
| **Person meldet sich vor dem Stichtag nie an** | Egal, verknüpft wird über das Skript, nicht über einen Login. | keine |
| **Person hat sich nie registriert** | Sie meldet sich nach dem Stichtag direkt mit ihrem AD-Konto an und wird angelegt. | keine |
| **Person versucht nach dem Stichtag ihr altes Keycloak-Passwort** | Das klappt nicht, es gibt keins mehr. | Hinweis auf der Login-Seite verweist auf das AD-Passwort. |
| **AD-Konto, das nicht zu den Regeln passt** (keine `itbc`-Kennung, E-Mail einer anderen Domain, zum Beispiel bei Externen) | **Noch nicht getestet.** Die Regeln aus Kapitel 2 gelten für alle Benutzer des Realms. Möglich ist, dass der erste Login scheitert oder ein Formular erscheint, das die Person nicht ausfüllen kann. | Mit dem AD-Team klären, ob es solche Konten gibt, und im Testaufbau nachstellen (Kapitel 9). |

### 8.2 Technische Störfälle

| Störfall | Was passiert | Behandlung |
|---|---|---|
| AD nicht erreichbar oder Anmeldung des Service-Kontos abgelehnt | Das Skript bricht sofort ab, nichts ist geändert. | Netzwerkfreigabe, Passwort und Zertifikat prüfen |
| Fehlende Leserechte oder falscher Suchbereich | Vorabprüfung oder Plausibilitätswarnung schlagen an, nichts ist geändert. | mit dem AD-Team klären |
| Ungewöhnlich viele Klärfälle | Plausibilitätswarnung. Der Probelauf verschickt keine Mails, der Stichtag bricht ab. | Ursache klären. Nur wenn die Zahlen wirklich stimmen, mit `--trotz-warnung` fortfahren. |
| Fehler bei der Verknüpfung eines einzelnen Benutzers | Der Benutzer wird als Klärfall gesperrt, der Lauf geht weiter. | im Bericht prüfen, Einzelmodus |
| Mailserver nicht erreichbar während des Stichtags | Das Skript bricht derzeit mitten im Lauf ab. | Mailserver prüfen und erneut starten. Das Skript sollte hier robuster werden (Kapitel 9). |
| Ein gesperrter Benutzer wird von Hand entsperrt | siehe Kapitel 6: Bei Identity Brokering kann eine fremde Person in das Konto gelangen. | Organisatorisch verbieten und möglichst technisch verhindern |
| Die AD-Anbindung wird vor dem Skript von Hand eingeschaltet | Bei Identity Brokering verbindet Keycloak beim ersten Login falsche Personen mit fremden Konten. | Nie von Hand einschalten, nur das Skript schaltet ein. |
| Keycloak-Update verändert das Verhalten | Die Verknüpfung bei User Federation kann scheitern. Die Nachkontrolle erkennt das und sperrt den Benutzer als Klärfall. | Vor jedem Update den Testaufbau laufen lassen |

---

## 9. Offene Fragen

### 9.1 Fragen an das AD-Team

| Frage | Bis wann |
|---|---|
| Welche Variante bietet das AD-Team an, User Federation (LDAPS) oder Identity Brokering (ADFS oder Entra ID)? | vor Phase 2 |
| Alle Punkte der passenden Checkliste in Kapitel 7.3 | vor Phase 2 |
| Ist die E-Mail im AD für alle Personen gepflegt und identisch mit der Firmen-E-Mail? Der Probelauf zeigt es, das AD-Team sollte aber vorab informiert sein. | Phase 2 |
| Gibt es AD-Konten ohne `itbc`-Kennung oder mit E-Mail einer anderen Domain, die sich anmelden sollen? | vor Phase 2 |
| Darf das Skript das Service-Konto von Keycloak mitbenutzen, oder braucht es ein eigenes Lesekonto? Ist LDAPS vom Rechner des Skripts aus freigegeben? | vor Phase 2 |

### 9.2 Intern zu klären

| Frage | Bis wann |
|---|---|
| Termin des Go-live. Die Einstellungen aus Kapitel 2 müssen bis dahin in der Produktion stehen. Dafür braucht es eine Checkliste oder ein Skript, das nichts löscht. | vor dem Go-live |
| Konkreter Stichtag und Texte (Ankündigung, Klärfall-Mail, Login-Meldung) passend zur Variante | vor Phase 2 |
| Betrieb des Skripts: Auf welchem Rechner läuft es, mit welchem technischen Zugang zu Keycloak, über welchen Mailserver? | vor Phase 2 |
| Wer führt den Einzelmodus aus, der Support selbst oder das AE-Team auf Anforderung des Supports? | vor dem Stichtag |
| Wie verhindern wir, dass gesperrte Benutzer von Hand entsperrt werden? Regel im Support und/oder eingeschränkte Rechte in Keycloak | vor dem Stichtag |
| Sollen am Stichtag alle laufenden Sitzungen beendet werden? Bei Identity Brokering bleiben Personen sonst noch eine Weile mit ihrer alten Sitzung angemeldet. | vor dem Stichtag |
| Generalprobe mit einer Kopie der Produktion, Datenbank-Backup und Rückweg mit dem Betrieb abstimmen | vor dem Stichtag |
| Skript robuster machen gegen Fehler beim Mailversand | vor dem Stichtag |
| Verhalten bei AD-Konten, die nicht zu den Regeln passen, im Testaufbau nachstellen | vor Phase 2 |
| Wie lange bleiben gesperrte Unbestätigte Benutzer erhalten? | nach dem Stichtag |
| Bestätigung der Architekturentscheidung „Verknüpfung über die Import-Funktion“ für User Federation | sobald die Variante feststeht |

---

## 10. Glossar

**AD (Active Directory):** Der zentrale Verzeichnisdienst der Firma, in dem die Konten aller Personen gepflegt werden.

**AD-Konto:** Das bereits vorhandene Firmenkonto einer Person im AD, eindeutig über ihre ITBC-Kennung.

**ADFS und Entra ID:** Anmeldedienste von Microsoft. Sie prüfen die Anmeldung gegen das AD und bestätigen sie anderen Anwendungen gegenüber. ADFS läuft im eigenen Rechenzentrum, Entra ID in der Microsoft-Cloud.

**Admin-API:** Die offizielle Verwaltungsschnittstelle von Keycloak, über die das Skript arbeitet.

**Besitznachweis:** Der Beleg, dass ein AD-Konto wirklich der Person hinter einem selbstregistrierten Benutzer gehört: passende ITBC-Kennung **und** bestätigte, passende Firmen-E-Mail. Die Kennung allein ist nie ein Besitznachweis.

**Einzelmodus:** Betriebsart des Skripts, mit der der Support nach geprüfter Identität genau einen Benutzer verknüpft, bei Bedarf zusammen mit der Korrektur von Kennung oder E-Mail.

**Firmen-E-Mail:** Die bestätigte E-Mail-Adresse der Firmendomain, mit der sich eine Person registriert hat. Sie muss der E-Mail im AD-Konto entsprechen. Nur der Support kann sie ändern.

**Identity Brokering:** Anbindungsvariante, bei der Keycloak die Anmeldung an ADFS oder Entra ID weitergibt und deren Bestätigung vertraut.

**Identity Provider:** Der Dienst, an den Keycloak beim Identity Brokering die Anmeldung weitergibt, hier ADFS oder Entra ID.

**ITBC-Kennung:** Die firmenweit eindeutige Kennung einer Person im Format `itbc` und 6 Ziffern, zum Beispiel `itbc123456`. Sie ist in Keycloak der Benutzername. Die Anwendungen referenzieren Benutzer über diese Kennung.

**Keycloak:** Die Software, über die sich alle Personen an der Anwendung anmelden.

**Klärfall:** Ein selbstregistrierter Benutzer, der nicht automatisch verknüpft werden darf, weil Kennung oder Firmen-E-Mail nicht zum AD-Konto passen. Er wird gesperrt, nicht gelöscht, und vom Support geklärt. Daten werden nie automatisch korrigiert.

**LDAP und LDAPS:** Das Protokoll, über das Programme das AD abfragen. LDAPS ist die verschlüsselte Form.

**Lokaler Benutzer:** Ein selbstregistrierter Benutzer, der nur in Keycloak existiert und sich mit seinem Keycloak-Passwort anmeldet.

**Mitarbeiterrolle:** Die Grundrolle, die jeder Benutzer automatisch bekommt (Standardrolle des Realms).

**Partial Import (Import-Funktion):** Eine Funktion von Keycloak, mit der man Benutzer als Datensatz einspielen kann. Wir nutzen sie bei User Federation, um einen bestehenden Benutzer mit gleicher interner ID an sein AD-Konto zu binden.

**Probelauf:** Betriebsart des Skripts, die alle Benutzer prüft, ohne etwas zu ändern. Ergebnis ist ein Bericht. Er läuft ab 14 Tage vor dem Stichtag und darf beliebig oft wiederholt werden.

**Realm:** Ein abgeschlossener Bereich in Keycloak mit eigenen Benutzern und Einstellungen. Die Anwendung hat einen eigenen Realm.

**Service-Konto:** Ein technisches Konto im AD, mit dem Keycloak und das Skript das AD lesen.

**Stichtag:** Der angekündigte Tag, an dem das Skript alle passenden Benutzer in einem Lauf verknüpft und die Anmeldung auf das AD umgestellt wird.

**Testaufbau:** Die Nachbildung von Keycloak, AD und Firmenanmeldung in Docker, in der beide Varianten erprobt sind (Ordner `lab/`).

**Token:** Die Bestätigung, die Keycloak der Anwendung nach erfolgreicher Anmeldung übergibt. Sie enthält unter anderem die ITBC-Kennung (`preferred_username`) und die Rollen.

**Unbestätigter Benutzer:** Ein selbstregistrierter Benutzer, der seine Firmen-E-Mail nie bestätigt hat. Er gilt als nicht vertrauenswürdig, wird nie automatisch verknüpft und ist kein Klärfall.

**User Federation:** Anbindungsvariante, bei der Keycloak direkt per LDAP auf das AD zugreift und dort das Passwort prüft.

**Verknüpfter Benutzer:** Ein Benutzer, der mit seinem AD-Konto verbunden ist und sich nur noch mit seinen AD-Anmeldedaten anmeldet.

**Verknüpfung:** Der einmalige Übergang vom Lokalen Benutzer zum Verknüpften Benutzer. Danach gilt das Keycloak-Passwort nicht mehr.
