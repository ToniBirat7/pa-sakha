"""Brain dump capture (#28): append and acknowledge now, sort in a workflow.

The hot path seals the event and queues the extraction; crisis language is caught here, before
any model call, and answered with the fixed crisis message instead of a queued extraction.
"""

import logging
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from pa_sakha_api import workflows
from pa_sakha_api.deps import AdultPrincipalDep, KeyringDep, Said, SessionsDep
from pa_sakha_core.db.events import append_event
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Direction, Event, Extraction, Item
from pa_sakha_core.db.session import user_session
from pa_sakha_core.dump.extract import (
    CHAT_QUEUED,
    QUEUED,
    ItemContent,
    load_items,
    record_paused,
    record_queued,
    result_of,
    summary,
)
from pa_sakha_core.rituals import mark_engaged
from pa_sakha_core.safety import crisis_message, is_crisis, is_minor_signal
from pa_sakha_core.safety_log import MINOR_REPLY, record_crisis, restrict_minor

log = logging.getLogger(__name__)
router = APIRouter(tags=["dumps"])
DumpStatus = Literal["queued", "done", "held", "paused", "skipped", "failed"]


class DumpIn(BaseModel):
    text: Said = Field(min_length=1, max_length=20_000)
    timezone: str = Field(description="IANA time zone of the device, for example Asia/Kathmandu")
    source: str = Field(default="app", min_length=1, max_length=32, pattern=r"^[a-z0-9_-]+$")
    id: UUID | None = Field(
        default=None,
        description="Made by the client for this capture. Sent again (a retry, an offline "
        "queue), it returns the first capture and stores no second one",
    )

    @field_validator("timezone")
    @classmethod
    def _known_zone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError, ValueError:
            raise ValueError("unknown time zone") from None
        return value


class ItemOut(BaseModel):
    id: UUID
    kind: str
    status: str
    title: str
    person: str | None
    due_at: datetime | None
    all_day: bool
    remind_at: datetime | None
    direction: Direction | None


class DumpOut(BaseModel):
    id: UUID
    status: DumpStatus
    message: str
    items: list[ItemOut] = []


def _item(item: Item, content: ItemContent) -> ItemOut:
    return ItemOut(
        id=item.id,
        kind=item.kind,
        status=item.status,
        title=content.title,
        person=content.person,
        due_at=item.due_at,
        all_day=item.all_day,
        remind_at=item.remind_at,
        direction=item.direction,  # pyright: ignore[reportArgumentType]
    )


@router.post("/v1/dumps", status_code=status.HTTP_202_ACCEPTED)
async def create_dump(
    body: DumpIn, principal: AdultPrincipalDep, sessions: SessionsDep, keyring: KeyringDep
) -> DumpOut:
    crisis = is_crisis(body.text)
    minor = not crisis and is_minor_signal(body.text)
    try:
        async with user_session(sessions, principal.user_id) as session:
            if body.id is not None and (first := await _arrived(session, body.id)):
                return await _again(session, keyring, principal.user_id, first, body.timezone)
            event_id = await append_event(
                session,
                keyring,
                principal.user_id,
                source=body.source,
                trust="user_direct",
                text=body.text,
                client_id=body.id,
            )
            if crisis:
                await record_paused(session, principal.user_id, event_id)
                await record_crisis(session, "dump", "rules")
            if minor:
                await record_paused(session, principal.user_id, event_id, "minor")
                await restrict_minor(session, principal.user_id)
            if not crisis and not minor:
                await record_queued(session, principal.user_id, event_id, body.timezone)
                await mark_engaged(session, principal.user_id, datetime.now(UTC))
    except IntegrityError:  # the same id arrived twice at once: the other arrival stored it
        async with user_session(sessions, principal.user_id) as session:
            first = await _arrived(session, body.id) if body.id is not None else None
            if first is None:
                raise
            return await _again(session, keyring, principal.user_id, first, body.timezone)
    if crisis:
        return DumpOut(id=event_id, status="paused", message=crisis_message(None))
    if minor:
        return DumpOut(id=event_id, status="paused", message=MINOR_REPLY)
    try:
        await workflows.enqueue_extraction(principal.user_id, event_id, body.timezone)
    except Exception as exc:
        # Kept, and recorded as owed a sorting: the replay sweep queues it (report 29, L3).
        log.error("a capture's sorting was not queued: %s", type(exc).__name__)
    return DumpOut(id=event_id, status="queued", message="Got it.")


@router.get("/v1/dumps/{event_id}")
async def get_dump(
    event_id: UUID, principal: AdultPrincipalDep, sessions: SessionsDep, keyring: KeyringDep
) -> DumpOut:
    async with user_session(sessions, principal.user_id) as session:
        if await session.get(Event, event_id) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "dump not found")
        return await _state(session, keyring, principal.user_id, event_id)


async def _arrived(session: AsyncSession, client_id: UUID) -> UUID | None:
    """The capture a client already sent under this id, if any (row-level security keeps it
    to the caller's own)."""
    return await session.scalar(select(Event.id).where(Event.client_id == client_id))


async def _again(
    session: AsyncSession, keyring: Keyring, user_id: UUID, event_id: UUID, timezone: str
) -> DumpOut:
    """A capture that arrived before: its state now. If the first arrival stored it and died
    before queuing the sort, this one queues it (once per capture, by the workflow's id)."""
    state = await _state(session, keyring, user_id, event_id)
    if state.status == "queued":
        await workflows.enqueue_extraction(user_id, event_id, timezone)
    return state


async def _state(session: AsyncSession, keyring: Keyring, user_id: UUID, event_id: UUID) -> DumpOut:
    row = await session.get(Extraction, event_id)
    items = await load_items(session, keyring, user_id, event_id=event_id)
    if row is None or (row.status == "held" and row.reason in (QUEUED, CHAT_QUEUED)):
        return DumpOut(id=event_id, status="queued", message="Got it.")
    result = result_of(row)
    if result.status == "paused":
        message = MINOR_REPLY if result.reason == "minor" else crisis_message(None)
    else:
        message = summary(result)
    return DumpOut(
        id=event_id,
        status=result.status,
        message=message,
        items=[_item(item, content) for item, content in items],
    )


@router.get("/v1/items")
async def open_items(
    principal: AdultPrincipalDep, sessions: SessionsDep, keyring: KeyringDep
) -> list[ItemOut]:
    async with user_session(sessions, principal.user_id) as session:
        items = await load_items(session, keyring, principal.user_id)
    return [_item(item, content) for item, content in items]
