"""Minimaler Client für die Keycloak Admin REST API (nur Python-Standardbibliothek)."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request


class KeycloakError(RuntimeError):
    def __init__(self, status: int, method: str, path: str, body: str):
        super().__init__(f"{method} {path} -> HTTP {status}: {body[:500]}")
        self.status = status
        self.body = body


class Keycloak:
    """Admin-Client. Anmeldung entweder mit Benutzer/Passwort (admin-cli) oder Client Credentials."""

    def __init__(self, base_url: str, *, username: str | None = None, password: str | None = None,
                 client_id: str = "admin-cli", client_secret: str | None = None, auth_realm: str = "master"):
        self.base = base_url.rstrip("/")
        self._auth = dict(username=username, password=password, client_id=client_id,
                          client_secret=client_secret, auth_realm=auth_realm)
        self._token: str | None = None

    # --- Token ---------------------------------------------------------------
    def _login(self) -> None:
        a = self._auth
        if a["client_secret"]:
            form = {"grant_type": "client_credentials", "client_id": a["client_id"],
                    "client_secret": a["client_secret"]}
        else:
            form = {"grant_type": "password", "client_id": a["client_id"],
                    "username": a["username"], "password": a["password"]}
        url = f"{self.base}/realms/{a['auth_realm']}/protocol/openid-connect/token"
        req = urllib.request.Request(url, data=urllib.parse.urlencode(form).encode(), method="POST")
        with urllib.request.urlopen(req) as r:
            self._token = json.load(r)["access_token"]

    # --- HTTP ----------------------------------------------------------------
    def request(self, method: str, path: str, body=None, params: dict | None = None, *, retry=True):
        if self._token is None:
            self._login()
        url = f"{self.base}/admin{path}"
        if params:
            url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        data = None
        headers = {"Authorization": f"Bearer {self._token}"}
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req) as r:
                raw = r.read()
                loc = r.headers.get("Location")
                if raw:
                    return json.loads(raw)
                return loc
        except urllib.error.HTTPError as e:
            if e.code == 401 and retry:
                self._token = None
                return self.request(method, path, body, params, retry=False)
            raise KeycloakError(e.code, method, path, e.read().decode(errors="replace")) from None

    def get(self, path, **params):
        return self.request("GET", path, params=params or None)

    def post(self, path, body=None):
        return self.request("POST", path, body if body is not None else {})

    def put(self, path, body):
        return self.request("PUT", path, body)

    def delete(self, path, body=None):
        return self.request("DELETE", path, body)

    # --- Hilfen --------------------------------------------------------------
    def all_users(self, realm: str, page: int = 100):
        first = 0
        while True:
            batch = self.get(f"/realms/{realm}/users", first=first, max=page, briefRepresentation="false")
            yield from batch
            if len(batch) < page:
                return
            first += page

    def user_by_username(self, realm: str, username: str):
        hits = self.get(f"/realms/{realm}/users", username=username, exact="true", briefRepresentation="false")
        return hits[0] if hits else None
