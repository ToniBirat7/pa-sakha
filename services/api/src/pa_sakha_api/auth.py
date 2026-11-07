"""Sign-in through WorkOS AuthKit, brokered by our API (ADR 0016, docs/research/09).

Native clients run PKCE in the system browser; our API builds the authorize URL, exchanges the
code, and refreshes, then hands WorkOS's tokens to the device. We store no tokens. Every
request verifies the access token (RS256, issuer, required claims) and then looks the
identity up in our database, so a deleted account stops working at once.
"""

import asyncio
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal, Protocol
from urllib.parse import urlencode, urlsplit
from uuid import UUID

import jwt
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from workos import AsyncWorkOSClient, AuthenticationError, BadRequestError, NotFoundError

from pa_sakha_core.db import sign_ins
from pa_sakha_core.settings import Settings

PROVIDER = "workos"
NativePlatform = Literal["android", "ios", "windows", "macos", "linux"]
MOBILE_PLATFORMS = ("android", "ios")
_PKCE_CHALLENGE = re.compile(r"[A-Za-z0-9_-]{43}")  # base64url SHA-256, RFC 7636 section 4.2
_STATE = re.compile(r"[A-Za-z0-9_-]{16,128}")


class TokenError(Exception):
    """The access token is missing, malformed, expired, or not ours."""


class KeysUnreachableError(Exception):
    """The provider's signing keys could not be fetched: nothing is known about the token."""


# The signing keys are fetched with PyJWT's client, whose defaults are 30 seconds a fetch and
# a new fetch every 300 seconds. Keys change rarely, and a token signed by a key not seen
# yet makes the client fetch again by itself (report 29, D3).
JWKS_TIMEOUT_S = 3
JWKS_KEPT_S = 3600


class GrantError(Exception):
    """The authorization code or refresh token was rejected by the provider."""


class RedirectError(ValueError):
    """The redirect URI is not registered for the platform."""


@dataclass(frozen=True)
class Claims:
    subject: str
    session_id: str
    expires_at: datetime


@dataclass(frozen=True)
class Tokens:
    access_token: str
    refresh_token: str
    claims: Claims


class AuthProvider(Protocol):
    def authorization_url(self, *, redirect_uri: str, code_challenge: str, state: str) -> str: ...

    async def exchange_code(self, *, code: str, code_verifier: str) -> Tokens: ...

    async def refresh(self, refresh_token: str) -> Tokens: ...

    async def verify(self, access_token: str) -> Claims: ...

    async def revoke(self, session_id: str) -> None: ...

    async def delete_user(self, subject: str) -> None: ...


class SigningKeySource(Protocol):
    def get_signing_key_from_jwt(self, token: str) -> Any: ...


def check_redirect_uri(platform: NativePlatform, redirect_uri: str, settings: Settings) -> None:
    """Allow only the registered mobile URI, or loopback `http://127.0.0.1:<port>/callback`."""
    if platform in MOBILE_PLATFORMS:
        if redirect_uri != settings.mobile_redirect_uri:
            raise RedirectError("redirect_uri is not registered for mobile")
        return
    parts = urlsplit(redirect_uri)
    try:
        port = parts.port
    except ValueError as exc:
        raise RedirectError("redirect_uri port is invalid") from exc
    if (
        parts.scheme != "http"
        or parts.netloc != f"127.0.0.1:{port}"
        or port is None
        or not 1024 <= port <= 65535
        or parts.path != "/callback"
        or parts.query
        or parts.fragment
    ):
        raise RedirectError("desktop redirect_uri must be http://127.0.0.1:<port>/callback")


def check_pkce_request(code_challenge: str, state: str) -> None:
    if not _PKCE_CHALLENGE.fullmatch(code_challenge):
        raise ValueError("code_challenge must be a base64url S256 challenge")
    if not _STATE.fullmatch(state):
        raise ValueError("state must be 16-128 base64url characters")


class JwtVerifier:
    """Verifies AuthKit access tokens locally against the JWKS for our client id."""

    def __init__(self, keys: SigningKeySource, issuer: str) -> None:
        self._keys = keys
        self._issuer = issuer

    async def verify(self, access_token: str) -> Claims:
        try:
            # Off the event loop: a JWKS cache miss fetches keys over the network.
            key = await asyncio.to_thread(self._keys.get_signing_key_from_jwt, access_token)
            payload: dict[str, Any] = jwt.decode(
                access_token,
                key.key,
                algorithms=["RS256"],
                issuer=self._issuer,
                options={"require": ["exp", "iat", "sub", "sid"], "verify_aud": False},
                leeway=10,
            )
        except jwt.PyJWKClientConnectionError as exc:
            # Not "invalid token": that would tell every client its session had ended.
            raise KeysUnreachableError(type(exc).__name__) from exc
        except jwt.PyJWTError as exc:
            raise TokenError(str(exc)) from exc
        return Claims(
            subject=str(payload["sub"]),
            session_id=str(payload["sid"]),
            expires_at=datetime.fromtimestamp(int(payload["exp"]), UTC),
        )


class WorkosProvider:
    def __init__(self, settings: Settings, keys: SigningKeySource | None = None) -> None:
        if settings.workos_api_key is None or settings.workos_client_id is None:
            raise ValueError("WorkOS needs PA_SAKHA_WORKOS_API_KEY and PA_SAKHA_WORKOS_CLIENT_ID")
        self._client = AsyncWorkOSClient(
            api_key=settings.workos_api_key.get_secret_value(),
            client_id=settings.workos_client_id,
            request_timeout=10,
        )
        jwks = keys or jwt.PyJWKClient(
            self._client.user_management.get_jwks_url(),
            timeout=JWKS_TIMEOUT_S,
            lifespan=JWKS_KEPT_S,
        )
        self._verifier = JwtVerifier(jwks, settings.workos_issuer)

    def authorization_url(self, *, redirect_uri: str, code_challenge: str, state: str) -> str:
        return self._client.user_management.get_authorization_url(
            provider="authkit",
            redirect_uri=redirect_uri,
            state=state,
            code_challenge=code_challenge,
            code_challenge_method="S256",
        )

    async def exchange_code(self, *, code: str, code_verifier: str) -> Tokens:
        try:
            response = await self._client.user_management.authenticate_with_code(
                code=code, code_verifier=code_verifier
            )
        except (AuthenticationError, BadRequestError) as exc:
            raise GrantError("authorization code rejected") from exc
        return await self._tokens(response.access_token, response.refresh_token)

    async def refresh(self, refresh_token: str) -> Tokens:
        try:
            response = await self._client.user_management.authenticate_with_refresh_token(
                refresh_token=refresh_token
            )
        except (AuthenticationError, BadRequestError) as exc:
            raise GrantError("refresh token rejected") from exc
        return await self._tokens(response.access_token, response.refresh_token)

    async def verify(self, access_token: str) -> Claims:
        return await self._verifier.verify(access_token)

    async def revoke(self, session_id: str) -> None:
        await self._client.user_management.revoke_session(session_id=session_id)

    async def delete_user(self, subject: str) -> None:
        try:
            await self._client.user_management.delete_user(subject)
        except NotFoundError:
            return  # already gone, for example deleted in the WorkOS dashboard

    async def _tokens(self, access_token: str, refresh_token: str) -> Tokens:
        return Tokens(access_token, refresh_token, await self.verify(access_token))


class DevProvider:
    """Local development and tests only: `dev:<subject>` is both code and access token."""

    def authorization_url(self, *, redirect_uri: str, code_challenge: str, state: str) -> str:
        return f"{redirect_uri}?code=dev:local-user&state={state}"

    async def exchange_code(self, *, code: str, code_verifier: str) -> Tokens:
        del code_verifier
        return self._tokens(await self._claims(code))

    async def refresh(self, refresh_token: str) -> Tokens:
        return self._tokens(await self._claims(refresh_token.removeprefix("refresh:")))

    async def verify(self, access_token: str) -> Claims:
        return await self._claims(access_token)

    async def revoke(self, session_id: str) -> None:
        del session_id

    async def delete_user(self, subject: str) -> None:
        del subject

    async def _claims(self, token: str) -> Claims:
        subject = token.removeprefix("dev:")
        if not token.startswith("dev:") or not subject:
            raise TokenError("dev tokens look like dev:<subject>")
        return Claims(subject, f"dev-session-{subject}", datetime.max.replace(tzinfo=UTC))

    def _tokens(self, claims: Claims) -> Tokens:
        return Tokens(f"dev:{claims.subject}", f"refresh:dev:{claims.subject}", claims)


class InviteProvider:
    """Sign-in by a code the founder made (ADR 0039, `pa_sakha_core.db.sign_ins`). The page the
    apps open asks for the code and sends the browser back with a grant in place of an OAuth
    code; the exchange checks the PKCE verifier against the challenge the grant was bound to.
    Identities keep the provider label `workos` (PROVIDER), as dev sign-ins do, so an account
    made in one mode is the same account in another."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession], public_url: str) -> None:
        self._sessions = sessions
        self._page = public_url.rstrip("/") + INVITE_PAGE

    def authorization_url(self, *, redirect_uri: str, code_challenge: str, state: str) -> str:
        query = urlencode(
            {"redirect_uri": redirect_uri, "code_challenge": code_challenge, "state": state}
        )
        return f"{self._page}?{query}"

    async def exchange_code(self, *, code: str, code_verifier: str) -> Tokens:
        issued = await sign_ins.redeem(self._sessions, code, code_verifier)
        if issued is None:
            raise GrantError("invitation grant rejected")
        return self._tokens(issued)

    async def refresh(self, refresh_token: str) -> Tokens:
        issued = await sign_ins.rotate(self._sessions, refresh_token)
        if issued is None:
            raise GrantError("refresh token rejected")
        return self._tokens(issued)

    async def verify(self, access_token: str) -> Claims:
        found = await sign_ins.session_of(self._sessions, access_token)
        if found is None:
            raise TokenError("unknown or expired token")
        return Claims(found.subject, str(found.id), found.expires_at)

    async def revoke(self, session_id: str) -> None:
        try:
            sign_in = UUID(session_id)
        except ValueError:
            return
        await sign_ins.revoke(self._sessions, sign_in)

    async def delete_user(self, subject: str) -> None:
        del subject  # the account's sign-ins went with it (ON DELETE CASCADE)

    @staticmethod
    def _tokens(issued: sign_ins.Issued) -> Tokens:
        session = issued.session
        claims = Claims(session.subject, str(session.id), session.expires_at)
        return Tokens(issued.access_token, issued.refresh_token, claims)


INVITE_PAGE = "/v1/auth/invite"


def create_provider(settings: Settings, sessions: async_sessionmaker[AsyncSession]) -> AuthProvider:
    if settings.auth_mode == "workos":
        return WorkosProvider(settings)
    if settings.auth_mode == "invite":
        return InviteProvider(sessions, settings.public_url)
    return DevProvider()
