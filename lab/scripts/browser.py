"""Simuliert einen Browser für Keycloak-Login, Registrierung und E-Mail-Bestätigung (nur Standardbibliothek)."""

from __future__ import annotations

import html
import http.cookiejar
import json
import re
import urllib.error
import urllib.parse
import urllib.request

KC_URL = "http://localhost:8080"
MAILPIT_URL = "http://localhost:8025"
CLIENT_ID = "lab-app"
REDIRECT_URI = "http://localhost:3000/callback"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **kw):
        return None


class _LocalhostIsSecure(http.cookiejar.DefaultCookiePolicy):
    # Browser behandeln http://localhost als sicheren Kontext und senden auch Secure-Cookies
    def return_ok_secure(self, cookie, request):
        return True


class Browser:
    def __init__(self):
        self.jar = http.cookiejar.CookieJar(policy=_LocalhostIsSecure())
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar), _NoRedirect())
        self.url = None
        self.page = ""

    def _open(self, url, form=None):
        data = urllib.parse.urlencode(form).encode() if form is not None else None
        req = urllib.request.Request(url, data=data, headers={"Accept-Language": "de"})
        try:
            r = self.opener.open(req)
            return r.status, r.headers, r.read().decode(errors="replace")
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read().decode(errors="replace")

    def go(self, url, form=None):
        """Folgt Redirects; hält an, sobald die Anwendung (REDIRECT_URI) erreicht ist."""
        while True:
            if url.startswith(REDIRECT_URI):
                self.url, self.page = url, ""
                return url
            status, headers, body = self._open(url, form)
            form = None
            if status in (301, 302, 303, 307) and headers.get("Location"):
                url = urllib.parse.urljoin(url, headers["Location"])
                continue
            self.url, self.page = url, body
            return url

    # --- Formulare -----------------------------------------------------------
    def form_action(self, form_id):
        m = re.search(r'<form[^>]*id="%s"[^>]*action="([^"]+)"' % form_id, self.page) or \
            re.search(r'<form[^>]*action="([^"]+)"[^>]*id="%s"' % form_id, self.page)
        return html.unescape(m.group(1)) if m else None

    def messages(self):
        """Fehler- und Hinweistexte der aktuellen Seite."""
        found = re.findall(r'<(?:span|div)[^>]*(?:id="input-error[^"]*"|class="[^"]*kc-feedback-text[^"]*"|'
                           r'class="[^"]*pf-v5-c-alert__title[^"]*")[^>]*>(.*?)</(?:span|div|h4)>', self.page, re.S)
        found += re.findall(r'<div id="kc-error-message">\s*<p class="instruction">(.*?)</p>', self.page, re.S)
        out = []
        for f in found:
            t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", f))).strip()
            if t and t not in out:
                out.append(t)
        return out

    @property
    def logged_in(self):
        return bool(self.url and self.url.startswith(REDIRECT_URI) and "code=" in self.url)


def auth_url(realm, endpoint="auth"):
    q = urllib.parse.urlencode({"client_id": CLIENT_ID, "redirect_uri": REDIRECT_URI, "response_type": "code",
                                "scope": "openid", "ui_locales": "de",
                                # PKCE ist am Client Pflicht; der Code wird im Lab nie eingelöst
                                "code_challenge": "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM",
                                "code_challenge_method": "S256"})
    return f"{KC_URL}/realms/{realm}/protocol/openid-connect/{endpoint}?{q}"


def login(realm, username, password, b: Browser | None = None):
    """Anmeldung am Anwendungs-Realm. Folgt bei Variante B automatisch zum IdP (localhost:8081)."""
    b = b or Browser()
    b.go(auth_url(realm))
    action = b.form_action("kc-form-login")
    if not action:
        return b
    b.go(action, {"username": username, "password": password, "credentialId": ""})
    return b


def token(b: Browser, realm):
    """Löst den Code nach erfolgreichem Login ein (PKCE-Verifier aus RFC 7636, passend zur festen Challenge)."""
    code = urllib.parse.parse_qs(urllib.parse.urlparse(b.url).query)["code"][0]
    form = {"grant_type": "authorization_code", "client_id": CLIENT_ID, "redirect_uri": REDIRECT_URI, "code": code,
            "code_verifier": "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"}
    req = urllib.request.Request(f"{KC_URL}/realms/{realm}/protocol/openid-connect/token",
                                 data=urllib.parse.urlencode(form).encode())
    with urllib.request.urlopen(req) as r:
        return json.load(r)["access_token"]


def account_update(realm, access_token, rep):
    """Simuliert eine Änderung in der Account-Konsole (Account REST API). Gibt (HTTP-Status, Antwort) zurück."""
    req = urllib.request.Request(f"{KC_URL}/realms/{realm}/account/", data=json.dumps(rep).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {access_token}",
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def login_idp(realm, username, password, idp_alias="ad", hint=True, b: Browser | None = None):
    """Anmeldung über den Identity Provider (Variante B). Mit hint=False ohne kc_idp_hint, d. h. so,
    wie der Browser-Flow es von sich aus tut (nach dem Stichtag: Weiterleitung per Redirector)."""
    b = b or Browser()
    url = auth_url(realm) + (f"&kc_idp_hint={idp_alias}" if hint else "")
    b.go(url)
    action = b.form_action("kc-form-login")
    if not action or not b.url.startswith("http://localhost:8081/"):
        return b   # nicht beim IdP gelandet (z. B. IdP deaktiviert)
    b.go(action, {"username": username, "password": password, "credentialId": ""})
    return b


def register(realm, username, email, first="Test", last="Person"):
    """Selbstregistrierung. Keycloak 26.8 fragt das Passwort erst nach der E-Mail-Bestätigung ab."""
    b = Browser()
    b.go(auth_url(realm, "registrations"))
    action = b.form_action("kc-register-form")
    b.go(action, {"username": username, "email": email, "firstName": first, "lastName": last})
    return b


def set_password(b: Browser, password):
    """Füllt das Formular 'Passwort festlegen' (Required Action UPDATE_PASSWORD) aus."""
    action = b.form_action("kc-passwd-update-form")
    if action:
        b.go(action, {"password-new": password, "password-confirm": password})
    return b


def register_and_confirm(realm, username, email, password, first="Test", last="Person"):
    b = register(realm, username, email, first, last)
    if b.messages() and "verifizieren" not in " ".join(b.messages()):
        return b
    confirm_email(b, email)
    return set_password(b, password)


# --- Mailpit ---------------------------------------------------------------------------------
def mails(to=None):
    with urllib.request.urlopen(f"{MAILPIT_URL}/api/v1/messages?limit=500") as r:
        msgs = json.load(r)["messages"]
    if to:
        msgs = [m for m in msgs if any(t["Address"].lower() == to.lower() for t in m["To"])]
    return msgs


def mail_text(msg_id):
    with urllib.request.urlopen(f"{MAILPIT_URL}/api/v1/message/{msg_id}") as r:
        return json.load(r)["Text"]


def clear_mails():
    urllib.request.urlopen(urllib.request.Request(f"{MAILPIT_URL}/api/v1/messages", method="DELETE"))


def confirm_email(b: Browser, email):
    """Klickt den Bestätigungslink aus der letzten Mail an die Adresse (in derselben Browser-Sitzung)."""
    msg = mails(email)[0]
    link = re.search(r"(http://localhost:8080/\S+action-token\S+)", mail_text(msg["ID"])).group(1)
    b.go(link)
    return b
