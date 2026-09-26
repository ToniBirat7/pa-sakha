"""Pilot data access. User-scoped calls take a session from `user_session`; roster and
retention go through the narrow SECURITY DEFINER functions in migration 0005."""

from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID, uuid7

from sqlalchemy import Row, delete, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.events import append_event, read_event_text
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import (
    Event,
    PilotAccessLog,
    PilotCrisisDaily,
    PilotParticipant,
    PilotRitual,
    Ritual,
)

PROVIDER = "telegram"
type Sessions = async_sessionmaker[AsyncSession]
# Events the bot stores. Held messages (crisis or personal) are never sent to a model again.
USER = "pilot:user"
HELD = "pilot:user:held"
BOT = "pilot:bot"
SPEAKERS = {USER: "User", BOT: "Sakha"}


@dataclass(frozen=True)
class RosterEntry:
    user_id: UUID
    telegram_id: int
    timezone: str | None
    active: bool


async def participant(session: AsyncSession, user_id: UUID) -> PilotParticipant:
    """The user's pilot row, created on first contact."""
    await session.execute(insert(PilotParticipant).values(user_id=user_id).on_conflict_do_nothing())
    found = await session.get(PilotParticipant, user_id, populate_existing=True)
    assert found is not None
    return found


async def save_message(
    session: AsyncSession, keyring: Keyring, user_id: UUID, source: str, said: str
) -> None:
    trust = "inferred" if source == BOT else "user_direct"
    await append_event(session, keyring, user_id, source=source, trust=trust, text=said)


async def history(
    session: AsyncSession, keyring: Keyring, user_id: UUID, limit: int = 10
) -> list[tuple[str, str]]:
    """Recent turns a model may see again, oldest first; held messages are left out."""
    events = await session.scalars(
        select(Event)
        .where(Event.user_id == user_id, Event.source.in_(SPEAKERS))
        .order_by(Event.id.desc())  # UUIDv7: creation order, even within one transaction
        .limit(limit)
    )
    turns: list[tuple[str, str]] = []
    for event in reversed(list(events)):
        said = await read_event_text(session, keyring, event.id)
        if said is not None:
            turns.append((SPEAKERS[event.source], said))
    return turns


async def transcript(
    session: AsyncSession, keyring: Keyring, user_id: UUID
) -> list[tuple[datetime, str, str]]:
    events = await session.scalars(select(Event).where(Event.user_id == user_id).order_by(Event.id))
    rows: list[tuple[datetime, str, str]] = []
    for event in events:
        said = await read_event_text(session, keyring, event.id)
        rows.append((event.occurred_at, event.source, said or ""))
    return rows


async def claim_ritual(
    session: AsyncSession, user_id: UUID, local_day: date, ritual: Ritual
) -> bool:
    """Record a prompt as sent; False if today's was already sent (at most once a day)."""
    claimed = await session.scalar(
        insert(PilotRitual)
        .values(user_id=user_id, local_day=local_day, ritual=ritual)
        .on_conflict_do_nothing()
        .returning(PilotRitual.ritual)
    )
    return claimed is not None


async def unclaim_ritual(
    session: AsyncSession, user_id: UUID, local_day: date, ritual: Ritual
) -> None:
    await session.execute(
        delete(PilotRitual).where(
            PilotRitual.user_id == user_id,
            PilotRitual.local_day == local_day,
            PilotRitual.ritual == ritual,
        )
    )


async def mark_replied(
    session: AsyncSession, user_id: UUID, local_day: date, now: datetime
) -> Ritual | None:
    """The latest prompt sent today that is still open, now marked as answered."""
    open_ritual = await session.scalar(
        select(PilotRitual)
        .where(
            PilotRitual.user_id == user_id,
            PilotRitual.local_day == local_day,
            PilotRitual.replied_at.is_(None),
        )
        .order_by(PilotRitual.sent_at.desc())
        .limit(1)
    )
    if open_ritual is None:
        return None
    await session.execute(
        update(PilotRitual)
        .where(
            PilotRitual.user_id == user_id,
            PilotRitual.local_day == local_day,
            PilotRitual.ritual == open_ritual.ritual,
        )
        .values(replied_at=now)
    )
    return open_ritual.ritual  # pyright: ignore[reportReturnType]


async def count_crisis(sessions: async_sessionmaker[AsyncSession], day: date) -> None:
    """One more activation today; nothing that identifies the user or what they said."""
    async with sessions() as session, session.begin():
        upsert = insert(PilotCrisisDaily).values(day=day, activations=1)
        await session.execute(
            upsert.on_conflict_do_update(
                index_elements=[PilotCrisisDaily.day],
                set_={"activations": PilotCrisisDaily.activations + 1},
            )
        )


async def log_access(session: AsyncSession, user_id: UUID, reason: str) -> None:
    session.add(PilotAccessLog(id=uuid7(), user_id=user_id, reason=reason))
    await session.flush()


async def roster(sessions: async_sessionmaker[AsyncSession]) -> list[RosterEntry]:
    async with sessions() as session, session.begin():
        rows = await session.execute(text("SELECT * FROM pilot_roster()"))
        return [RosterEntry(r.user_id, int(r.telegram_id), r.timezone, r.active) for r in rows]


async def retention(
    sessions: async_sessionmaker[AsyncSession],
) -> list[Row[tuple[int, str, int, int]]]:
    async with sessions() as session, session.begin():
        rows = await session.execute(
            text("SELECT week, ritual, sent, replied FROM pilot_retention()")
        )
        return list(rows.tuples())  # pyright: ignore[reportReturnType]
