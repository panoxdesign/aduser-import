#!/usr/bin/env python3
"""End-to-End-Durchlauf Phase 2 bis 4 für eine Variante, mit Prüfungen (PASS/FAIL).

Voraussetzung: frisches Lab (setup_lab.py + seed_lokale_benutzer.py).
Aufruf:  python3 scripts/e2e.py f     bzw.   python3 scripts/e2e.py b
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import browser as B
from kc import Keycloak

AD_PW, LOKAL_PW = "Ad-Passw0rd!", "Lokal-Passw0rd!"
SCRIPT = Path(__file__).with_name("verknuepfung.py")
kc = Keycloak("http://localhost:8080", username="admin", password="admin")
fails = 0


def check(name, ok, detail=""):
    global fails
    fails += 0 if ok else 1
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail and not ok else ""))


def user(realm, k):
    return kc.user_by_username(realm, k)


def snap(realm, k):
    u = user(realm, k)
    if not u:
        return None
    return {"id": u["id"], "enabled": u["enabled"],
            "rollen": sorted(r["name"] for r in kc.get(f"/realms/{realm}/users/{u['id']}/role-mappings/realm")),
            "gruppen": sorted(g["path"] for g in kc.get(f"/realms/{realm}/users/{u['id']}/groups"))}


def ad_login(realm, v, k, pw=AD_PW):
    # Variante B: ohne kc_idp_hint, d. h. so, wie der Browser-Flow nach dem Stichtag selbst weiterleitet
    return B.login(realm, k, pw) if v == "f" else B.login_idp(realm, k, pw, hint=False)


def skript_lauf(*args, umgebung: dict | None = None) -> tuple[int, str]:
    r = subprocess.run(["uv", "run", "-q", str(SCRIPT), *args], capture_output=True, text=True,
                       env={**os.environ, **(umgebung or {})})
    out = r.stdout + r.stderr
    print("    " + "\n    ".join(out.strip().splitlines()[-6:]))
    return r.returncode, out


def skript(*args, umgebung: dict | None = None) -> int:
    return skript_lauf(*args, umgebung=umgebung)[0]


def main(v: str) -> int:
    realm = f"app-{v}"
    print(f"== Variante {v.upper()} / Realm {realm}")
    vorher = {k: snap(realm, k) for k in ("itbc200001", "itbc200002", "itbc200007", "itbc123465", "itbc200004")}

    print("-- Phase 0/1: Registrierung und Selbstbedienung")
    b = B.register(realm, "itbc12345", "x.y@firma.example")
    check("Registrierung mit ungültiger ITBC-Kennung abgelehnt", any("itbc123456" in m for m in b.messages()))
    b = B.register(realm, "itbc777777", "x.y@gmail.com")
    check("Registrierung mit fremder E-Mail-Domain abgelehnt", any("Firmen-E-Mail" in m for m in b.messages()))
    b = B.register(realm, "itbc777777", "x.y@firma.example")
    check("Vor der E-Mail-Bestätigung kein Passwort und keine Anmeldung",
          not b.logged_in and not kc.get(f"/realms/{realm}/users/{user(realm, 'itbc777777')['id']}/credentials"))
    kc.delete(f"/realms/{realm}/users/{user(realm, 'itbc777777')['id']}")
    t = B.token(B.login(realm, "itbc200002", LOKAL_PW), realm)
    st, _ = B.account_update(realm, t, {"username": "itbc999999", "email": "david.klein@firma.example",
                                        "firstName": "David", "lastName": "Klein"})
    check("Benutzer kann seine ITBC-Kennung nicht ändern", st in (400, 403) and user(realm, "itbc200002") is not None)
    st, _ = B.account_update(realm, t, {"username": "itbc200002", "email": "d.klein@firma.example",
                                        "firstName": "David", "lastName": "Klein"})
    d = user(realm, "itbc200002")
    check("Benutzer kann seine Firmen-E-Mail nicht ändern",
          st in (400, 403) and d["email"] == "david.klein@firma.example" and d["emailVerified"], f"HTTP {st}, {d['email']}")
    d["email"] = "d.klein@firma.example"
    kc.put(f"/realms/{realm}/users/{d['id']}", d)
    d["email"] = "david.klein@firma.example"
    kc.put(f"/realms/{realm}/users/{d['id']}", d)
    b = B.Browser()
    B.login(realm, "itbc200002", LOKAL_PW, b)
    b.go(B.auth_url(realm) + "&kc_action=UPDATE_EMAIL")
    check("Kein E-Mail-Formular über kc_action=UPDATE_EMAIL", 'name="email"' not in b.page)
    b.go(B.auth_url(realm) + "&kc_action=UPDATE_PROFILE")
    check("Kein Profil-Formular über kc_action=UPDATE_PROFILE", 'name="email"' not in b.page)
    check("Support kann die Firmen-E-Mail ändern", user(realm, "itbc200002")["email"] == "david.klein@firma.example")
    for alt, neu in (("itbc300010", "itbc300011"), ("itbc300011", "itbc300010")):
        j = user(realm, alt)
        j["username"] = neu
        kc.put(f"/realms/{realm}/users/{j['id']}", j)
    check("Support kann vor dem Stichtag die Kennung in der Admin-Konsole ändern",
          user(realm, "itbc300010")["id"] == j["id"])

    print("-- Phase 2: AD angebunden, aber nicht aktiv")
    b = ad_login(realm, v, "itbc200006")
    check("Hanna (nur AD) kann sich vor dem Stichtag nicht anmelden", not b.logged_in)
    if v == "b":
        b = B.login_idp(realm, "itbc123465", AD_PW, hint=True)
        check("kc_idp_hint vor dem Stichtag führt nicht zum IdP (keine verfrühte Verknüpfung)",
              not b.logged_in and not b.url.startswith("http://localhost:8081"))
    check("Lokaler Benutzer David meldet sich noch lokal an", B.login(realm, "itbc200002", LOKAL_PW).logged_in)

    print("-- Phase 2: Sicherungen gegen fehlende AD-Rechte")
    rc, out = skript_lauf("probelauf", "--realm", realm, umgebung={"LDAP_TESTKENNUNG": "itbc999999"})
    check("Vorabprüfung bricht ab, wenn das Referenzkonto fehlt", rc == 1 and "Referenzkonto" in out, f"rc={rc}")
    rc, out = skript_lauf("probelauf", "--realm", realm, umgebung={"LDAP_USERS_DN": "CN=Builtin,DC=lab,DC=local"})
    check("Vorabprüfung bricht ab bei zu enger Suchbasis", rc == 1 and "nicht gefunden" in out, f"rc={rc}")
    rc, out = skript_lauf("probelauf", "--realm", realm, umgebung={"LDAP_TESTKENNUNG": "itbc200003"})
    check("Vorabprüfung bricht ab, wenn mail nicht lesbar ist (Emil als Referenz)",
          rc == 1 and "nicht lesbar: mail" in out, f"rc={rc}")
    B.clear_mails()
    rc, out = skript_lauf("probelauf", "--realm", realm, "--mails", umgebung={"PLAUSI_SCHWELLE": "0.2"})
    check("Plausibilitätswarnung im Probelauf, keine Klärfall-Mails",
          rc == 3 and "ACHTUNG Plausibilität" in out and not B.mails(), f"rc={rc}")
    rc, out = skript_lauf("stichtag", "--realm", realm, "--variante", v, "--ja", umgebung={"PLAUSI_SCHWELLE": "0.2"})
    check("Stichtag bricht bei Plausibilitätswarnung vor dem ersten Eingriff ab",
          rc == 3 and "ABBRUCH" in out and snap(realm, "itbc123465")["enabled"] and not B.mails()
          and snap(realm, "itbc200001") == vorher["itbc200001"], f"rc={rc}")
    rc, out = skript_lauf("probelauf", "--realm", realm)
    check("Probelauf mit Lab-Daten ohne Warnung (2 von 7 verdächtig, Schwelle 30 %)",
          rc == 0 and "Vorabprüfung AD" in out and "ACHTUNG" not in out, f"rc={rc}")

    print("-- Phase 3: Stichtag")
    B.clear_mails()
    rc = skript("stichtag", "--realm", realm, "--variante", v, "--ja")
    check("Skript Stichtag ohne Fehler", rc == 0, f"rc={rc}")
    r = kc.get(f"/realms/{realm}")
    check("Selbstregistrierung und Passwort vergessen abgeschaltet",
          not r["registrationAllowed"] and not r["resetPasswordAllowed"])
    empf = sorted(m["To"][0]["Address"] for m in B.mails())
    check("Klärfall-Mail an Anna, Emil, Frieda, Jonas (nicht an Gustav)", empf == sorted([
        "anna.schmidt@firma.example", "emil.braun@firma.example", "frieda.fischer@firma.example",
        "jonas.vogel@firma.example"]), str(empf))

    print("-- Phase 4: Anmeldungen nach dem Stichtag")
    for k, name in (("itbc200001", "Clara"), ("itbc200002", "David"), ("itbc200007", "Ida")):
        b = ad_login(realm, v, k)
        check(f"{name} meldet sich mit AD-Passwort an", b.logged_in, str(b.messages()))
        nach = snap(realm, k)
        check(f"{name}: gleiche ID, Rollen und Gruppen erhalten", nach == vorher[k], f"{vorher[k]} -> {nach}")
        u = user(realm, k)
        if v == "f":
            check(f"{name}: altes Keycloak-Passwort gilt nicht mehr", not B.login(realm, k, LOKAL_PW).logged_in)
        else:
            fi = kc.get(f"/realms/{realm}/users/{u['id']}/federated-identity")
            check(f"{name}: mit IdP verknüpft", [f["userName"] for f in fi] == [k], str(fi))
            check(f"{name}: kein Keycloak-Passwort mehr",
                  not [c for c in kc.get(f"/realms/{realm}/users/{u['id']}/credentials") if c["type"] == "password"])
    if v == "b":
        b = B.Browser()
        b.go(B.auth_url(realm))
        check("Browser-Flow leitet direkt zum IdP weiter", b.url.startswith("http://localhost:8081/"), b.url)

    if v == "f":
        b = B.login(realm, "itbc123465", LOKAL_PW)
        check("Anna (Klärfall) mit altem Passwort: Hinweis 'gesperrt' mit Support",
              any("gesperrt" in m and "Support" in m for m in b.messages()), str(b.messages()))
    for k, name in (("itbc123465", "Bernd (Kennung durch Anna belegt)"), ("itbc123456", "Anna mit echter Kennung"),
                    ("itbc300001", "Jonas mit echter Kennung"), ("itbc200003", "Emil (mail im AD leer)"),
                    ("itbc200004", "Frieda (mail abweichend)"), ("itbc200005", "Gustav (unbestätigt)")):
        b = ad_login(realm, v, k)
        check(f"{name}: kein Zugang, Hinweis mit Support", not b.logged_in and any("Support" in m for m in b.messages()),
              f"angemeldet={b.logged_in} {b.messages()}")
    check("Annas Daten unverändert (gleiche ID, deaktiviert)",
          snap(realm, "itbc123465") == dict(vorher["itbc123465"], enabled=False),
          f"{vorher['itbc123465']} -> {snap(realm, 'itbc123465')}")

    b = ad_login(realm, v, "itbc200006")
    h = snap(realm, "itbc200006")
    check("Hanna (nur AD) meldet sich an und bekommt die Mitarbeiterrolle",
          b.logged_in and h and "mitarbeiter" in kc_composite(realm, h["id"]), f"{b.messages()} {h}")

    print("-- Support: Klärfälle nach dem Stichtag")
    # Anna: Support korrigiert die Kennung itbc123465 -> itbc123456 (Einzelmodus mit Kennungswechsel)
    anna_vorher = snap(realm, "itbc123465")
    rc = skript("einzel", "--realm", realm, "--variante", v, "itbc123465", "--neue-kennung", "itbc123456",
                "--identitaet-geprueft")
    check("Einzelmodus Anna mit Kennungswechsel", rc == 0)
    b = ad_login(realm, v, "itbc123456")
    check("Anna meldet sich mit echter Kennung und AD-Passwort an", b.logged_in, str(b.messages()))
    anna_nach = snap(realm, "itbc123456") or {}
    check("Anna: Rollen und Gruppen übernommen",
          anna_nach.get("rollen") == anna_vorher["rollen"] and anna_nach.get("gruppen") == anna_vorher["gruppen"],
          f"{anna_vorher} -> {anna_nach}")
    print(f"    Annas ID {'unverändert' if anna_nach.get('id') == anna_vorher['id'] else 'neu (Kennungswechsel)'}")
    b = ad_login(realm, v, "itbc123465")
    check("Bernd kann sich jetzt anmelden (neues Konto mit Mitarbeiterrolle)",
          b.logged_in and "mitarbeiter" in kc_composite(realm, user(realm, "itbc123465")["id"]), str(b.messages()))

    # Jonas: Zahlendreher itbc300010 -> itbc300001
    rc = skript("einzel", "--realm", realm, "--variante", v, "itbc300010", "--neue-kennung", "itbc300001",
                "--identitaet-geprueft")
    check("Jonas nach Kennungswechsel angemeldet", rc == 0 and ad_login(realm, v, "itbc300001").logged_in)

    # Frieda: Support korrigiert die Firmen-E-Mail auf den AD-Wert
    rc = skript("einzel", "--realm", realm, "--variante", v, "itbc200004", "--neue-email", "frieda.f@firma.example",
                "--identitaet-geprueft")
    b = ad_login(realm, v, "itbc200004")
    check("Frieda nach Korrektur und Einzelmodus angemeldet, gleiche ID", rc == 0 and b.logged_in
          and user(realm, "itbc200004")["id"] == vorher["itbc200004"]["id"], str(b.messages()))

    # Gustav (unbestätigt): Support prüft die Identität und verknüpft
    rc = skript("einzel", "--realm", realm, "--variante", v, "itbc200005", "--identitaet-geprueft")
    check("Gustav nach Einzelmodus angemeldet", rc == 0 and ad_login(realm, v, "itbc200005").logged_in)

    # Emil: mail im AD leer -> Einzelmodus muss ablehnen, bis das AD-Team nachpflegt
    rc = skript("einzel", "--realm", realm, "--variante", v, "itbc200003", "--identitaet-geprueft")
    check("Einzelmodus lehnt Emil ab, solange mail im AD fehlt", rc == 1)

    print(f"== Variante {v.upper()}: {'alles PASS' if not fails else f'{fails} FAIL'}")
    return 1 if fails else 0


def kc_composite(realm, uid):
    return [r["name"] for r in kc.get(f"/realms/{realm}/users/{uid}/role-mappings/realm/composite")]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
