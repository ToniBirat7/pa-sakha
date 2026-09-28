"""The signed-in user: status, 18+ confirmation, and account deletion."""

from fastapi import APIRouter, status
from pydantic import BaseModel

from pa_sakha_api import workflows
from pa_sakha_api.deps import KeyringDep, PrincipalDep, SessionsDep
from pa_sakha_core.db.accounts import confirm_adult, delete_account

router = APIRouter(prefix="/v1/me", tags=["me"])


class MeOut(BaseModel):
    adult_confirmed: bool


@router.get("")
def me(principal: PrincipalDep) -> MeOut:
    return MeOut(adult_confirmed=principal.adult_confirmed)


@router.post("/adult-confirmation", status_code=status.HTTP_204_NO_CONTENT)
async def adult_confirmation(principal: PrincipalDep, sessions: SessionsDep) -> None:
    await confirm_adult(sessions, principal.user_id)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def delete_me(principal: PrincipalDep, sessions: SessionsDep, keyring: KeyringDep) -> None:
    """Crypto-shred and delete everything we hold, then queue the WorkOS user's deletion.

    Our data is gone before WorkOS is asked, so a WorkOS outage never leaves readable data;
    the queued workflow retries until WorkOS confirms (#65).
    """
    await delete_account(sessions, keyring, principal.user_id)
    await workflows.enqueue_workos_deletion(principal.subject, principal.session_id)
