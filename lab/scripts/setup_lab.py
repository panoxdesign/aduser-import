#!/usr/bin/env python3
"""Richtet das Lab ein (Phase 0 und Vorbereitung von Phase 2) – löscht vorhandene Lab-Realms vorher.

  app-f : Anwendungs-Realm für Variante F (LDAP User Federation, Provider angelegt, aber deaktiviert)
  app-b : Anwendungs-Realm für Variante B (Identity Brokering, IdP angelegt, aber deaktiviert)
  corp  : (im zweiten Keycloak "idp") simuliert ADFS/Entra ID und liest dafür das Samba-AD

Aufruf:  python3 scripts/setup_lab.py
"""

from __future__ import annotations

import copy

from kc import Keycloak, KeycloakError

KC_URL, IDP_URL = "http://localhost:8080", "http://localhost:8081"
DOMAIN = "firma.example"
BROKER_SECRET = "lab-broker-secret"
SUPPORT_HINWEIS = "Bitte wende dich an den Support: https://support.firma.example oder Tel. 0800 123456."

LDAP_CONFIG = {
    "enabled": ["true"],
    "priority": ["0"],
    "vendor": ["ad"],
    "editMode": ["READ_ONLY"],          # E6: Keycloak schreibt nie ins AD
    "importEnabled": ["true"],
    "syncRegistrations": ["false"],
    "trustEmail": ["true"],
    "connectionUrl": ["ldaps://dc1.lab.local:636"],
    "useTruststoreSpi": ["always"],
    "authType": ["simple"],
    "bindDn": ["svc-keycloak@lab.local"],
    "bindCredential": ["Svc-Passw0rd!"],
    "usersDn": ["CN=Users,DC=lab,DC=local"],
    "searchScope": ["1"],
    "usernameLDAPAttribute": ["sAMAccountName"],
    "rdnLDAPAttribute": ["cn"],
    "uuidLDAPAttribute": ["objectGUID"],
    "userObjectClasses": ["person, organizationalPerson, user"],
    "customUserSearchFilter": ["(objectCategory=person)"],
    "pagination": ["true"],
    "connectionPooling": ["true"],
    "fullSyncPeriod": ["-1"],
    "changedSyncPeriod": ["-1"],
    "cachePolicy": ["DEFAULT"],
}

MESSAGES_DE = {
    # Registrierung (E5)
    "itbcKennungUngueltig": "Bitte gib deine ITBC-Kennung im Format itbc123456 ein (itbc + 6 Ziffern).",
    "firmenEmailUngueltig": f"Bitte verwende deine Firmen-E-Mail-Adresse (…@{DOMAIN}).",
    # Klärfälle: Kontakt-Hinweis statt technischer Meldung
    "accountDisabledMessage": f"Dein Konto ist vorübergehend gesperrt. {SUPPORT_HINWEIS}",
    # "invalidUserMessage" (falsches Passwort, gesperrter Benutzer beim IdP-Login) setzt das Skript am Stichtag
    "emailExistsMessage": f"Für diese E-Mail-Adresse gibt es bereits ein Konto. {SUPPORT_HINWEIS}",
    "federatedIdentityExistsMessage": f"Für deine ITBC-Kennung gibt es bereits ein Konto. {SUPPORT_HINWEIS}",
    "identityProviderUnexpectedErrorMessage": f"Die Anmeldung ist fehlgeschlagen. {SUPPORT_HINWEIS}",
}


def main() -> None:
    kc = Keycloak(KC_URL, username="admin", password="admin")
    idp = Keycloak(IDP_URL, username="admin", password="admin")

    setup_corp(idp)
    for realm in ("app-f", "app-b"):
        setup_app_realm(kc, realm)
    setup_variante_f(kc, "app-f")
    setup_variante_b(kc, "app-b")
    print("Lab eingerichtet.")


# --- simulierter ADFS / Entra ID -------------------------------------------------------------
def setup_corp(idp: Keycloak) -> None:
    recreate_realm(idp, {"realm": "corp", "enabled": True, "displayName": "Firmen-Anmeldung (simuliert ADFS/Entra ID)",
                         "registrationAllowed": False, "resetPasswordAllowed": False})
    add_ldap(idp, "corp", enabled=True)
    idp.post("/realms/corp/clients", {
        "clientId": "keycloak-app", "protocol": "openid-connect", "publicClient": False,
        "secret": BROKER_SECRET, "standardFlowEnabled": True, "directAccessGrantsEnabled": False,
        "redirectUris": ["http://localhost:8080/realms/app-b/broker/ad/endpoint"],
    })
    print("corp: Realm, LDAP-Federation und Client keycloak-app angelegt")


# --- Phase 0: Anwendungs-Realm ---------------------------------------------------------------
def setup_app_realm(kc: Keycloak, realm: str) -> None:
    recreate_realm(kc, {
        "realm": realm, "enabled": True, "displayName": f"Anwendung ({realm})",
        "registrationAllowed": True, "registrationEmailAsUsername": False,
        "verifyEmail": True, "resetPasswordAllowed": True, "rememberMe": False,
        # E5: Benutzername für Benutzer nicht änderbar. editUsernameAllowed=false sperrt aber auch den Admin
        # (Lab-Befund); deshalb true + Schreibrecht im User Profile nur für "admin" (siehe unten).
        "editUsernameAllowed": True,
        "duplicateEmailsAllowed": False, "loginWithEmailAllowed": False,
        "internationalizationEnabled": True, "supportedLocales": ["de", "en"], "defaultLocale": "de",
        "smtpServer": {"host": "mailpit", "port": "1025", "from": f"noreply@{DOMAIN}",
                       "fromDisplayName": "Anwendung"},
    })

    # User Profile: Regex auf die ITBC-Kennung, Domain auf die Firmen-E-Mail, Verwaltungsattribute
    up = kc.get(f"/realms/{realm}/users/profile")
    for attr in up["attributes"]:
        if attr["name"] == "username":
            attr.setdefault("validations", {})["pattern"] = {
                "pattern": "^itbc[0-9]{6}$", "error-message": "itbcKennungUngueltig"}
            attr["permissions"] = {"view": ["admin", "user"], "edit": ["admin"]}
        if attr["name"] == "email":
            attr.setdefault("validations", {})["pattern"] = {
                "pattern": r"^[^@\s]+@" + DOMAIN.replace(".", r"\.") + "$", "error-message": "firmenEmailUngueltig"}
            attr["required"] = {"roles": ["user", "admin"]}
    for name, label in (("verknuepfungStatus", "Verknüpfung: Status"), ("verknuepfungGrund", "Verknüpfung: Grund")):
        up["attributes"].append({"name": name, "displayName": label, "multivalued": False,
                                 "permissions": {"view": ["admin"], "edit": ["admin"]}})
    kc.put(f"/realms/{realm}/users/profile", up)

    # Rollen: Mitarbeiterrolle als Default-Rolle, Bearbeitungsrolle manuell
    kc.post(f"/realms/{realm}/roles", {"name": "mitarbeiter", "description": "Default-Rolle für alle"})
    kc.post(f"/realms/{realm}/roles", {"name": "bearbeiter", "description": "wird manuell vergeben"})
    default = kc.get(f"/realms/{realm}/roles/default-roles-{realm}")
    kc.post(f"/realms/{realm}/roles-by-id/{default['id']}/composites",
            [kc.get(f"/realms/{realm}/roles/mitarbeiter")])
    kc.post(f"/realms/{realm}/groups", {"name": "team-nord"})

    # E5: Firmen-E-Mail und Kennung ändert nur der Support. Ein Schreibrecht nur für "admin" im User Profile geht
    # bei der E-Mail nicht (dann legt die Registrierung Benutzer OHNE E-Mail an, Lab-Befund). Deshalb: keine
    # Profiländerung durch Benutzer (Rolle manage-account weg, Required Action UPDATE_PROFILE aus).
    account = kc.get(f"/realms/{realm}/clients", clientId="account")[0]
    kc.delete(f"/realms/{realm}/roles-by-id/{default['id']}/composites",
              [kc.get(f"/realms/{realm}/clients/{account['id']}/roles/manage-account")])
    ra = kc.get(f"/realms/{realm}/authentication/required-actions/UPDATE_PROFILE")
    ra["enabled"] = False
    kc.put(f"/realms/{realm}/authentication/required-actions/UPDATE_PROFILE", ra)

    # Testclient der Anwendung
    kc.post(f"/realms/{realm}/clients", {
        "clientId": "lab-app", "publicClient": True, "standardFlowEnabled": True,
        "directAccessGrantsEnabled": False, "redirectUris": ["http://localhost:3000/*"],
        "attributes": {"pkce.code.challenge.method": "S256"},
    })

    # Meldungen mit Kontakt-Hinweis (Realm-Übersetzungen, ohne eigenes Theme)
    for locale in ("de", "en"):
        kc.post(f"/realms/{realm}/localization/{locale}", MESSAGES_DE)
    print(f"{realm}: Realm, User Profile, Rollen, Gruppe, Client, Meldungen angelegt")


# --- Phase 2 vorbereiten ---------------------------------------------------------------------
def setup_variante_f(kc: Keycloak, realm: str) -> None:
    # angebunden, aber noch nicht für den Login aktiv
    cid = add_ldap(kc, realm, enabled=False)
    print(f"{realm}: LDAP-Provider 'firmen-ad' angelegt (deaktiviert), id={cid}")


def setup_variante_b(kc: Keycloak, realm: str) -> None:
    flow = "erstanmeldung-ad"
    kc.post(f"/realms/{realm}/authentication/flows", {
        "alias": flow, "providerId": "basic-flow", "topLevel": True, "builtIn": False,
        "description": "First Broker Login: neu anlegen oder automatisch mit bestehendem Benutzer verknüpfen"})
    # Neuer AD-Benutzer -> anlegen; sonst (gleiche Kennung ODER gleiche E-Mail) -> automatisch verknüpfen.
    # Sicher nur, weil das Skript am Stichtag jeden nicht passenden Lokalen Benutzer deaktiviert, bevor der IdP
    # aktiviert wird (siehe docs/lab-ergebnisse.md).
    for provider in ("idp-create-user-if-unique", "idp-auto-link"):
        kc.post(f"/realms/{realm}/authentication/flows/{flow}/executions/execution", {"provider": provider})
    for ex in kc.get(f"/realms/{realm}/authentication/flows/{flow}/executions"):
        ex["requirement"] = "ALTERNATIVE"
        kc.put(f"/realms/{realm}/authentication/flows/{flow}/executions", ex)

    kc.post(f"/realms/{realm}/identity-provider/instances", {
        "alias": "ad", "displayName": "Firmen-AD", "providerId": "oidc",
        "enabled": False,                      # Phase 2: noch nicht aktiv
        "trustEmail": True, "hideOnLogin": True, "firstBrokerLoginFlowAlias": flow,
        "config": {
            "clientId": "keycloak-app", "clientSecret": BROKER_SECRET, "clientAuthMethod": "client_secret_post",
            "authorizationUrl": "http://localhost:8081/realms/corp/protocol/openid-connect/auth",
            "tokenUrl": "http://idp:8080/realms/corp/protocol/openid-connect/token",
            "issuer": "http://localhost:8081/realms/corp",
            "validateSignature": "true", "useJwksUrl": "true",
            "jwksUrl": "http://idp:8080/realms/corp/protocol/openid-connect/certs",
            "defaultScope": "openid profile email", "pkceEnabled": "true", "pkceMethod": "S256",
            "syncMode": "IMPORT",
        },
    })
    print(f"{realm}: First-Broker-Login-Flow '{flow}' und IdP 'ad' angelegt (deaktiviert)")


# --- Hilfen ----------------------------------------------------------------------------------
def recreate_realm(kc: Keycloak, rep: dict) -> None:
    try:
        kc.delete(f"/realms/{rep['realm']}")
    except KeycloakError as e:
        if e.status != 404:
            raise
    kc.post("/realms", rep)


def add_ldap(kc: Keycloak, realm: str, *, enabled: bool) -> str:
    realm_id = kc.get(f"/realms/{realm}")["id"]
    cfg = copy.deepcopy(LDAP_CONFIG)
    cfg["enabled"] = [str(enabled).lower()]
    loc = kc.post(f"/realms/{realm}/components", {
        "name": "firmen-ad", "providerId": "ldap", "providerType": "org.keycloak.storage.UserStorageProvider",
        "parentId": realm_id, "config": cfg})
    cid = loc.rsplit("/", 1)[-1]
    # Verbindung und Service-Konto prüfen
    kc.post(f"/realms/{realm}/testLDAPConnection", {
        "action": "testAuthentication", "componentId": cid, "connectionUrl": cfg["connectionUrl"][0],
        "authType": "simple", "bindDn": cfg["bindDn"][0], "bindCredential": cfg["bindCredential"][0],
        "useTruststoreSpi": "always", "connectionTimeout": "5000", "startTls": "false"})
    return cid


if __name__ == "__main__":
    main()
