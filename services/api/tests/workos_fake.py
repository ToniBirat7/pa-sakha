"""In-memory stand-in for WorkOS AuthKit: RS256 JWTs, single-use codes and refresh tokens."""

import time
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any
from urllib.parse import urlencode
from uuid import uuid4

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from pa_sakha_api.auth import Claims, GrantError, JwtVerifier, Tokens

ISSUER = "https://api.workos.com/"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class LocalKeys:
    def __init__(self, key: rsa.RSAPrivateKey = KEY) -> None:
        self._public = key.public_key()

    def get_signing_key_from_jwt(self, token: str) -> Any:
        del token
        return SimpleNamespace(key=self._public)


def access_token(
    subject: str,
    *,
    expires_in: int = 300,
    signing_key: rsa.RSAPrivateKey = KEY,
    **claims: Any,
) -> str:
    now = int(time.time())
    payload: dict[str, Any] = {
        "sub": subject,
        "sid": f"session_{subject}",
        "iss": ISSUER,
        "iat": now,
        "exp": now + expires_in,
    }
    payload.update(claims)
    signed = {k: v for k, v in payload.items() if v is not None}
    return jwt.encode(signed, signing_key, algorithm="RS256")


@dataclass
class FakeWorkos:
    verifier: JwtVerifier = field(default_factory=lambda: JwtVerifier(LocalKeys(), ISSUER))
    codes: dict[str, str] = field(default_factory=dict[str, str])
    refresh_tokens: dict[str, str] = field(default_factory=dict[str, str])
    verifiers: list[str] = field(default_factory=list[str])
    revoked: list[str] = field(default_factory=list[str])
    deleted: list[str] = field(default_factory=list[str])
    signing_key: rsa.RSAPrivateKey = KEY  # with another key, give a `verifier` for it too

    def issue_code(self, subject: str) -> str:
        code = f"code_{uuid4().hex}"
        self.codes[code] = subject
        return code

    def authorization_url(self, *, redirect_uri: str, code_challenge: str, state: str) -> str:
        query = {"redirect_uri": redirect_uri, "code_challenge": code_challenge, "state": state}
        return "https://auth.example/authorize?" + urlencode(query)

    async def exchange_code(self, *, code: str, code_verifier: str) -> Tokens:
        subject = self.codes.pop(code, None)
        if subject is None:
            raise GrantError("unknown or used code")
        self.verifiers.append(code_verifier)
        return await self._tokens(subject)

    async def refresh(self, refresh_token: str) -> Tokens:
        subject = self.refresh_tokens.pop(refresh_token, None)
        if subject is None:
            raise GrantError("invalid_grant")
        return await self._tokens(subject)

    async def verify(self, access_token: str) -> Claims:
        return await self.verifier.verify(access_token)

    async def revoke(self, session_id: str) -> None:
        self.revoked.append(session_id)

    async def delete_user(self, subject: str) -> None:
        self.deleted.append(subject)

    async def _tokens(self, subject: str) -> Tokens:
        refresh = f"rt_{uuid4().hex}"
        self.refresh_tokens[refresh] = subject
        token = access_token(subject, signing_key=self.signing_key)
        return Tokens(token, refresh, await self.verify(token))
