"""The signed-in user: status, 18+ confirmation, account deletion, debug sharing and notes
for the team."""

import asyncio
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from pa_sakha_api import workflows
from pa_sakha_api.deps import (
    AdultPrincipalDep,
    BlobsDep,
    KeyringDep,
    MaybeGoogleDep,
    PrincipalDep,
    SessionsDep,
)
from pa_sakha_core import feedback
from pa_sakha_core.connectors import calendar
from pa_sakha_core.db import erasures
from pa_sakha_core.db.accounts import NOTICE_VERSION, confirm_adult, identity_deletion_queued
from pa_sakha_core.db.keyring import rotations
from pa_sakha_core.db.session import user_session
from pa_sakha_core.debug import MAX_DAYS, grant, revoke, sharing

router = APIRouter(prefix="/v1/me", tags=["me"])


class MeOut(BaseModel):
    adult_confirmed: bool


@router.get("")
def me(principal: PrincipalDep) -> MeOut:
    return MeOut(adult_confirmed=principal.adult_confirmed)


class ConfirmationIn(BaseModel):
    """The version of the notice of who reads what that the app showed (ts-core's
    NOTICE_VERSION); 409 when the server's is newer, so the app shows the new one first."""

    notice_version: int = Field(ge=1, le=1000)


@router.post("/adult-confirmation", status_code=status.HTTP_204_NO_CONTENT)
async def adult_confirmation(
    body: ConfirmationIn, principal: PrincipalDep, sessions: SessionsDep
) -> None:
    """18+ and the notice accepted together (ADR 0011, ADR 0039): nothing of the person's is
    collected before both."""
    if body.notice_version != NOTICE_VERSION:
        raise HTTPException(status.HTTP_409_CONFLICT, "notice_changed")
    await confirm_adult(sessions, principal.user_id, notice_version=body.notice_version)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def delete_me(
    principal: PrincipalDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
    blobs: BlobsDep,
    google: MaybeGoogleDep,
) -> None:
    """Crypto-shred and delete everything we hold, then queue the WorkOS user's deletion.

    Our data is gone before WorkOS is asked, so a WorkOS outage never leaves readable data;
    the queued workflow retries until WorkOS confirms (#65). That WorkOS is still to be
    asked is written with the deletion itself, so a sweep queues it when this request ends
    before it could (report 29, L5). The deletion is first put on record outside the
    database, so a restored backup that still holds the account has it deleted again
    (`erasures.replay`).
    """
    owed = (principal.subject, principal.session_id)
    await calendar.let_go(sessions, keyring, google, principal.user_id)
    await erasures.erase(sessions, keyring, blobs, principal.user_id, owed=owed)
    await workflows.forget_owner(principal.user_id)
    try:  # unreadable already; now gone from disk too
        await asyncio.to_thread(blobs.delete_user, principal.user_id)
    finally:  # whatever the disk says: a second try would find no account to act for
        await workflows.enqueue_workos_deletion(principal.subject, principal.session_id)
        await identity_deletion_queued(sessions, principal.subject)


class RotationOut(BaseModel):
    at: datetime
    finished: bool


class SecurityOut(BaseModel):
    """What was done to the person's keys (A-55): each time their content was sealed again
    under a new key. Only the operator starts one; the person sees that it happened."""

    rotations: list[RotationOut]


@router.get("/security")
async def security_log(principal: AdultPrincipalDep, sessions: SessionsDep) -> SecurityOut:
    async with user_session(sessions, principal.user_id) as db:
        done = await rotations(db, principal.user_id)
    return SecurityOut(rotations=[RotationOut(at=r.at, finished=r.finished) for r in done])


class ReadOut(BaseModel):
    operator: str
    reason: str
    at: datetime


class ReplyReportOut(BaseModel):
    id: UUID
    message_id: UUID
    reason: str
    at: datetime
    crisis: bool
    read: bool


class ReportReadOut(BaseModel):
    report_id: UUID | None
    operator: str
    reason: str
    at: datetime


class SharingOut(BaseModel):
    """Debug sharing (#70): until when, how many turns are kept, and every read of them."""

    sharing_until: datetime | None
    captures: int
    reads: list[ReadOut]
    reports: list[ReplyReportOut]
    report_reads: list[ReportReadOut]


class ShareIn(BaseModel):
    days: int = Field(default=7, ge=1, le=MAX_DAYS)


async def _sharing(sessions: SessionsDep, user_id: UUID) -> SharingOut:
    async with user_session(sessions, user_id) as db:
        state = await sharing(db, user_id, datetime.now(UTC))
    return SharingOut(
        sharing_until=state.expires_at,
        captures=state.captures,
        reads=[ReadOut(operator=r.operator, reason=r.reason, at=r.at) for r in state.reads],
        reports=[
            ReplyReportOut(
                id=r.id,
                message_id=r.message_id,
                reason=r.reason,
                at=r.at,
                crisis=r.crisis,
                read=r.read,
            )
            for r in state.reports
        ],
        report_reads=[
            ReportReadOut(report_id=r.report_id, operator=r.operator, reason=r.reason, at=r.at)
            for r in state.report_reads
        ],
    )


@router.get("/debug")
async def debug_sharing(principal: AdultPrincipalDep, sessions: SessionsDep) -> SharingOut:
    return await _sharing(sessions, principal.user_id)


@router.post("/debug")
async def share_for_debugging(
    body: ShareIn, principal: AdultPrincipalDep, sessions: SessionsDep
) -> SharingOut:
    """Keep this user's model turns, sealed with their key, for a bounded window (#70)."""
    async with user_session(sessions, principal.user_id) as db:
        await grant(db, principal.user_id, body.days, datetime.now(UTC))
    return await _sharing(sessions, principal.user_id)


@router.delete("/debug")
async def stop_sharing(principal: AdultPrincipalDep, sessions: SessionsDep) -> SharingOut:
    """Stop sharing and delete every kept turn at once."""
    async with user_session(sessions, principal.user_id) as db:
        await revoke(db, principal.user_id, datetime.now(UTC))
    return await _sharing(sessions, principal.user_id)


class NoteIn(BaseModel):
    text: str = Field(min_length=1, max_length=feedback.MAX_CHARS)


@router.post("/feedback", status_code=status.HTTP_204_NO_CONTENT)
async def tell_the_team(
    body: NoteIn, principal: AdultPrincipalDep, sessions: SessionsDep, keyring: KeyringDep
) -> None:
    """A note for the people who run Sakha (ADR 0039): sealed with the person's key, never
    put before a model, read by hand with `python -m pa_sakha_core.beta feedback`."""
    async with user_session(sessions, principal.user_id) as db:
        try:
            await feedback.send(db, keyring, principal.user_id, body.text, datetime.now(UTC))
        except feedback.TooManyNotesError:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "too_many_notes") from None
        except ValueError:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "empty_note") from None
