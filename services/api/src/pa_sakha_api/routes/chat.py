"""Talking to Sakha (#86). The turn logic, with its safety order, is `pa_sakha_core.chat`."""

import asyncio
import logging
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID, uuid7
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from opentelemetry import trace
from pydantic import BaseModel, Field, field_validator

from pa_sakha_api import workflows
from pa_sakha_api.deps import AdultPrincipalDep, KeyringDep, RuntimeDep, Said, SessionsDep
from pa_sakha_api.routes.approvals import ActionCard
from pa_sakha_api.turns import TooManyTurnsError, Turns, watch
from pa_sakha_core.agent.guard import pending_actions
from pa_sakha_core.chat import (
    DISCLOSURE,
    TurnResult,
    citations_of,
    history,
    keep_heard,
    take_turn,
)
from pa_sakha_core.db.models import ReportReason
from pa_sakha_core.db.session import user_session
from pa_sakha_core.debug import AlreadyReportedError, report_reply, withdraw_report
from pa_sakha_core.rituals import mark_engaged
from pa_sakha_core.safety import is_crisis
from pa_sakha_core.shown import Say

log = logging.getLogger(__name__)

router = APIRouter(tags=["chat"])


class TurnIn(BaseModel):
    text: Said = Field(min_length=1, max_length=8_000)
    timezone: str = Field(description="IANA time zone of the device")
    forwarded: str | None = Field(
        default=None, max_length=50_000, description="Pasted or forwarded content, untrusted"
    )
    id: UUID | None = Field(
        default=None,
        description="Made by the client for this message. Sent again (a retry after no "
        "answer), it returns the first reply and starts no second turn",
    )
    spoken: bool = Field(
        default=False,
        description="Said aloud, and the reply is read out: Sakha answers in a few short "
        "sentences with no list or markdown",
    )

    @field_validator("timezone")
    @classmethod
    def _known_zone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError, ValueError:
            raise ValueError("unknown time zone") from None
        return value


class StreamedTurnIn(TurnIn):
    id: UUID = Field(  # pyright: ignore[reportIncompatibleVariableOverride]
        description="Made by the client for this message. When the stream is lost, sending "
        "the message again under this id to /v1/chat returns the reply and starts no second turn"
    )


class CitationOut(BaseModel):
    fact_id: UUID
    subject: str
    predicate: str
    value: str


class TurnOut(BaseModel):
    reply: str
    disclosure: str | None
    crisis: bool
    held: bool
    citations: list[CitationOut]
    approvals: list[ActionCard]
    provider_data: bool = Field(
        default=False,
        description="The reply holds a connected provider's data (the calendar): a voice that "
        "trains on what it gets must not say it (report 47)",
    )


class MessageOut(BaseModel):
    id: UUID
    role: str
    kind: str
    at: datetime
    text: str
    cited: list[UUID]
    citations: list[CitationOut] = Field(
        description="The cited facts as the reply showed them; a fact deleted since is left out"
    )
    nudge_id: UUID | None
    disclosed: bool
    disclosure: str | None = Field(description="The AI notice this reply carried, if it did")
    crisis: bool
    provider_data: bool = Field(
        description="The reply read a connected provider's data: say it with the device's voice"
    )


class ReportIn(BaseModel):
    reason: ReportReason
    note: str | None = Field(default=None, max_length=500)


class ReportOut(BaseModel):
    id: UUID


class HeardIn(BaseModel):
    said: str = Field(
        min_length=1,
        max_length=20_000,
        description="The reply's words as the device read them aloud, up to where it stopped",
    )


@router.post("/v1/chat/{message_id}/report", status_code=status.HTTP_201_CREATED)
async def report_message(
    message_id: UUID,
    body: ReportIn,
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
) -> ReportOut:
    """Report one Sakha reply. Consent covers that reply and the person's note only."""
    async with user_session(sessions, principal.user_id) as db:
        try:
            report_id = await report_reply(
                db, keyring, principal.user_id, message_id, body.reason, body.note
            )
        except AlreadyReportedError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from None
    if report_id is None:
        raise HTTPException(status_code=404, detail="reply not found")
    trace.get_current_span().set_attribute("pa_sakha.report_reason", body.reason)
    return ReportOut(id=report_id)


@router.delete("/v1/chat/{message_id}/report", status_code=status.HTTP_204_NO_CONTENT)
async def withdraw_message_report(
    message_id: UUID, principal: AdultPrincipalDep, sessions: SessionsDep
) -> None:
    async with user_session(sessions, principal.user_id) as db:
        if not await withdraw_report(db, principal.user_id, message_id):
            raise HTTPException(status_code=404, detail="report not found")


@router.post("/v1/chat/{said_id}/heard", status_code=status.HTTP_204_NO_CONTENT)
async def heard_of_reply(
    said_id: UUID,
    body: HeardIn,
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
) -> None:
    """How much of the spoken reply to the person's message `said_id` (the id the client made
    for it) they heard before they talked over it or stopped it."""
    async with user_session(sessions, principal.user_id) as db:
        kept = await keep_heard(db, keyring, principal.user_id, said_id, body.said)
    if kept is None:
        raise HTTPException(status_code=404, detail="no reply to that message")
    if kept is False:
        raise HTTPException(status_code=422, detail="those are not words of the reply")
    trace.get_current_span().set_attribute("pa_sakha.heard_share", round(kept, 2))


async def run_turn(
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
    runtime: RuntimeDep,
    text: str,
    timezone: str,
    forwarded: str | None = None,
    *,
    tainted: bool = False,
    client_id: UUID | None = None,
    say: Say | None = None,
    spoken: bool = False,
    read: bool = True,
    provider_data: bool = False,
) -> TurnOut:
    """One turn from something the person said, typed or picked on a question card; `read`
    false keeps a tapped answer out of the stretch read into memory, and `provider_data`
    marks an answer to a card asked after the calendar was read."""
    result = await take_turn(
        runtime, sessions, keyring, principal.user_id, text, timezone,
        forwarded=forwarded, tainted=tainted, client_id=client_id, say=say, spoken=spoken,
        read=read, provider_data=provider_data,
    )  # fmt: skip
    if result.to_read is not None and workflows.running():
        try:
            await workflows.enqueue_stretch(principal.user_id, result.to_read, timezone)
        except Exception as exc:
            # The message keeps `to_read`: the next message's wait, or Talk, reads it.
            log.error("a chat stretch's reading was not queued: %s", type(exc).__name__)
    if result.retry and workflows.running():  # every model was busy: answer it later
        minute = int(datetime.now(UTC).timestamp() // 60)
        try:
            await workflows.enqueue_late_answer(principal.user_id, timezone, str(minute))
        except Exception as exc:  # the hold is stored and shown; an error-level line is seen
            log.error("a held message's late answer was not queued: %s", type(exc).__name__)
    if result.memory_changed and workflows.running():  # best effort: the next turn can wait
        try:
            await workflows.enqueue_warm(principal.user_id, client_id or uuid7())
        except Exception as exc:
            log.warning("warming after a turn was not queued: %s", type(exc).__name__)
    return await turn_out(sessions, keyring, principal.user_id, result)


async def turn_out(
    sessions: SessionsDep, keyring: KeyringDep, user_id: UUID, result: TurnResult
) -> TurnOut:
    """A turn's result as the API answers it, with the approval cards it raised."""
    async with user_session(sessions, user_id) as db:
        await mark_engaged(db, user_id, datetime.now(UTC))
        cards = [c for c in await pending_actions(db, keyring, user_id) if c.id in result.approvals]
    return TurnOut(
        reply=result.reply,
        disclosure=result.disclosure,
        crisis=result.crisis,
        held=result.held,
        citations=[CitationOut(**asdict(c)) for c in result.citations],
        approvals=[ActionCard(**asdict(c)) for c in cards],
        provider_data=result.provider_data,
    )


def _too_many() -> HTTPException:
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        "Sakha is still answering your last messages. Try again in a moment.",
        headers={"retry-after": "5"},
    )


@router.post("/v1/chat", responses={429: {"description": "Too many turns running at once"}})
async def chat(
    body: TurnIn,
    request: Request,
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
    runtime: RuntimeDep,
) -> TurnOut:
    turns: Turns = request.app.state.turns
    try:
        _, turn = turns.start(
            principal.user_id,
            lambda _say: run_turn(
                principal, sessions, keyring, runtime, body.text, body.timezone, body.forwarded,
                client_id=body.id, spoken=body.spoken,
            ),
            urgent=_in_crisis(body.text, body.forwarded),
        )  # fmt: skip
    except TooManyTurnsError:
        raise _too_many() from None
    # Shielded: a client that leaves stops waiting, and the turn runs on to store its reply.
    return await asyncio.shield(turn)


def _in_crisis(text: str, forwarded: str | None) -> bool:
    """Crisis words, which are answered past the cap on turns at once (`Turns.start`)."""
    return is_crisis(text) or (forwarded is not None and is_crisis(forwarded))


@router.post(
    "/v1/chat/stream",
    response_class=StreamingResponse,
    responses={
        200: {
            "content": {"text/event-stream": {}},
            "description": "Server-sent events. `text` adds to the reply being written and "
            "`restart` withdraws what was shown; `done` carries a TurnOut whose reply replaces "
            "what was shown; `failed` ends a turn that broke. The turn runs to its end when "
            "the client leaves.",
        },
        429: {"description": "Too many turns running at once"},
    },
)
async def chat_stream(
    body: StreamedTurnIn,
    request: Request,
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
    runtime: RuntimeDep,
) -> StreamingResponse:
    turns: Turns = request.app.state.turns
    try:
        said, turn = turns.start(
            principal.user_id,
            lambda say: run_turn(
                principal, sessions, keyring, runtime, body.text, body.timezone, body.forwarded,
                client_id=body.id, say=say, spoken=body.spoken,
            ),
            urgent=_in_crisis(body.text, body.forwarded),
        )  # fmt: skip
    except TooManyTurnsError:
        raise _too_many() from None
    return StreamingResponse(
        watch(said, turn),
        media_type="text/event-stream",
        # no-transform and the nginx header: a proxy must pass each event on as it comes
        headers={"cache-control": "no-store, no-transform", "x-accel-buffering": "no"},
    )


@router.get("/v1/chat")
async def conversation(
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    before: UUID | None = None,
) -> list[MessageOut]:
    """The latest messages, oldest first; `before` is a message's id and gives the ones just
    older than it, so a client can read back as far as the conversation goes."""
    async with user_session(sessions, principal.user_id) as db:
        messages = await history(db, keyring, principal.user_id, limit, before)
        cites = await citations_of(db, keyring, principal.user_id, messages)
    return [
        MessageOut(
            id=m.id,
            role=m.role,
            kind=m.kind,
            at=m.at,
            text=m.content.text,
            cited=m.content.cited,
            citations=[CitationOut(**asdict(cites[i])) for i in m.content.cited if i in cites],
            nudge_id=m.content.nudge_id,
            disclosed=m.disclosed,
            disclosure=DISCLOSURE if m.disclosed else None,
            crisis=m.crisis,
            provider_data=m.role == "assistant" and m.content.theirs_to_hear,
        )
        for m in messages
    ]
