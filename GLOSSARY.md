# Keycloak–AD-Verknüpfung

Benutzer registrieren sich vorab selbst in einem eigenen Keycloak-Realm. Später wird jeder dieser Benutzer mit seinem bereits vorhandenen Firmen-AD-Konto verknüpft und meldet sich ab dann nur noch mit den AD-Anmeldedaten an.

## Language

**ITBC-Kennung**:
Die firmenweit eindeutige Kennung einer Person im Format `itbc` + 6 Ziffern (z. B. `itbc123456`). Anwendungen referenzieren Benutzer über diese Kennung.
_Avoid_: ITPC, User-ID, Personalnummer

**AD-Konto**:
Das bereits existierende Firmenkonto einer Person im Active Directory, identifiziert durch ihre ITBC-Kennung.
_Avoid_: AD-User, LDAP-User

**Lokaler Benutzer**:
Ein selbstregistrierter Benutzer, der nur im Keycloak-Realm existiert und sich mit seinem Keycloak-Passwort anmeldet.
_Avoid_: Keycloak-User, Registrierter User

**Verknüpfter Benutzer**:
Ein Benutzer, der mit seinem AD-Konto verbunden ist und sich ausschließlich mit dem AD-Passwort anmeldet.
_Avoid_: AD-User, Föderierter User, umgewandelter User

**Verknüpfung**:
Der einmalige Übergang eines Lokalen Benutzers zum Verknüpften Benutzer. Danach gilt das Keycloak-Passwort nicht mehr.
_Avoid_: Umwandlung, Migration, Konvertierung

**Firmen-E-Mail**:
Die bestätigte E-Mail-Adresse der Firmendomain, mit der sich ein Lokaler Benutzer registriert hat. Sie muss der im AD-Konto hinterlegten Adresse entsprechen. Nur der Support kann sie ändern.
_Avoid_: Mailadresse, Kontakt-E-Mail

**Besitznachweis**:
Der Beleg, dass ein AD-Konto wirklich der Person hinter einem Lokalen Benutzer gehört. Ein eingetippter Benutzername allein ist nie ein Besitznachweis.
_Avoid_: Verifizierung, Abgleich

**Klärfall**:
Ein Lokaler Benutzer, der nicht automatisch verknüpft werden darf, weil ITBC-Kennung oder Firmen-E-Mail nicht zum AD-Konto passen. Er wird ausschließlich manuell durch den Support geklärt; Benutzer werden nie automatisch umbenannt.
_Avoid_: Fehlerfall, Konflikt

**Unbestätigter Benutzer**:
Ein Lokaler Benutzer, der seine Firmen-E-Mail nie bestätigt hat. Er gilt als nicht vertrauenswürdig, wird nie verknüpft und ist kein Klärfall.
_Avoid_: Unverifizierter User, Karteileiche

**Stichtag**:
Der angekündigte Tag, an dem alle passenden Lokalen Benutzer in einem Skriptlauf verknüpft werden und die Anmeldung auf das AD umgestellt wird.
_Avoid_: Umstellungstag, Go-live (das ist der Start der Anwendung)

**Probelauf**:
Die Prüfung aller Lokalen Benutzer auf Besitznachweis ohne Änderungen. Ergebnis ist ein Bericht mit verknüpfbar, Klärfall oder unbestätigt. Er läuft ab 14 Tage vor dem Stichtag und darf beliebig oft wiederholt werden.
_Avoid_: Testlauf, Dry Run

**Einzelmodus**:
Die Verknüpfung genau eines Benutzers durch den Support nach geprüfter Identität, bei Bedarf zusammen mit der Korrektur von ITBC-Kennung oder Firmen-E-Mail.
_Avoid_: Nachverknüpfung, manuelle Migration
