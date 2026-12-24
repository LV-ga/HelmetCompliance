"""Minimal Firebase RTDB client for the PC server.

Signs in as the same email/password user the ESP32 uses, so writes land under
the same helmet/<uid>/... subtree the node listens on. Uses only `requests`
(no firebase-admin / service account needed). Auto-refreshes the ID token.
"""

import time
import requests

_SIGNIN = "https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword"
_REFRESH = "https://securetoken.googleapis.com/v1/token"


class FirebaseRTDB:
    def __init__(self, api_key, db_url, email, password):
        self.api_key = api_key
        self.db_url = db_url.rstrip("/")
        self.email = email
        self.password = password
        self._id_token = None
        self._refresh_token = None
        self._uid = None
        self._exp = 0.0
        self.sign_in()

    def sign_in(self):
        r = requests.post(
            f"{_SIGNIN}?key={self.api_key}",
            json={"email": self.email, "password": self.password, "returnSecureToken": True},
            timeout=15,
        )
        r.raise_for_status()
        d = r.json()
        self._id_token = d["idToken"]
        self._refresh_token = d["refreshToken"]
        self._uid = d["localId"]
        self._exp = time.time() + int(d["expiresIn"]) - 60
        return self._uid

    def _ensure_token(self):
        if self._id_token and time.time() < self._exp:
            return
        try:
            r = requests.post(
                f"{_REFRESH}?key={self.api_key}",
                data={"grant_type": "refresh_token", "refresh_token": self._refresh_token},
                timeout=15,
            )
            r.raise_for_status()
            d = r.json()
            self._id_token = d["id_token"]
            self._refresh_token = d["refresh_token"]
            self._uid = d["user_id"]
            self._exp = time.time() + int(d["expires_in"]) - 60
        except Exception:
            self.sign_in()  # fall back to a fresh login

    @property
    def uid(self):
        return self._uid

    def _url(self, path):
        return f"{self.db_url}/{path.lstrip('/')}.json?auth={self._id_token}"

    def get(self, path):
        self._ensure_token()
        r = requests.get(self._url(path), timeout=15)
        r.raise_for_status()
        return r.json()

    def put(self, path, data):
        self._ensure_token()
        r = requests.put(self._url(path), json=data, timeout=15)
        r.raise_for_status()
        return r.json()

    def patch(self, path, data):
        self._ensure_token()
        r = requests.patch(self._url(path), json=data, timeout=15)
        r.raise_for_status()
        return r.json()
