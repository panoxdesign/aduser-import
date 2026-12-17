#!/usr/bin/env python3
"""Registriert die Testpersonen als Lokale Benutzer (über das echte Registrierungsformular) in app-f und app-b.

AD-Konten: siehe samba/seed-ad.sh. Erwartung je Person steht in PERSONEN.
Aufruf:  python3 scripts/seed_lokale_benutzer.py
"""

from __future__ import annotations

import browser as B
from kc import Keycloak

LOKAL_PW = "Lokal-Passw0rd!"

# (Kennung bei der Registrierung, Firmen-E-Mail, Vorname, Nachname, bestätigt?, Erwartung)
PERSONEN = [
    ("itbc123465", "anna.schmidt@firma.example", "Anna", "Schmidt", True,
     "Klärfall: hat sich mit Bernds Kennung registriert (echte Kennung itbc123456)"),
    ("itbc200001", "clara.wolf@firma.example", "Clara", "Wolf", True,
     "verknüpfbar; hat Zusatzrolle bearbeiter und Gruppe team-nord"),
    ("itbc200002", "david.klein@firma.example", "David", "Klein", True, "verknüpfbar"),
    ("itbc200003", "emil.braun@firma.example", "Emil", "Braun", True, "Klärfall: mail im AD leer"),
    ("itbc200004", "frieda.fischer@firma.example", "Frieda", "Fischer", True,
     "Klärfall: AD hat frieda.f@firma.example"),
    ("itbc200005", "gustav.lang@firma.example", "Gustav", "Lang", False, "unbestätigt"),
    ("itbc200007", "ida.berg@firma.example", "Ida", "Berg", True,
     "verknüpfbar; AD-mail in anderer Groß-/Kleinschreibung"),
    ("itbc300010", "jonas.vogel@firma.example", "Jonas", "Vogel", True,
     "Klärfall: Zahlendreher, Kennung existiert im AD nicht (echte Kennung itbc300001)"),
]


def main() -> None:
    kc = Keycloak("http://localhost:8080", username="admin", password="admin")
    B.clear_mails()
    for realm in ("app-f", "app-b"):
        for kennung, mail, vn, nn, bestaetigt, erwartung in PERSONEN:
            if kc.user_by_username(realm, kennung):
                print(f"{realm} {kennung}: vorhanden")
                continue
            if bestaetigt:
                b = B.register_and_confirm(realm, kennung, mail, LOKAL_PW, vn, nn)
                assert b.logged_in, (kennung, b.messages())
            else:
                B.register(realm, kennung, mail, vn, nn)
            print(f"{realm} {kennung}: registriert ({erwartung})")

        clara = kc.user_by_username(realm, "itbc200001")
        kc.post(f"/realms/{realm}/users/{clara['id']}/role-mappings/realm",
                [kc.get(f"/realms/{realm}/roles/bearbeiter")])
        group = kc.get(f"/realms/{realm}/groups", search="team-nord")[0]
        kc.put(f"/realms/{realm}/users/{clara['id']}/groups/{group['id']}", {})
        print(f"{realm} itbc200001: Rolle bearbeiter und Gruppe team-nord zugewiesen")


if __name__ == "__main__":
    main()
