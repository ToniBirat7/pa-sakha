"""Native sign-in brokered for Android and desktop clients (ADR 0016, docs/research/09)."""

import hmac
import secrets
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from pa_sakha_api.auth import (
    PROVIDER,
    GrantError,
    NativePlatform,
    RedirectError,
    Tokens,
    check_pkce_request,
    check_redirect_uri,
)
from pa_sakha_api.deps import (
    CookiesDep,
    KeyringDep,
    PrincipalDep,
    ProviderDep,
    SessionsDep,
    SettingsDep,
)
from pa_sakha_api.web_session import (
    FLOW_COOKIE,
    FLOW_SECONDS,
    SESSION_COOKIE,
    SESSION_SECONDS,
    pkce_pair,
    safe_next,
)
from pa_sakha_core.db.accounts import account_for_identity, find_identity
from pa_sakha_core.db.devices import touch_device
from pa_sakha_core.db.models import User
from pa_sakha_core.db.session import user_session

router = APIRouter(prefix="/v1/auth", tags=["auth"])
FLOW_PATH = "/v1/auth/web"


class AuthorizeIn(BaseModel):
    platform: NativePlatform
    redirect_uri: str = Field(max_length=200)
    code_challenge: str
    state: str


class AuthorizeOut(BaseModel):
    url: str


class TokenIn(BaseModel):
    platform: NativePlatform
    code: str = Field(min_length=1, max_length=512)
    code_verifier: str = Field(pattern=r"^[A-Za-z0-9._~-]{43,128}$")  # RFC 7636 section 4.1
    device_id: UUID | None = None


class SessionOut(BaseModel):
    access_token: str
    refresh_token: str
    expires_at: datetime


class TokenOut(SessionOut):
    device_id: UUID
    adult_confirmed: bool


class RefreshIn(BaseModel):
    refresh_token: str = Field(min_length=1, max_length=2048)


def _rejected(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail)


@router.post("/native/authorize")
def authorize(body: AuthorizeIn, provider: ProviderDep, settings: SettingsDep) -> AuthorizeOut:
    try:
        check_redirect_uri(body.platform, body.redirect_uri, settings)
        check_pkce_request(body.code_challenge, body.state)
    except (RedirectError, ValueError) as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    url = provider.authorization_url(
        redirect_uri=body.redirect_uri, code_challenge=body.code_challenge, state=body.state
    )
    return AuthorizeOut(url=url)


@router.post("/native/token")
async def token(
    body: TokenIn, provider: ProviderDep, sessions: SessionsDep, keyring: KeyringDep
) -> TokenOut:
    """Exchange the code; the first sign-in creates the account and its data key."""
    try:
        tokens = await provider.exchange_code(code=body.code, code_verifier=body.code_verifier)
    except GrantError as exc:
        raise _rejected("invalid_grant") from exc
    account = await account_for_identity(sessions, keyring, PROVIDER, tokens.claims.subject)
    async with user_session(sessions, account.user_id) as session:
        device_id = await touch_device(session, account.user_id, body.device_id, body.platform)
        user = await session.get_one(User, account.user_id)
        adult = user.adult_confirmed_at is not None
    return TokenOut(**_session(tokens).model_dump(), device_id=device_id, adult_confirmed=adult)


@router.post("/native/refresh")
async def refresh(body: RefreshIn, provider: ProviderDep, sessions: SessionsDep) -> SessionOut:
    """Rotate tokens; refused once the account is deleted, even if WorkOS would allow it."""
    try:
        tokens = await provider.refresh(body.refresh_token)
    except GrantError as exc:
        raise _rejected("invalid_grant") from exc
    if await find_identity(sessions, PROVIDER, tokens.claims.subject) is None:
        await provider.revoke(tokens.claims.session_id)
        raise _rejected("unknown account")
    return _session(tokens)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    principal: PrincipalDep, provider: ProviderDep, cookies: CookiesDep, response: Response
) -> None:
    await provider.revoke(principal.session_id)
    cookies.clear(response, SESSION_COOKIE)


@router.get("/web/login")
def web_login(
    provider: ProviderDep, settings: SettingsDep, cookies: CookiesDep, next: str = "/"
) -> RedirectResponse:
    verifier, challenge = pkce_pair()
    state = secrets.token_urlsafe(24)
    url = provider.authorization_url(
        redirect_uri=settings.web_redirect_uri, code_challenge=challenge, state=state
    )
    response = RedirectResponse(url, status_code=status.HTTP_302_FOUND)
    flow = {"verifier": verifier, "state": state, "next": safe_next(next)}
    cookies.set(response, FLOW_COOKIE, flow, FLOW_SECONDS, path=FLOW_PATH)
    return response


@router.get("/web/callback")
async def web_callback(
    request: Request,
    provider: ProviderDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
    settings: SettingsDep,
    cookies: CookiesDep,
    code: str = "",
    state: str = "",
) -> RedirectResponse:
    """Check `state`, exchange the code, and start the browser session."""
    flow = cookies.open(request.cookies.get(FLOW_COOKIE), FLOW_SECONDS)
    if flow is None or not state or not hmac.compare_digest(str(flow["state"]), state):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "sign-in expired; start again")
    try:
        tokens = await provider.exchange_code(code=code, code_verifier=str(flow["verifier"]))
    except GrantError as exc:
        raise _rejected("invalid_grant") from exc
    await account_for_identity(sessions, keyring, PROVIDER, tokens.claims.subject)
    response = RedirectResponse(
        settings.web_origin + safe_next(str(flow["next"])), status_code=status.HTTP_302_FOUND
    )
    cookies.clear(response, FLOW_COOKIE, path=FLOW_PATH)
    cookies.set(
        response,
        SESSION_COOKIE,
        {"access": tokens.access_token, "refresh": tokens.refresh_token},
        SESSION_SECONDS,
    )
    return response


def _session(tokens: Tokens) -> SessionOut:
    return SessionOut(
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        expires_at=tokens.claims.expires_at,
    )
