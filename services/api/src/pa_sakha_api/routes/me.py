"""The signed-in user: status, 18+ confirmation, and account deletion."""

import logging

from fastapi import APIRouter, status
from pydantic import BaseModel
from workos import WorkOSError

from pa_sakha_api.deps import KeyringDep, PrincipalDep, ProviderDep, SessionsDep
from pa_sakha_core.db.accounts import confirm_adult, delete_account

router = APIRouter(prefix="/v1/me", tags=["me"])
log = logging.getLogger(__name__)


class MeOut(BaseModel):
    adult_confirmed: bool


@router.get("")
def me(principal: PrincipalDep) -> MeOut:
    return MeOut(adult_confirmed=principal.adult_confirmed)


@router.post("/adult-confirmation", status_code=status.HTTP_204_NO_CONTENT)
async def adult_confirmation(principal: PrincipalDep, sessions: SessionsDep) -> None:
    await confirm_adult(sessions, principal.user_id)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def delete_me(
    principal: PrincipalDep, sessions: SessionsDep, keyring: KeyringDep, provider: ProviderDep
) -> None:
    """Crypto-shred and delete everything we hold, then remove the WorkOS user.

    Our data is gone before the WorkOS call, so a WorkOS failure never leaves readable data.
    A retrying outbox for the WorkOS side is issue #65.
    """
    await delete_account(sessions, keyring, principal.user_id)
    try:
        await provider.revoke(principal.session_id)
        await provider.delete_user(principal.subject)
    except WorkOSError:
        log.exception("WorkOS cleanup failed after account deletion; retry pending (#65)")
