---
status: proposed
---

# Variante F: Verknüpfung per Partial Import mit gleicher Benutzer-ID

Wird das AD per LDAP User Federation angebunden, verknüpft das Skript einen Lokalen Benutzer, indem es ihn über `POST /admin/realms/{realm}/partialImport` mit `ifResourceExists=OVERWRITE` neu schreibt. Dabei bleibt die ID gleich, gesetzt werden `federationLink`, `LDAP_ID` (objectGUID) und `LDAP_ENTRY_DN`, Rollen und Gruppen werden übernommen. Über die normale Admin-API geht es nicht: `LDAP_ID` und `LDAP_ENTRY_DN` sind dort fest schreibgeschützt. Ein Benutzer mit `federationLink`, aber ohne passende `LDAP_ID`, wird von Keycloak bei aktivem Provider gelöscht und neu importiert (Lab-Befund B2 in [lab-ergebnisse.md](../lab-ergebnisse.md)). Der Partial Import kommt ohne Keycloak-Eigenentwicklung aus und erhält ID, Rollen und Gruppen. Er ist damit besser als die bisher geplante Ausweichlösung (löschen, neu importieren, Rollen wiederherstellen).

## Considered Options

- **Admin-API (`PUT /users/{id}`) mit `federationLink` und `LDAP_ID`**: geht nicht (Attribute schreibgeschützt), und ein halber Zustand ist gefährlich (Löschen und Neuimport durch Keycloak).
- **Löschen und durch Keycloak aus dem AD importieren lassen, Rollen und Gruppen wiederherstellen** (bisherige Ausweichlösung): funktioniert, aber die ID ändert sich, und es gibt einen Moment, in dem der Benutzer fehlt. Diese Lösung wird nur noch beim **Kennungswechsel nach dem Stichtag** verwendet. Dort lehnt Keycloak jeden anderen Weg ab (HTTP 409), und die ID ist ohnehin zweitrangig, weil die Anwendungen über die Kennung referenzieren und bei einem Kennungswechsel informiert werden.
- **Direkter Eingriff in die Keycloak-Datenbank**: verworfen, weil nicht unterstützt und riskant bei Updates.
- **Eigenes Keycloak-SPI**: verworfen, weil es dem Ziel „ohne Eigenentwicklung“ widerspricht.

## Consequences

- Technisch wird der Benutzer gelöscht und mit gleicher ID neu angelegt. Sitzungen, Consents und weitere Credentials (z. B. OTP) gehen verloren. Das Skript verweigert die Verknüpfung, wenn ein Benutzer weitere Credentials oder IdP-Links hat, und prüft danach ID, Rollen, Gruppen und das Fehlen des lokalen Passworts.
- Das Verhalten hängt an Keycloak-Interna (Partial Import, Attributnamen des LDAP-Providers). Nach jedem Keycloak-Update muss das Lab (`lab/lab.sh test`) erneut laufen.
- Das Skript braucht Lesezugriff auf das AD (LDAPS), um objectGUID und DN zu ermitteln.
