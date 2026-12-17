#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["ldap3>=2.9"]
# ///
"""Verknüpfung selbstregistrierter Lokaler Benutzer mit ihren AD-Konten (siehe docs/ablauf-verknuepfung.md).

Modi
  probelauf   Prüft alle Lokalen Benutzer und gibt einen Bericht aus. Ändert nichts.
              Mit --mails bekommt jeder Klärfall die Klärfall-Mail.
  stichtag    Schaltet Selbstregistrierung und "Passwort vergessen" ab, deaktiviert Klärfälle (mit Mail) und
              Unbestätigte Benutzer, verknüpft alle passenden Benutzer und aktiviert danach die AD-Anbindung.
  einzel      Verknüpft genau einen Benutzer, nachdem der Support die Identität geprüft und die Daten
              korrigiert hat (nach dem Stichtag).

Varianten
  f  LDAP User Federation: Das Skript verknüpft den bestehenden Benutzer (gleiche ID, Rollen, Gruppen).
  b  Identity Brokering: Das Skript bereitet vor; die Verknüpfung entsteht beim ersten IdP-Login.

Beispiele (Lab)
  uv run scripts/verknuepfung.py probelauf --realm app-f
  uv run scripts/verknuepfung.py stichtag  --realm app-f --variante f --ja
  uv run scripts/verknuepfung.py einzel    --realm app-f --variante f itbc123456 --identitaet-geprueft

Konfiguration über Umgebungsvariablen (Standardwerte passen zum Lab):
  KC_URL, KC_ADMIN_USER, KC_ADMIN_PASSWORD | KC_CLIENT_ID + KC_CLIENT_SECRET (Service-Account)
  LDAP_URL, LDAP_BIND_DN, LDAP_BIND_PASSWORD, LDAP_USERS_DN, LDAP_CA_FILE, LDAP_TLS_NAME
  SMTP_HOST, SMTP_PORT, MAIL_FROM, SUPPORT_HINWEIS
  KC_LDAP_PROVIDER (Name des LDAP-Providers, Variante f), KC_IDP_ALIAS (Variante b)
  LDAP_TESTKENNUNG  Referenzkonto für die Vorabprüfung (muss im AD existieren und eine mail haben)
  PLAUSI_SCHWELLE   Anteil verdächtiger Klärfälle, ab dem gewarnt wird (Standard 0.3)

Sicherungen gegen falsche Ergebnisse durch fehlende AD-Rechte
  Vorabprüfung      Vor jedem Lauf wird LDAP_TESTKENNUNG gelesen. Fehlt das Konto oder eines der Attribute
                    (sAMAccountName, mail, objectGUID, userAccountControl), bricht das Skript ab.
  Plausibilität     Sind mehr als PLAUSI_SCHWELLE der geprüften Benutzer Klärfälle, weil das AD-Konto fehlt
                    oder keine mail hat, warnt das Skript. probelauf versendet dann keine Mails, stichtag bricht
                    vor dem ersten Eingriff an Benutzern ab. Übergehen mit --trotz-warnung.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import smtplib
import ssl
import sys
import time
from dataclasses import dataclass, field
from email.message import EmailMessage
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kc import Keycloak, KeycloakError  # noqa: E402

from ldap3 import Connection, Server, Tls  # noqa: E402
from ldap3.core.exceptions import LDAPException  # noqa: E402
from ldap3.utils.conv import escape_filter_chars  # noqa: E402

LAB_DIR = Path(__file__).resolve().parent.parent
ENV = {
    "KC_URL": "http://localhost:8080",
    "KC_ADMIN_USER": "admin",
    "KC_ADMIN_PASSWORD": "admin",
    "KC_CLIENT_ID": "",
    "KC_CLIENT_SECRET": "",
    "LDAP_URL": "ldaps://localhost:636",
    "LDAP_BIND_DN": "svc-keycloak@lab.local",
    "LDAP_BIND_PASSWORD": "Svc-Passw0rd!",
    "LDAP_USERS_DN": "CN=Users,DC=lab,DC=local",
    "LDAP_CA_FILE": str(LAB_DIR / "certs" / "lab-ca.pem"),
    "LDAP_TLS_NAME": "dc1.lab.local",
    "SMTP_HOST": "localhost",
    "SMTP_PORT": "1025",
    "MAIL_FROM": "noreply@firma.example",
    "SUPPORT_HINWEIS": "https://support.firma.example oder Tel. 0800 123456",
    "KC_LDAP_PROVIDER": "firmen-ad",
    "KC_IDP_ALIAS": "ad",
    "LDAP_TESTKENNUNG": "itbc200002",
    "PLAUSI_SCHWELLE": "0.3",
}


def env(name: str) -> str:
    return os.environ.get(name, ENV[name])


# Ergebnis je Benutzer
VERKNUEPFBAR, KLAERFALL, UNBESTAETIGT, VERKNUEPFT = "verknuepfbar", "klaerfall", "unbestaetigt", "verknuepft"
STATUS_ATTR, GRUND_ATTR = "verknuepfungStatus", "verknuepfungGrund"
GRUND_KEIN_KONTO = "Kein AD-Konto zu dieser ITBC-Kennung"
GRUND_KEINE_MAIL = "Im AD-Konto ist keine E-Mail hinterlegt"
AD_ATTRIBUTE = ["sAMAccountName", "mail", "objectGUID", "userAccountControl"]


@dataclass
class AdKonto:
    kennung: str
    mail: str | None
    guid: str
    dn: str
    deaktiviert: bool


@dataclass
class Pruefung:
    user: dict
    ergebnis: str
    grund: str = ""
    ad: AdKonto | None = None
    hinweise: list[str] = field(default_factory=list)

    @property
    def kennung(self) -> str:
        return self.user["username"]


# --- AD (nur lesend) -------------------------------------------------------------------------
class Ad:
    def __init__(self):
        url = env("LDAP_URL")
        tls = Tls(validate=ssl.CERT_REQUIRED, ca_certs_file=env("LDAP_CA_FILE"),
                  valid_names=[env("LDAP_TLS_NAME")] if env("LDAP_TLS_NAME") else None)
        server = Server(url, use_ssl=url.startswith("ldaps://"), tls=tls, connect_timeout=10)
        try:
            self.conn = Connection(server, env("LDAP_BIND_DN"), env("LDAP_BIND_PASSWORD"), auto_bind=True,
                                   read_only=True, raise_exceptions=True)
        except LDAPException as e:
            raise SystemExit(f"AD nicht erreichbar oder Anmeldung abgelehnt ({type(e).__name__}: {e}).\n"
                             f"Prüfen: Netzwerkfreigabe für {url} von diesem Rechner, LDAP_BIND_DN/LDAP_BIND_PASSWORD "
                             "(Konto gesperrt, Passwort abgelaufen, Anmeldung nur von bestimmten Rechnern?), "
                             "LDAP_CA_FILE und LDAP_TLS_NAME.")
        self.base = env("LDAP_USERS_DN")

    def _eintraege(self, flt: str):
        self.conn.search(self.base, f"(&(objectCategory=person)(objectClass=user){flt})", attributes=AD_ATTRIBUTE)
        return self.conn.entries

    def _suche(self, flt: str) -> list[AdKonto]:
        out = []
        for e in self._eintraege(flt):
            mail = e.mail.value if e.mail.value else None
            uac = int(e.userAccountControl.value or 0)
            guid = str(e.objectGUID.value).strip("{}").lower() if e.objectGUID.value else ""
            out.append(AdKonto(kennung=str(e.sAMAccountName.value).lower(), mail=mail, guid=guid, dn=e.entry_dn,
                               deaktiviert=bool(uac & 0x2)))
        return out

    def vorabpruefung(self) -> None:
        """Liest das Referenzkonto und bricht ab, wenn Suchbasis oder Leserechte nicht stimmen.

        Fehlende Rechte erzeugen im AD keinen Fehler: Konten fehlen oder Attribute kommen leer zurück. Ohne diese
        Prüfung sähe das wie lauter Klärfälle aus.
        """
        k = env("LDAP_TESTKENNUNG")
        if not k:
            raise SystemExit("LDAP_TESTKENNUNG fehlt: ein AD-Konto mit gepflegter mail, das das Skript zur "
                             "Vorabprüfung liest.")
        try:
            treffer = self._eintraege(f"(sAMAccountName={escape_filter_chars(k)})")
        except LDAPException as e:
            raise SystemExit(f"Vorabprüfung: Suche unter {self.base} fehlgeschlagen ({type(e).__name__}: {e}). "
                             "LDAP_USERS_DN prüfen.")
        if not treffer:
            raise SystemExit(f"Vorabprüfung: Referenzkonto {k} unter {self.base} nicht gefunden. "
                             "LDAP_USERS_DN und die Leserechte des Service-Kontos prüfen.")
        fehlend = [a for a in AD_ATTRIBUTE if not treffer[0][a].value]
        if fehlend:
            raise SystemExit(f"Vorabprüfung: Am Referenzkonto {k} sind nicht lesbar: {', '.join(fehlend)}. "
                             "Leserechte des Service-Kontos prüfen (das Referenzkonto muss eine mail haben).")
        print(f"Vorabprüfung AD: Referenzkonto {k} vollständig gelesen.")

    def konto(self, kennung: str) -> AdKonto | None:
        hits = self._suche(f"(sAMAccountName={escape_filter_chars(kennung)})")
        return hits[0] if hits else None

    def konten_mit_mail(self, mail: str) -> list[AdKonto]:
        return self._suche(f"(mail={escape_filter_chars(mail)})")


# --- Prüfung (Besitznachweis vor dem Stichtag) ------------------------------------------------
def gleiche_mail(a: str | None, b: str | None) -> bool:
    # E-Mail-Adressen werden ohne Rücksicht auf Groß-/Kleinschreibung verglichen; sonst keine Korrektur (E3)
    return bool(a and b and a.strip().lower() == b.strip().lower())


def ist_verknuepft(kc: Keycloak, realm: str, user: dict, variante: str) -> bool:
    if variante == "f":
        return bool(user.get("federationLink"))
    return any(f["identityProvider"] == env("KC_IDP_ALIAS")
               for f in kc.get(f"/realms/{realm}/users/{user['id']}/federated-identity"))


def pruefe(kc: Keycloak, realm: str, ad: Ad, user: dict, variante: str) -> Pruefung:
    if ist_verknuepft(kc, realm, user, variante):
        return Pruefung(user, VERKNUEPFT, "bereits verknüpft")
    if not user.get("emailVerified"):
        return Pruefung(user, UNBESTAETIGT, "Firmen-E-Mail nie bestätigt")
    konto = ad.konto(user["username"])
    if konto is None:
        return Pruefung(user, KLAERFALL, GRUND_KEIN_KONTO)
    if konto.deaktiviert:
        return Pruefung(user, KLAERFALL, "AD-Konto ist im AD deaktiviert", konto)
    if not konto.mail:
        return Pruefung(user, KLAERFALL, GRUND_KEINE_MAIL, konto)
    if not gleiche_mail(konto.mail, user.get("email")):
        return Pruefung(user, KLAERFALL, "Firmen-E-Mail passt nicht zum AD-Konto", konto)
    andere = [k.kennung for k in ad.konten_mit_mail(konto.mail) if k.kennung != konto.kennung]
    if andere:
        return Pruefung(user, KLAERFALL, "Firmen-E-Mail ist im AD auch anderen Konten zugeordnet", konto)
    return Pruefung(user, VERKNUEPFBAR, "ITBC-Kennung und Firmen-E-Mail passen zum AD-Konto", konto)


def lokale_benutzer(kc: Keycloak, realm: str):
    for u in kc.all_users(realm):
        if u["username"].startswith("service-account-"):
            continue
        yield u


def probelauf(kc: Keycloak, realm: str, ad: Ad, variante: str) -> list[Pruefung]:
    return [pruefe(kc, realm, ad, u, variante) for u in lokale_benutzer(kc, realm)]


def plausibel(ergebnisse: list[Pruefung]) -> bool:
    """Warnt, wenn auffällig viele Benutzer im AD fehlen oder dort keine mail haben.

    Das deutet eher auf eine zu enge Suchbasis oder fehlende Leserechte hin als auf falsche Daten.
    Bezugsgröße sind die Benutzer, die tatsächlich im AD nachgeschlagen wurden.
    """
    geprueft = [p for p in ergebnisse if p.ergebnis not in (VERKNUEPFT, UNBESTAETIGT)]
    auffaellig = [p for p in geprueft if p.grund in (GRUND_KEIN_KONTO, GRUND_KEINE_MAIL)]
    schwelle = float(env("PLAUSI_SCHWELLE"))
    if not geprueft or len(auffaellig) / len(geprueft) <= schwelle:
        return True
    print(f"\nACHTUNG Plausibilität: {len(auffaellig)} von {len(geprueft)} geprüften Benutzern "
          f"({len(auffaellig) / len(geprueft):.0%}) sind Klärfälle, weil das AD-Konto fehlt oder keine mail hat "
          f"(Schwelle {schwelle:.0%}).\n"
          "Das deutet eher auf eine zu enge Suchbasis (LDAP_USERS_DN) oder fehlende Leserechte hin als auf "
          "falsche Daten. Bitte mit dem AD-Team prüfen.")
    return False


def bericht(ergebnisse: list[Pruefung], csv_datei: str | None) -> None:
    reihenfolge = {KLAERFALL: 0, UNBESTAETIGT: 1, VERKNUEPFBAR: 2, VERKNUEPFT: 3}
    ergebnisse = sorted(ergebnisse, key=lambda p: (reihenfolge[p.ergebnis], p.kennung))
    print(f"\n{'ITBC-Kennung':<13} {'Ergebnis':<13} {'Firmen-E-Mail':<32} {'mail im AD':<28} Grund")
    print("-" * 130)
    for p in ergebnisse:
        print(f"{p.kennung:<13} {p.ergebnis:<13} {p.user.get('email') or '':<32} "
              f"{(p.ad.mail if p.ad and p.ad.mail else '–'):<28} {p.grund}"
              + (f"  [{'; '.join(p.hinweise)}]" if p.hinweise else ""))
    zaehler = {k: sum(1 for p in ergebnisse if p.ergebnis == k) for k in reihenfolge}
    print("-" * 130)
    print("  ".join(f"{k}: {v}" for k, v in zaehler.items()))
    if csv_datei:
        with open(csv_datei, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["itbc_kennung", "ergebnis", "grund", "firmen_email", "ad_mail", "vorname", "nachname"])
            for p in ergebnisse:
                w.writerow([p.kennung, p.ergebnis, p.grund, p.user.get("email"),
                            p.ad.mail if p.ad else "", p.user.get("firstName"), p.user.get("lastName")])
        print(f"Bericht gespeichert: {csv_datei}")


# --- Mails -----------------------------------------------------------------------------------
def klaerfall_mail(p: Pruefung, stichtag: bool) -> None:
    msg = EmailMessage()
    msg["From"], msg["To"] = env("MAIL_FROM"), p.user["email"]
    msg["Subject"] = "Anmeldung mit deinem AD-Konto: Bitte melde dich beim Support"
    zeit = ("Dein Konto ist deshalb ab sofort gesperrt." if stichtag else
            "Bitte melde dich vor dem Stichtag, sonst wird dein Konto am Stichtag gesperrt.")
    msg.set_content(
        f"Hallo {p.user.get('firstName') or ''},\n\n"
        f"bei der Umstellung auf die Anmeldung mit deinem AD-Konto konnten wir deinen Zugang "
        f"(ITBC-Kennung {p.kennung}) nicht automatisch übernehmen.\n"
        f"Grund: {p.grund}.\n\n{zeit}\n\n"
        f"Bitte wende dich an den Support: {env('SUPPORT_HINWEIS')}.\n"
        f"Deine Daten bleiben erhalten.\n")
    with smtplib.SMTP(env("SMTP_HOST"), int(env("SMTP_PORT"))) as s:
        s.send_message(msg)


# --- Änderungen an Benutzern -----------------------------------------------------------------
def setze_status(kc: Keycloak, realm: str, user: dict, status: str, grund: str, **felder) -> None:
    u = kc.get(f"/realms/{realm}/users/{user['id']}")
    attrs = u.get("attributes") or {}
    attrs[STATUS_ATTR], attrs[GRUND_ATTR] = [status], [grund]
    u["attributes"] = attrs
    u.update(felder)
    kc.put(f"/realms/{realm}/users/{user['id']}", u)


def loesche_passwoerter(kc: Keycloak, realm: str, user: dict) -> int:
    n = 0
    for c in kc.get(f"/realms/{realm}/users/{user['id']}/credentials"):
        if c["type"] == "password" and c.get("id"):
            kc.delete(f"/realms/{realm}/users/{user['id']}/credentials/{c['id']}")
            n += 1
    return n


def ldap_provider(kc: Keycloak, realm: str) -> dict:
    for c in kc.get(f"/realms/{realm}/components", type="org.keycloak.storage.UserStorageProvider"):
        if c["name"] == env("KC_LDAP_PROVIDER"):
            return c
    raise SystemExit(f"LDAP-Provider '{env('KC_LDAP_PROVIDER')}' fehlt im Realm {realm}")


def schnappschuss(kc: Keycloak, realm: str, uid: str) -> dict:
    return {
        "realm": sorted(r["name"] for r in kc.get(f"/realms/{realm}/users/{uid}/role-mappings/realm")),
        "client": {c: sorted(r["name"] for r in m["mappings"])
                   for c, m in (kc.get(f"/realms/{realm}/users/{uid}/role-mappings").get("clientMappings") or {}).items()},
        "gruppen": sorted(g["path"] for g in kc.get(f"/realms/{realm}/users/{uid}/groups")),
    }


def ueberschreibe(kc: Keycloak, realm: str, uid: str, aenderungen: dict, attribute: dict) -> None:
    """Schreibt den bestehenden Benutzer per Partial Import (OVERWRITE) mit GLEICHER ID neu.

    Rollen, Gruppen und Attribute bleiben erhalten; Required Actions und Passwörter entfallen.
    Nötig, weil die normale Admin-API LDAP_ID/LDAP_ENTRY_DN und (bei editUsernameAllowed=false) den
    Benutzernamen nicht schreiben lässt (Lab-Befunde, siehe docs/lab-ergebnisse.md).
    """
    u = kc.get(f"/realms/{realm}/users/{uid}")
    andere = [c["type"] for c in kc.get(f"/realms/{realm}/users/{uid}/credentials") if c["type"] != "password"]
    if andere:
        raise RuntimeError(f"{u['username']}: hat weitere Credentials {andere}, die verloren gingen")
    if kc.get(f"/realms/{realm}/users/{uid}/federated-identity"):
        raise RuntimeError(f"{u['username']}: hat Identity-Provider-Links, die verloren gingen")
    vorher = schnappschuss(kc, realm, uid)
    attrs = dict(u.get("attributes") or {})
    attrs.update(attribute)
    rep = {k: u[k] for k in ("id", "username", "email", "firstName", "lastName", "enabled", "emailVerified",
                             "createdTimestamp") if k in u}
    rep.update(aenderungen)
    rep.update({"attributes": attrs, "requiredActions": [],
                "realmRoles": vorher["realm"], "clientRoles": vorher["client"], "groups": vorher["gruppen"]})
    kc.post(f"/realms/{realm}/partialImport", {"ifResourceExists": "OVERWRITE", "users": [rep]})
    # Nachkontrolle: gleiche ID, gewünschte Werte, gleiche Rollen und Gruppen, kein lokales Passwort
    n = kc.get(f"/realms/{realm}/users/{uid}")
    nachher = schnappschuss(kc, realm, uid)
    lokal = [c for c in kc.get(f"/realms/{realm}/users/{uid}/credentials")
             if c["type"] == "password" and not c.get("federationLink")]
    abweichend = {k: (v, n.get(k)) for k, v in aenderungen.items() if n.get(k) != v}
    if abweichend or nachher != vorher or lokal:
        raise RuntimeError(f"{u['username']}: Nachkontrolle fehlgeschlagen: {abweichend} vorher={vorher} "
                           f"nachher={nachher} lokale Passwörter={len(lokal)}")


def verknuepfe_f(kc: Keycloak, realm: str, p: Pruefung, provider_id: str, extra: dict | None = None) -> None:
    """Variante F: bestehenden Benutzer (gleiche ID, Rollen, Gruppen) an das AD-Konto binden."""
    if not p.ad.guid:
        raise RuntimeError(f"{p.kennung}: objectGUID im AD nicht lesbar")
    ueberschreibe(kc, realm, p.user["id"], {"federationLink": provider_id, **(extra or {})},
                  {"LDAP_ID": [p.ad.guid], "LDAP_ENTRY_DN": [p.ad.dn], STATUS_ATTR: [VERKNUEPFT],
                   GRUND_ATTR: [p.grund]})


def bereite_vor_b(kc: Keycloak, realm: str, p: Pruefung, extra: dict | None = None) -> None:
    """Variante B, Einzelmodus: Korrekturen übernehmen, Passwort und Required Actions entfernen (gleiche ID).
    Die Verknüpfung entsteht beim ersten Login über den IdP."""
    ueberschreibe(kc, realm, p.user["id"], dict(extra or {}),
                  {STATUS_ATTR: [VERKNUEPFBAR], GRUND_ATTR: ["Verknüpfung beim ersten Login über das AD"]})


# --- Realm-Schalter --------------------------------------------------------------------------
def realm_stichtag(kc: Keycloak, realm: str) -> None:
    r = kc.get(f"/realms/{realm}")
    r.update({"registrationAllowed": False, "resetPasswordAllowed": False})
    kc.put(f"/realms/{realm}", r)
    text = ("Anmeldung nicht möglich. Bitte melde dich mit deiner ITBC-Kennung und deinem AD-Passwort an. "
            f"Klappt es trotzdem nicht? Bitte wende dich an den Support: {env('SUPPORT_HINWEIS')}.")
    for loc in r.get("supportedLocales") or ["de"]:
        kc.post(f"/realms/{realm}/localization/{loc}", {"invalidUserMessage": text})


def aktiviere_ldap(kc: Keycloak, realm: str) -> None:
    c = ldap_provider(kc, realm)
    c["config"]["enabled"] = ["true"]
    kc.put(f"/realms/{realm}/components/{c['id']}", c)


def aktiviere_idp(kc: Keycloak, realm: str) -> None:
    alias = env("KC_IDP_ALIAS")
    idp = kc.get(f"/realms/{realm}/identity-provider/instances/{alias}")
    idp["enabled"] = True
    kc.put(f"/realms/{realm}/identity-provider/instances/{alias}", idp)
    # Browser-Flow leitet direkt zum IdP weiter (kein Passwortformular mehr)
    flow = kc.get(f"/realms/{realm}")["browserFlow"]
    for ex in kc.get(f"/realms/{realm}/authentication/flows/{flow}/executions"):
        if ex.get("providerId") == "identity-provider-redirector":
            cfg = {"alias": f"{alias}-weiterleitung", "config": {"defaultProvider": alias}}
            if ex.get("authenticationConfig"):
                cfg["id"] = ex["authenticationConfig"]
                kc.put(f"/realms/{realm}/authentication/config/{ex['authenticationConfig']}", cfg)
            else:
                kc.post(f"/realms/{realm}/authentication/executions/{ex['id']}/config", cfg)
            return
    raise SystemExit(f"Kein Identity Provider Redirector im Browser-Flow '{flow}'")


# --- Modi ------------------------------------------------------------------------------------
def modus_probelauf(kc, ad, a) -> int:
    ergebnisse = probelauf(kc, a.realm, ad, a.variante)
    bericht(ergebnisse, a.csv)
    ok = plausibel(ergebnisse)
    if a.mails and not ok and not a.trotz_warnung:
        print("Keine Klärfall-Mails versendet (Plausibilitätswarnung). Übergehen mit --trotz-warnung.")
    elif a.mails:
        n = 0
        for p in ergebnisse:
            if p.ergebnis == KLAERFALL:
                klaerfall_mail(p, stichtag=False)
                n += 1
        print(f"Klärfall-Mails versendet: {n}")
    return 0 if ok else 3


def modus_stichtag(kc, ad, a) -> int:
    if not a.ja:
        print("Stichtag ändert den Realm und alle Benutzer. Zum Ausführen --ja angeben.")
        return 2
    realm = a.realm
    print(f"1. Selbstregistrierung und 'Passwort vergessen' in {realm} abschalten")
    realm_stichtag(kc, realm)

    print("2. Letzter Probelauf")
    ergebnisse = probelauf(kc, realm, ad, a.variante)
    if not plausibel(ergebnisse) and not a.trotz_warnung:
        bericht(ergebnisse, a.csv)
        print("ABBRUCH vor Schritt 3: Kein Benutzer wurde verändert, keine Mail versendet. Die Realm-Schalter aus "
              "Schritt 1 bleiben gesetzt.\nUrsache klären und den Stichtag erneut starten (oder --trotz-warnung).")
        return 3

    print("3. Klärfälle deaktivieren und benachrichtigen; Unbestätigte Benutzer deaktivieren")
    for p in ergebnisse:
        if p.ergebnis == KLAERFALL:
            setze_status(kc, realm, p.user, KLAERFALL, p.grund, enabled=False)
            klaerfall_mail(p, stichtag=True)
        elif p.ergebnis == UNBESTAETIGT:
            setze_status(kc, realm, p.user, UNBESTAETIGT, p.grund, enabled=False)
            loesche_passwoerter(kc, realm, p.user)

    print("4. Passende Benutzer verknüpfen")
    fehler = 0
    provider_id = ldap_provider(kc, realm)["id"] if a.variante == "f" else None
    for p in ergebnisse:
        if p.ergebnis != VERKNUEPFBAR:
            continue
        try:
            if a.variante == "f":
                verknuepfe_f(kc, realm, p, provider_id)
            else:
                # Variante B: nur Passwort löschen; die Verknüpfung entsteht beim ersten Login über den IdP
                loesche_passwoerter(kc, realm, p.user)
                setze_status(kc, realm, p.user, VERKNUEPFBAR, "Verknüpfung beim ersten Login über das AD")
        except (RuntimeError, KeycloakError) as e:
            fehler += 1
            p.hinweise.append(f"FEHLER: {e}")
            try:
                setze_status(kc, realm, p.user, KLAERFALL, f"Technischer Fehler bei der Verknüpfung: {e}"[:250],
                             enabled=False)
            except KeycloakError as e2:
                p.hinweise.append(f"Konnte nicht deaktiviert werden, bitte manuell prüfen: {e2}")

    print("5. AD-Anbindung aktivieren")
    aktiviere_ldap(kc, realm) if a.variante == "f" else aktiviere_idp(kc, realm)

    bericht(ergebnisse, a.csv)
    if fehler:
        print(f"ACHTUNG: {fehler} Benutzer konnten nicht verknüpft werden und wurden deaktiviert (siehe Bericht).")
    return 1 if fehler else 0


def kennungswechsel_f(kc: Keycloak, realm: str, alt: dict, neue_kennung: str, neue_email: str) -> dict:
    """Variante F, Kennungswechsel nach dem Stichtag.

    Die Admin-API lehnt das Umbenennen auf eine Kennung ab, die im AD existiert (Keycloak versucht dabei, das
    AD-Konto zu importieren, und scheitert an der doppelten E-Mail). Deshalb: E-Mail des alten Benutzers freigeben,
    AD-Konto von Keycloak importieren lassen, Rollen/Gruppen übertragen, alten Benutzer löschen.
    Die Keycloak-ID ändert sich dabei; die Anwendungen werden bei Kennungswechsel ohnehin informiert.
    """
    uid = alt["id"]
    vorher = schnappschuss(kc, realm, uid)
    sicherung = LAB_DIR / "sicherungen" / f"{realm}-{alt['username']}-{uid}.json"
    sicherung.parent.mkdir(exist_ok=True)
    sicherung.write_text(json.dumps({"user": kc.get(f"/realms/{realm}/users/{uid}"), "zuordnungen": vorher},
                                    indent=2, ensure_ascii=False))
    print(f"Sicherung des alten Benutzers: {sicherung}")

    u = kc.get(f"/realms/{realm}/users/{uid}")
    u["email"] = f"umzug-{uid[:8]}@{neue_email.split('@', 1)[1]}"
    kc.put(f"/realms/{realm}/users/{uid}", u)

    beginn_ms = int(time.time() * 1000) - 1000
    neu = kc.user_by_username(realm, neue_kennung)  # Keycloak importiert das AD-Konto bei der Suche
    if not neu or not neu.get("federationLink") or neu["createdTimestamp"] < beginn_ms:
        u["email"] = alt["email"]
        kc.put(f"/realms/{realm}/users/{uid}", u)
        if neu and neu["createdTimestamp"] < beginn_ms:
            raise RuntimeError(f"Unter {neue_kennung} gibt es schon ein Konto; bitte manuell klären. "
                               "Alter Benutzer unverändert")
        raise RuntimeError(f"AD-Konto {neue_kennung} wurde nicht importiert; alter Benutzer unverändert")
    nid = neu["id"]
    if vorher["realm"]:
        kc.post(f"/realms/{realm}/users/{nid}/role-mappings/realm",
                [kc.get(f"/realms/{realm}/roles/{r}") for r in vorher["realm"]])
    clients = {c["clientId"]: c["id"] for c in kc.get(f"/realms/{realm}/clients")}
    for client, rollen in vorher["client"].items():
        cid = clients[client]
        kc.post(f"/realms/{realm}/users/{nid}/role-mappings/clients/{cid}",
                [kc.get(f"/realms/{realm}/clients/{cid}/roles/{r}") for r in rollen])
    for g in kc.get(f"/realms/{realm}/users/{uid}/groups"):
        kc.put(f"/realms/{realm}/users/{nid}/groups/{g['id']}", {})
    nachher = schnappschuss(kc, realm, nid)
    if not (set(vorher["realm"]) <= set(nachher["realm"]) and nachher["gruppen"] == vorher["gruppen"]
            and all(set(r) <= set(nachher["client"].get(c, [])) for c, r in vorher["client"].items())):
        raise RuntimeError(f"Übertragung unvollständig: vorher={vorher} nachher={nachher}; alter Benutzer bleibt")
    # Status-Attribute lassen sich an einem aus dem AD importierten Benutzer (READ_ONLY) nicht setzen
    kc.delete(f"/realms/{realm}/users/{uid}")
    return neu


def modus_einzel(kc, ad, a) -> int:
    if not a.identitaet_geprueft:
        print("Einzelmodus nur nach Identitätsprüfung durch den Support: --identitaet-geprueft angeben.")
        return 2
    realm = a.realm
    user = kc.user_by_username(realm, a.kennung)
    if not user:
        print(f"Kein Benutzer {a.kennung} im Realm {realm}.")
        return 1
    neue_kennung = (a.neue_kennung or user["username"]).lower()
    neue_email = (a.neue_email or user.get("email") or "").lower()
    if neue_kennung != user["username"] and kc.user_by_username(realm, neue_kennung) and a.variante == "b":
        print(f"Die Kennung {neue_kennung} ist bereits von einem anderen Benutzer belegt.")
        return 1
    # Prüfung mit den korrigierten Werten; nach der Identitätsprüfung gilt auch ein Unbestätigter als bestätigt
    p = pruefe(kc, realm, ad, dict(user, username=neue_kennung, email=neue_email, emailVerified=True), a.variante)
    bericht([p], None)
    if p.ergebnis == VERKNUEPFT:
        print("Bereits verknüpft, nichts zu tun.")
        return 0
    if p.ergebnis != VERKNUEPFBAR:
        print("Nicht verknüpft. Die (korrigierten) Daten passen nicht zum AD-Konto.")
        return 1

    if a.variante == "f":
        if neue_kennung != user["username"]:
            neu = kennungswechsel_f(kc, realm, user, neue_kennung, neue_email)
            print(f"ID geändert: {user['id']} -> {neu['id']}")
        else:
            verknuepfe_f(kc, realm, p, ldap_provider(kc, realm)["id"],
                         {"email": neue_email, "enabled": True, "emailVerified": True})
    else:
        for f in kc.get(f"/realms/{realm}/users/{user['id']}/federated-identity"):
            kc.delete(f"/realms/{realm}/users/{user['id']}/federated-identity/{f['identityProvider']}")
        p.user = user
        bereite_vor_b(kc, realm, p, {"username": neue_kennung, "email": neue_email, "enabled": True,
                                     "emailVerified": True})
    if neue_kennung != a.kennung:
        print(f"ACHTUNG Kennungswechsel {a.kennung} -> {neue_kennung}: Anwendungsverantwortliche informieren!")
    print(f"{neue_kennung} verknüpft{' (Abschluss beim ersten AD-Login)' if a.variante == 'b' else ''} und aktiviert.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="modus", required=True)
    for name in ("probelauf", "stichtag", "einzel"):
        s = sub.add_parser(name)
        s.add_argument("--realm", required=True)
        s.add_argument("--variante", choices=["f", "b"], required=name != "probelauf", default="f")
        s.add_argument("--csv", help="Bericht zusätzlich als CSV speichern")
        if name == "probelauf":
            s.add_argument("--mails", action="store_true", help="Klärfall-Mails versenden")
        if name in ("probelauf", "stichtag"):
            s.add_argument("--trotz-warnung", action="store_true",
                           help="trotz Plausibilitätswarnung Mails versenden bzw. den Stichtag durchführen")
        if name == "stichtag":
            s.add_argument("--ja", action="store_true", help="wirklich ausführen")
        if name == "einzel":
            s.add_argument("kennung", help="aktuelle ITBC-Kennung des Benutzers in Keycloak")
            s.add_argument("--neue-kennung", help="korrigierte ITBC-Kennung (Kennungswechsel)")
            s.add_argument("--neue-email", help="korrigierte Firmen-E-Mail")
            s.add_argument("--identitaet-geprueft", action="store_true")
    a = ap.parse_args()

    if env("KC_CLIENT_SECRET"):
        kc = Keycloak(env("KC_URL"), client_id=env("KC_CLIENT_ID"), client_secret=env("KC_CLIENT_SECRET"))
    else:
        kc = Keycloak(env("KC_URL"), username=env("KC_ADMIN_USER"), password=env("KC_ADMIN_PASSWORD"))
    ad = Ad()
    ad.vorabpruefung()
    return {"probelauf": modus_probelauf, "stichtag": modus_stichtag, "einzel": modus_einzel}[a.modus](kc, ad, a)


if __name__ == "__main__":
    sys.exit(main())
