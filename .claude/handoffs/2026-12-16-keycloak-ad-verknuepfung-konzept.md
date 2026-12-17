# Session-Handoff: Konzept Verknüpfung selbstregistrierter Keycloak-Benutzer mit dem AD

**Datum:** 2026-12-16 **Projekt:** /Users/patrick/projekte/claude-projects/keycloak-ad **Session-Dauer:** ~1–2 Stunden

## Aktueller Stand

**Aufgabe:** Fachlichen und technischen Ablauf erarbeiten und erproben, mit dem selbstregistrierte Keycloak-Benutzer später mit ihren bestehenden AD-Konten verknüpft werden.
**Phase:** Planung abgeschlossen, als Nächstes folgt die Erprobung im Lab.
**Fortschritt:** Konzept fertig und mit dem Nutzer abgestimmt. Das Lab ist noch nicht begonnen. Im Projektordner gibt es noch keinen Code, und er ist kein Git-Repo.

## Was wir gemacht haben

Wir haben das Vorhaben in einer Grilling-Session (Fragen Q1 bis Q23) vollständig durchgesprochen. Dabei hat sich gezeigt, dass nichts „umgewandelt“ wird, sondern Lokale Benutzer mit **bereits existierenden** AD-Konten **verknüpft** werden. Das Kernproblem ist der **Besitznachweis**, also der Beleg, dass das AD-Konto wirklich zur Person gehört. Ablauf, Glossar und ein ADR sind dokumentiert.

## Getroffene Entscheidungen

- **Besitznachweis = ITBC-Kennung + bestätigte Firmen-E-Mail (= AD-Attribut `mail`) + erster AD-Login.** Ein Tippfehler in der Kennung (Zahlendreher) darf nie dazu führen, dass jemand das Konto einer fremden Person bekommt.
- **Verknüpfung aller Benutzer an einem Stichtag per Skript, nicht geführt nach dem Login** (ADR 0001). Das kommt ohne Keycloak-SPI aus, und es bleiben keine Nachzügler übrig, die sich nie anmelden. Vertretbar, weil die Benutzer 14 Tage vorher per Mail **und** in der Anwendung informiert werden.
- **Probelauf 14 Tage vor dem Stichtag:** Erkannte Klärfälle bekommen sofort eine Mail, damit möglichst viele Fälle vor dem Stichtag gelöst sind.
- **Abweichungen werden nie automatisch korrigiert, sie sind immer ein Klärfall.** Die Anwendungen referenzieren Benutzer über die ITBC-Kennung, eine automatische Umbenennung würde dort Daten falsch zuordnen.
- **Klärfälle werden deaktiviert, nicht gelöscht.** Nach Prüfung der Identität korrigiert der Support die Daten und verknüpft den Benutzer per Skript im Einzelmodus. Ändert sich die ITBC-Kennung, müssen die Anwendungsverantwortlichen informiert werden.
- **Der bestehende Keycloak-Benutzer wird verknüpft, nicht neu angelegt.** Rollen und Gruppen müssen erhalten bleiben. `sub` ist egal. Die Ausweichlösung wäre: löschen, aus dem AD neu importieren und Rollen wiederherstellen.
- **Ab Go-live erzwingen:** Benutzername nach `^itbc[0-9]{6}$` und Firmen-E-Mail-Domain (beides per User Profile), dazu Verify Email. Benutzername für Benutzer schreibgeschützt, E-Mail-Änderung nur innerhalb der Domain und mit erneuter Bestätigung. Sonst ließe sich der Besitznachweis aushebeln.
- **Am Stichtag:** Selbstregistrierung und „Passwort vergessen“ werden abgeschaltet. Danach gilt nur noch das AD-Passwort, die Keycloak-Passwörter werden gelöscht.
- **Unbestätigte Benutzer** (E-Mail nie bestätigt) sind kein Klärfall. Am Stichtag werden sie ohne Mail deaktiviert, nicht gelöscht, damit sie zur Übersicht erhalten bleiben. Ihr Passwort wird gelöscht.
- **Rollen:** Die Mitarbeiterrolle ist die Default-Rolle des Realms und wird automatisch vergeben, auch für Benutzer, die aus dem AD bzw. IdP kommen. Weitere Rollen werden wie bisher manuell nachgetragen.
- **Zugang nach dem Stichtag:** Jedes gültige AD-Konto darf sich anmelden. Die AD-Pflege und die Zugangssteuerung übernimmt ein anderes Team, das ist nicht unser Scope.
- **Keycloak schreibt nie ins Firmen-AD:** Bei LDAP wird der Edit Mode READ_ONLY verwendet.
- **Klärfall-Kommunikation:** Eine Mail beim Probelauf, eine weitere am Stichtag, und auf der Login-Seite ein Kontakt-Hinweis statt technischer Fehlermeldungen (eigene Message-Properties im Theme). Der häufigste Klärfall wird eine **bereits belegte ITBC-Kennung** sein, nicht eine bereits vergebene E-Mail.

## Code-Änderungen

**Geänderte bzw. neue Dateien** (bisher nur Dokumentation, kein Code):

- `GLOSSARY.md`: Fachbegriffe ITBC-Kennung, AD-Konto, Lokaler Benutzer, Verknüpfter Benutzer, Verknüpfung, Firmen-E-Mail, Besitznachweis, Klärfall und Unbestätigter Benutzer, jeweils mit Begriffen, die man vermeiden soll („Umwandlung“, „ITPC“, „AD-User“ …).
- `docs/ablauf-verknuepfung.md`: **Das Hauptdokument.** Es enthält Problem, Zielzustand, Entscheidungen E1 bis E6, die Phasen 0 bis 4, Sonderfälle (Beispiele Anna und Bernd), den Support-Prozess, den technischen Ablauf je Variante mit Lab-Prüfpunkten und die offenen Punkte.
- `docs/adr/0001-stichtag-verknuepfung.md`: ADR zur Stichtags-Verknüpfung inkl. Besitznachweis und verworfenen Alternativen.

## Offene Fragen

- [ ] **Wie wird das AD angebunden:** per LDAP (User Federation, Variante F) oder über ADFS/Entra ID (Identity Brokering, Variante B)? Wichtig dafür: Ist LDAPS erreichbar, gibt es ein Service-Konto? Der Nutzer klärt das noch. Deshalb werden **beide Varianten** vorbereitet und erprobt.
- [ ] Ist `mail` im AD für alle gepflegt und identisch mit der Firmen-E-Mail? Der Nutzer geht davon aus, kann es aber nicht garantieren. Der Probelauf soll es zeigen.
- [ ] Konkreter Stichtag und Text der Ankündigung.
- [ ] Gibt es die Keycloak-Version 26.8.3 wirklich als Image? Das wurde nicht geprüft, beim Lab-Aufbau verifizieren.

## Blocker / Probleme

- Keine. Die offene Frage nach der Anbindungsvariante blockiert das Lab nicht, denn dort werden beide Varianten gebaut.

## Kontext zum Merken

- Keycloak 26.8.3, **eigener Realm** nur für diese Anwendung. Heute ist noch **keine** User Federation eingerichtet.
- Die Anwendung geht live, bevor das AD angebunden ist. Deshalb gibt es die Selbstregistrierung als Übergangslösung.
- Die Anwendungen identifizieren Benutzer **ausschließlich über die ITBC-Kennung** (Benutzername), nicht über die Keycloak-ID.
- Bekanntes Keycloak-Verhalten (im Lab bestätigen): Bei aktiver LDAP-Federation gewinnt ein **lokaler** Benutzer mit gleichem Benutzernamen. Keycloak prüft dann das lokale Passwort und verknüpft nicht automatisch. Deshalb verknüpft ein Skript (Federation-Link bzw. LDAP-ID setzen, Passwort-Credential löschen).
- Bei Brokering ist die Verknüpfung über den „First Broker Login“-Flow eingebaut. Am Stichtag soll der Browser-Flow direkt zum IdP weiterleiten.
- Ein deaktivierter Benutzer (Klärfall oder unbestätigt) blockiert seine ITBC-Kennung. Die echte Person sieht dann „Konto deaktiviert“ mit Kontakt-Hinweis und wendet sich an den Support.
- Nutzer-Präferenzen: Kommunikation auf Deutsch. Der Nutzer will den „einfachsten und unkompliziertesten“ Weg, ohne Eigenentwicklung, wo es geht. Erst dokumentieren, dann bauen.
- Arbeitsweise: Skills `grilling` und `domain-modeling` (mattpocock). Begriffe aus `GLOSSARY.md` konsequent verwenden.

## Nächste Schritte

1. [ ] `docs/ablauf-verknuepfung.md` lesen, vor allem Abschnitt 5 (Sonderfälle bzw. Testfälle) und Abschnitt 7 (technischer Ablauf und Prüfpunkte).
2. [ ] Lab in Docker Compose im Projektordner aufbauen: Keycloak 26.8.3 und Samba AD DC als AD-Ersatz (LDAPS), für Variante B zusätzlich ein zweiter Keycloak als simulierter ADFS bzw. Entra-ID-IdP.
3. [ ] Realm-Konfiguration als Import bzw. Skript anlegen: Selbstregistrierung, Verify Email, User-Profile-Validatoren (Regex und Domain), Benutzername schreibgeschützt, Mitarbeiterrolle als Default-Rolle.
4. [ ] Testdaten erzeugen: passende Benutzer, Zahlendreher auf eine nicht existierende Kennung, belegte Kennung (Anna/Bernd), abweichende oder leere `mail` im AD, unbestätigte E-Mail, Benutzer mit Zusatzrolle und Gruppe.
5. [ ] Skript (Admin REST API) für die Modi **Probelauf**, **Stichtag** und **Einzelmodus** schreiben.
6. [ ] Prüfpunkte beantworten:
   - Variante F: Lässt sich ein bestehender Benutzer verknüpfen, ohne ihn neu zu importieren, und bleiben Rollen und Gruppen dabei erhalten?
   - Variante B: Wie verhält sich der First Broker Login, wenn ITBC-Kennung und E-Mail abweichen? Lässt sich eine verfrühte Verknüpfung vor dem Stichtag verhindern?
   - Bekommen neue AD- bzw. IdP-Benutzer die Default-Rolle?
   - Zeigen die Login-Meldungen den Kontakt-Hinweis?
7. [ ] Ergebnisse in `docs/ablauf-verknuepfung.md` nachtragen. Ein neues ADR nur, wenn eine Ausweichlösung nötig wird, z. B. Neuimport statt Verknüpfung.

## Beim Wiedereinstieg zu prüfende Dateien

- `docs/ablauf-verknuepfung.md`: vollständiger fachlicher und technischer Ablauf, maßgebliche Quelle.
- `GLOSSARY.md`: verbindliche Begriffe.
- `docs/adr/0001-stichtag-verknuepfung.md`: warum Stichtag statt geführter Verknüpfung.
