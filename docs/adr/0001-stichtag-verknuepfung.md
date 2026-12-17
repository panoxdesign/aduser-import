---
status: accepted
---

# Verknüpfung aller Lokalen Benutzer an einem Stichtag statt geführt

Lokale Benutzer werden nicht einzeln durch einen geführten Dialog nach dem Login verknüpft, sondern alle gemeinsam an einem angekündigten Stichtag per Skript. Als Besitznachweis vor dem Stichtag gelten ITBC-Kennung **und** bestätigte Firmen-E-Mail, die beide zum AD-Konto passen müssen; der erste Login nach dem Stichtag ist nur noch mit dem AD-Passwort möglich und bestätigt den Besitz endgültig. Wir haben uns dafür entschieden, weil es ohne Keycloak-Eigenentwicklung auskommt, keine Nachzügler hinterlässt, die sich nie anmelden, und weil die Benutzer vorab per Mail und in der Anwendung informiert werden.

## Considered Options

- **Geführte Verknüpfung** (Hinweis nach Login, Eingabe des AD-Passworts, dann Verknüpfung): stärkerer Besitznachweis im Moment der Verknüpfung, braucht aber eine eigene Required Action (Java-SPI) und am Ende trotzdem einen Stichtag für alle, die sich nie anmelden.
- **Verknüpfung nur über den Benutzernamen**: verworfen, weil ein Tippfehler bei der ITBC-Kennung das Konto (inkl. Daten in den Anwendungen) einer fremden Person zuordnen würde.

## Consequences

- Passen ITBC-Kennung oder Firmen-E-Mail nicht zum AD-Konto, wird der Benutzer ein Klärfall: deaktiviert, nicht gelöscht, nie automatisch umbenannt. Der Support klärt ihn manuell und verknüpft ihn mit demselben Skript im Einzelmodus.
- Die Entscheidung gilt für beide Anbindungsvarianten (LDAP User Federation und Identity Brokering über ADFS/Entra ID).
