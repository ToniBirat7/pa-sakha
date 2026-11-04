from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Request, Response, WebSocket, status
from pydantic import AfterValidator
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_api.auth import PROVIDER, AuthProvider, Claims, GrantError, TokenError
from pa_sakha_api.tries import LinkTries
from pa_sakha_api.web_session import (
    CSRF_HEADER,
    SAFE_METHODS,
    SESSION_COOKIE,
    SESSION_SECONDS,
    CookieSealer,
)
from pa_sakha_core.connectors.google import GoogleCalendar
from pa_sakha_core.db.accounts import signed_in_user
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.documents import BlobStore
from pa_sakha_core.links import LinkFetcher
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.safety import visible
from pa_sakha_core.settings import Settings


@dataclass(frozen=True)
class Principal:
    user_id: UUID
    subject: str
    session_id: str
    adult_confirmed: bool


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status.HTTP_401_UNAUTHORIZED, detail, headers={"WWW-Authenticate": "Bearer"}
    )


async def _cookie_claims(
    request: Request, response: Response, provider: AuthProvider, cookies: CookieSealer
) -> Claims:
    session = cookies.open(request.cookies.get(SESSION_COOKIE), SESSION_SECONDS)
    if session is None:
        raise _unauthorized("missing bearer token")
    if request.method not in SAFE_METHODS and request.headers.get(CSRF_HEADER) != "1":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "missing csrf header")
    try:
        return await provider.verify(str(session["access"]))
    except TokenError:
        pass
    try:
        tokens = await provider.refresh(str(session["refresh"]))
    except GrantError as exc:
        cookies.clear(response, SESSION_COOKIE)
        raise _unauthorized("session expired") from exc
    cookies.set(
        response,
        SESSION_COOKIE,
        {"access": tokens.access_token, "refresh": tokens.refresh_token},
        SESSION_SECONDS,
    )
    return tokens.claims


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_provider(request: Request) -> AuthProvider:
    return request.app.state.provider


def get_sessions(request: Request) -> async_sessionmaker[AsyncSession]:
    return request.app.state.sessions


def get_keyring(request: Request) -> Keyring:
    return request.app.state.keyring


def get_blobs(request: Request) -> BlobStore:
    return request.app.state.blobs


def get_link_fetcher(request: Request) -> LinkFetcher:
    return request.app.state.fetch_link


def get_link_tries(request: Request) -> LinkTries:
    return request.app.state.link_tries


def get_cookies(request: Request) -> CookieSealer:
    return request.app.state.cookies


def get_runtime(request: Request) -> LlmRuntime:
    return request.app.state.runtime


def get_google(request: Request) -> GoogleCalendar:
    google: GoogleCalendar | None = request.app.state.google
    if google is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Google Calendar is not set up")
    return google


SettingsDep = Annotated[Settings, Depends(get_settings)]
ProviderDep = Annotated[AuthProvider, Depends(get_provider)]
SessionsDep = Annotated[async_sessionmaker[AsyncSession], Depends(get_sessions)]
KeyringDep = Annotated[Keyring, Depends(get_keyring)]
BlobsDep = Annotated[BlobStore, Depends(get_blobs)]
LinkFetcherDep = Annotated[LinkFetcher, Depends(get_link_fetcher)]
LinkTriesDep = Annotated[LinkTries, Depends(get_link_tries)]
RuntimeDep = Annotated[LlmRuntime, Depends(get_runtime)]
CookiesDep = Annotated[CookieSealer, Depends(get_cookies)]
GoogleDep = Annotated[GoogleCalendar, Depends(get_google)]


async def current_principal(
    request: Request,
    response: Response,
    provider: ProviderDep,
    sessions: SessionsDep,
    cookies: CookiesDep,
    authorization: Annotated[str | None, Header()] = None,
) -> Principal:
    """Verify the bearer token (apps) or the session cookie (web), then find the account; a
    deleted account fails here at once. An expired cookie session is refreshed in place."""
    if authorization is not None:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token:
            raise _unauthorized("missing bearer token")
        try:
            claims = await provider.verify(token)
        except TokenError as exc:
            raise _unauthorized("invalid token") from exc
    else:
        claims = await _cookie_claims(request, response, provider, cookies)
    user = await signed_in_user(sessions, PROVIDER, claims.subject)
    if user is None:
        raise _unauthorized("unknown account")
    adult = user.adult_confirmed_at is not None and user.restricted_at is None
    return Principal(user.id, claims.subject, claims.session_id, adult)


async def adult_principal(principal: Annotated[Principal, Depends(current_principal)]) -> Principal:
    """Every product route needs the 18+ confirmation first (ADR 0011)."""
    if not principal.adult_confirmed:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "adult_confirmation_required")
    return principal


# Close codes for a socket refused at its upgrade, as the HTTP routes' 401 and 403.
SIGN_IN_AGAIN = 4401
NOT_ALLOWED = 4403


async def socket_principal(socket: WebSocket) -> Principal | int:
    """The person on a WebSocket, or the code to close it with (docs/architecture/live-voice.md).
    The phone sends its bearer token; the browser its cookie, taken only from the web app's own
    origin, since another site's page can open a socket with it and a socket carries no CSRF
    header. An expired cookie is not refreshed here (a socket cannot set one): the web app
    reads `GET /v1/me` and opens the socket again."""
    state = socket.app.state
    provider: AuthProvider = state.provider
    authorization = socket.headers.get("authorization")
    try:
        if authorization is not None:
            scheme, _, token = authorization.partition(" ")
            if scheme.lower() != "bearer" or not token:
                return SIGN_IN_AGAIN
            claims = await provider.verify(token)
        else:
            settings: Settings = state.settings
            if socket.headers.get("origin") != settings.web_origin:
                return NOT_ALLOWED
            cookies: CookieSealer = state.cookies
            session = cookies.open(socket.cookies.get(SESSION_COOKIE), SESSION_SECONDS)
            if session is None:
                return SIGN_IN_AGAIN
            claims = await provider.verify(str(session["access"]))
    except TokenError:
        return SIGN_IN_AGAIN
    user = await signed_in_user(state.sessions, PROVIDER, claims.subject)
    if user is None:
        return SIGN_IN_AGAIN
    if user.adult_confirmed_at is None or user.restricted_at is not None:
        return NOT_ALLOWED
    return Principal(user.id, claims.subject, claims.session_id, True)


PrincipalDep = Annotated[Principal, Depends(current_principal)]
AdultPrincipalDep = Annotated[Principal, Depends(adult_principal)]


def _seen(text: str) -> str:
    """What a person typed, without characters nobody can see; nothing left is nothing said."""
    text, _ = visible(text)
    if not text.strip():
        raise ValueError("nothing to read")
    return text


# Text from a person in a request body: cleaned before any route sees it.
Said = Annotated[str, AfterValidator(_seen)]
