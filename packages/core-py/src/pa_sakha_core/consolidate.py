"""Nightly consolidation (#31, research 03 section 8.3): once per user per local night, only
after activity.

A run lints memory (facts past their end date, conflicts waiting for the user, entities no
fact mentions any more), recompiles the pages whose facts changed, and records counts only,
so profile churn per night can be tracked. It never deletes or rewrites a fact: automated
writers only add, reinforce, supersede or flag (ADR 0006).
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID, uuid7
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import ConsolidationRun, Entity, Fact
from pa_sakha_core.db.session import user_session
from pa_sakha_core.memory.pages import compile_pages

NIGHT_FROM, NIGHT_TO = time(2, 0), time(5, 0)  # local time; the sweep adds jitter by user


@dataclass(frozen=True)
class RosterRow:
    user_id: UUID
    timezone: str
    last_activity: datetime | None
    last_run_day: date | None
    last_run_at: datetime | None


@dataclass(frozen=True)
class Run:
    pages_changed: int
    pages_removed: int
    lines_changed: int
    facts_expired: int
    conflicts: int
    orphans: int


async def roster(sessions: async_sessionmaker[AsyncSession]) -> list[RosterRow]:
    async with sessions() as db:
        rows = await db.execute(text("SELECT * FROM consolidation_roster()"))
        return [RosterRow(*row) for row in rows]


def _slot(user_id: UUID) -> int:
    """Minutes into the night window for this user, so runs spread instead of all at 02:00;
    the window stays open at least half an hour after the latest slot."""
    return user_id.int % 150


def due_night(row: RosterRow, now: datetime) -> date | None:
    """The local day to consolidate now, or None: inside the user's night window, after their
    slot, not yet run that day, and only if something happened since the last run."""
    local = now.astimezone(ZoneInfo(row.timezone))
    start = datetime.combine(local.date(), NIGHT_FROM, local.tzinfo)
    start += timedelta(minutes=_slot(row.user_id))
    if not start <= local < datetime.combine(local.date(), NIGHT_TO, local.tzinfo):
        return None
    if row.last_run_day == local.date() or row.last_activity is None:
        return None
    if row.last_run_at is not None and row.last_activity <= row.last_run_at:
        return None
    return local.date()


async def consolidate(
    sessions: async_sessionmaker[AsyncSession],
    keyring: Keyring,
    user_id: UUID,
    local_day: date,
    now: datetime | None = None,
) -> Run | None:
    """One night's run; None if this day already ran (the unique claim makes it once only)."""
    now = now or datetime.now(UTC)
    async with user_session(sessions, user_id) as db:
        run_id = await db.scalar(
            pg_insert(ConsolidationRun)
            .values(id=uuid7(), user_id=user_id, local_day=local_day, started_at=now)
            .on_conflict_do_nothing(constraint="uq_consolidation_once_a_day")
            .returning(ConsolidationRun.id)
        )
        if run_id is None:
            return None
        expired = await db.scalar(
            select(func.count())
            .select_from(Fact)
            .where(Fact.status == "active", Fact.valid_to.is_not(None), Fact.valid_to <= now)
        )
        conflicts = await db.scalar(
            select(func.count()).select_from(Fact).where(Fact.status == "conflict")
        )
        mentioned = select(Fact.id).where(
            or_(Fact.subject_entity_id == Entity.id, Fact.object_entity_id == Entity.id)
        )
        orphans = await db.scalar(
            select(func.count()).select_from(Entity).where(~mentioned.exists())
        )
        compiled = await compile_pages(db, keyring, user_id, now)
        run = Run(
            compiled.changed,
            compiled.removed,
            compiled.lines,
            expired or 0,
            conflicts or 0,
            orphans or 0,
        )
        row = await db.get_one(ConsolidationRun, run_id)
        row.finished_at = datetime.now(UTC)
        row.pages_changed, row.pages_removed = run.pages_changed, run.pages_removed
        row.lines_changed, row.facts_expired = run.lines_changed, run.facts_expired
        row.conflicts, row.orphans = run.conflicts, run.orphans
    return run
