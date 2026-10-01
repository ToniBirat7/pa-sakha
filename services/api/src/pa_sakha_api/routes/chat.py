"""Talking to Sakha (#86). The turn logic, with its safety order, is `pa_sakha_core.chat`."""

from dataclasses import asdict
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field, field_validator

from pa_sakha_api import workflows
from pa_sakha_api.deps import AdultPrincipalDep, KeyringDep, RuntimeDep, Said, SessionsDep
from pa_sakha_api.routes.approvals import ActionCard
from pa_sakha_core.agent.guard import pending_actions
from pa_sakha_core.chat import history, take_turn
from pa_sakha_core.db.session import user_session
from pa_sakha_core.rituals import mark_engaged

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

    @field_validator("timezone")
    @classmethod
    def _known_zone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError, ValueError:
            raise ValueError("unknown time zone") from None
        return value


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


class MessageOut(BaseModel):
    id: UUID
    role: str
    kind: str
    at: datetime
    text: str
    cited: list[UUID]
    nudge_id: UUID | None
    disclosed: bool
    crisis: bool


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
) -> TurnOut:
    """One turn from something the person said, typed or picked on a question card."""
    result = await take_turn(
        runtime, sessions, keyring, principal.user_id, text, timezone,
        forwarded=forwarded, tainted=tainted, client_id=client_id,
    )  # fmt: skip
    if result.retry and workflows.running():  # every model was busy: answer it later
        minute = int(datetime.now(UTC).timestamp() // 60)
        await workflows.enqueue_late_answer(principal.user_id, timezone, str(minute))
    async with user_session(sessions, principal.user_id) as db:
        await mark_engaged(db, principal.user_id, datetime.now(UTC))
        cards = [
            c
            for c in await pending_actions(db, keyring, principal.user_id)
            if c.id in result.approvals
        ]
    return TurnOut(
        reply=result.reply,
        disclosure=result.disclosure,
        crisis=result.crisis,
        held=result.held,
        citations=[CitationOut(**asdict(c)) for c in result.citations],
        approvals=[ActionCard(**asdict(c)) for c in cards],
    )


@router.post("/v1/chat")
async def chat(
    body: TurnIn,
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
    runtime: RuntimeDep,
) -> TurnOut:
    return await run_turn(
        principal, sessions, keyring, runtime, body.text, body.timezone, body.forwarded,
        client_id=body.id,
    )  # fmt: skip


@router.get("/v1/chat")
async def conversation(
    principal: AdultPrincipalDep,
    sessions: SessionsDep,
    keyring: KeyringDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[MessageOut]:
    async with user_session(sessions, principal.user_id) as db:
        messages = await history(db, keyring, principal.user_id, limit)
    return [
        MessageOut(
            id=m.id,
            role=m.role,
            kind=m.kind,
            at=m.at,
            text=m.content.text,
            cited=m.content.cited,
            nudge_id=m.content.nudge_id,
            disclosed=m.disclosed,
            crisis=m.crisis,
        )
        for m in messages
    ]
