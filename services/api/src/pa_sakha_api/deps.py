from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_api.auth import PROVIDER, AuthProvider, TokenError
from pa_sakha_core.db.accounts import find_identity
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import User
from pa_sakha_core.db.session import user_session
from pa_sakha_core.llm.runtime import LlmRuntime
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


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_provider(request: Request) -> AuthProvider:
    return request.app.state.provider


def get_sessions(request: Request) -> async_sessionmaker[AsyncSession]:
    return request.app.state.sessions


def get_keyring(request: Request) -> Keyring:
    return request.app.state.keyring


def get_runtime(request: Request) -> LlmRuntime:
    return request.app.state.runtime


SettingsDep = Annotated[Settings, Depends(get_settings)]
ProviderDep = Annotated[AuthProvider, Depends(get_provider)]
SessionsDep = Annotated[async_sessionmaker[AsyncSession], Depends(get_sessions)]
KeyringDep = Annotated[Keyring, Depends(get_keyring)]
RuntimeDep = Annotated[LlmRuntime, Depends(get_runtime)]


async def current_principal(
    provider: ProviderDep,
    sessions: SessionsDep,
    authorization: Annotated[str | None, Header()] = None,
) -> Principal:
    """Verify the bearer token, then find the account; a deleted account fails here at once."""
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise _unauthorized("missing bearer token")
    try:
        claims = await provider.verify(token)
    except TokenError as exc:
        raise _unauthorized("invalid token") from exc
    user_id = await find_identity(sessions, PROVIDER, claims.subject)
    if user_id is None:
        raise _unauthorized("unknown account")
    async with user_session(sessions, user_id) as session:
        user = await session.get(User, user_id)
    if user is None:
        raise _unauthorized("unknown account")
    adult = user.adult_confirmed_at is not None and user.restricted_at is None
    return Principal(user_id, claims.subject, claims.session_id, adult)


async def adult_principal(principal: Annotated[Principal, Depends(current_principal)]) -> Principal:
    """Every product route needs the 18+ confirmation first (ADR 0011)."""
    if not principal.adult_confirmed:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "adult_confirmation_required")
    return principal


PrincipalDep = Annotated[Principal, Depends(current_principal)]
AdultPrincipalDep = Annotated[Principal, Depends(adult_principal)]
