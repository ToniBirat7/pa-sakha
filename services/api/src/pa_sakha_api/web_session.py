"""Browser sessions (ADR 0019, research 09): the IdeaBin pattern with PKCE.

Login puts the PKCE verifier, `state` and the return path in a short-lived sealed cookie;
the callback checks `state`, exchanges the code and stores WorkOS's tokens in a sealed,
httpOnly, SameSite=Lax session cookie that the API refreshes in place. Requests that use the
cookie and change something must also carry the `X-Pa-Sakha-Csrf` header, which a cross-site
form cannot send.
"""

import base64
import hashlib
import json
import secrets
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from fastapi import Response

from pa_sakha_core.settings import Settings

SESSION_COOKIE = "pa_sakha_session"
FLOW_COOKIE = "pa_sakha_login"
CSRF_HEADER = "x-pa-sakha-csrf"
FLOW_SECONDS = 600
SESSION_SECONDS = 30 * 24 * 3600
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


class CookieSealer:
    def __init__(self, settings: Settings) -> None:
        secret = settings.cookie_secret
        key = secret.get_secret_value().encode() if secret else Fernet.generate_key()
        self._fernet = Fernet(key)
        # Behind Funnel the browser comes through HTTPS from anywhere: the cookie never goes
        # over plain HTTP, whatever the environment says.
        self._secure = settings.environment not in ("local", "test") or settings.public

    def seal(self, data: dict[str, Any]) -> str:
        return self._fernet.encrypt(json.dumps(data).encode()).decode()

    def open(self, token: str | None, max_age: int) -> dict[str, Any] | None:
        if not token:
            return None
        try:
            data: Any = json.loads(self._fernet.decrypt(token.encode(), ttl=max_age))
        except InvalidToken, ValueError:
            return None
        return data if isinstance(data, dict) else None  # pyright: ignore[reportUnknownVariableType]

    def set(
        self, response: Response, name: str, data: dict[str, Any], max_age: int, path: str = "/"
    ) -> None:
        response.set_cookie(
            name,
            self.seal(data),
            max_age=max_age,
            path=path,
            httponly=True,
            secure=self._secure,
            samesite="lax",
        )

    def clear(self, response: Response, name: str, path: str = "/") -> None:
        response.delete_cookie(name, path=path, httponly=True, secure=self._secure, samesite="lax")


def pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)[:96]
    digest = hashlib.sha256(verifier.encode()).digest()
    return verifier, base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def safe_next(path: str | None) -> str:
    """Only a path on the web app itself: never another origin (open redirect)."""
    if not path or not path.startswith("/") or path.startswith("//") or "\\" in path:
        return "/"
    return path
