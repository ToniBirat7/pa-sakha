"""The warm path for one captured event (#28, system design 4.1 and 4.4).

Screens run before any model call: crisis language pauses extraction, intimate topics route
to zero-data-retention models only (and are held while none exists). The model's output is
checked before anything is stored: every entry must quote the dump, dates must parse, and
facts go through the memory write gate at `inferred` trust. Items, facts and the extraction
record are written in one transaction, so a retry either finds the record or starts clean.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from typing import cast
from uuid import UUID, uuid7
from zoneinfo import ZoneInfo

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.events import read_event_text
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Event, Extraction, ExtractionStatus, Item, ItemKind
from pa_sakha_core.db.session import user_session
from pa_sakha_core.dump.schema import DumpExtraction, build_prompt, extract_agent
from pa_sakha_core.llm.router import NoZdrRouteError
from pa_sakha_core.llm.runtime import BudgetExceededError, LlmRuntime
from pa_sakha_core.memory.gate import SELF, USER_TRUST, Candidate, FactContent
from pa_sakha_core.memory.store import Sealer, remember, resolve_entity
from pa_sakha_core.memory.text import normalize
from pa_sakha_core.safety import is_crisis, is_personal

COUNTS: tuple[str, ...] = ("tasks", "reminders", "commitments", "notes", "facts", "dropped")


class ItemContent(BaseModel):
    """The sealed part of an item."""

    title: str
    quote: str
    person: str | None = None


@dataclass(frozen=True)
class Result:
    status: ExtractionStatus
    reason: str | None
    counts: dict[str, int]


def quoted(quote: str, text: str) -> bool:
    """The entry's quote appears in the dump, so the model did not invent it."""
    wanted = normalize(quote)
    return bool(wanted) and wanted in normalize(text)


def local_due(value: str | None, zone: ZoneInfo) -> tuple[datetime | None, bool]:
    """A model date ("2026-09-27" or "2026-09-27T09:00", local) as UTC, and whether all-day."""
    if not value:
        return None, False
    try:
        day = date.fromisoformat(value)
    except ValueError:
        pass
    else:
        return datetime.combine(day, time(), zone).astimezone(UTC), True
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return None, False
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=zone)
    return moment.astimezone(UTC), False


def summary(result: Result) -> str:
    """The short acknowledgement after sorting, for example "Got it: 2 tasks, 1 reminder."."""
    if result.status != "done":
        return "Got it. Saved as you said it."
    parts = [
        f"{n} {label if n == 1 else label + 's'}"
        for key, label in (
            ("tasks", "task"),
            ("reminders", "reminder"),
            ("commitments", "commitment"),
            ("notes", "note"),
        )
        if (n := result.counts[key])
    ]
    return f"Got it: {', '.join(parts)}." if parts else "Got it. Nothing to sort out."


def result_of(row: Extraction) -> Result:
    counts = {key: cast(int, getattr(row, key)) for key in COUNTS}
    return Result(cast(ExtractionStatus, row.status), row.reason, counts)


async def record_status(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, event_id: UUID,
    status: ExtractionStatus, reason: str,
) -> Result:  # fmt: skip
    async with user_session(sessions, user_id) as session:
        row = Extraction(event_id=event_id, user_id=user_id, status=status, reason=reason)
        session.add(row)
        await session.flush()
    return Result(status, reason, dict.fromkeys(COUNTS, 0))


async def load_items(
    session: AsyncSession, keyring: Keyring, user_id: UUID, *, event_id: UUID | None = None
) -> list[tuple[Item, ItemContent]]:
    """Open items, oldest first, or every item made from one event."""
    query = select(Item).where(Item.user_id == user_id).order_by(Item.created_at, Item.id)
    query = (
        query.where(Item.source_event_id == event_id)
        if event_id
        else query.where(Item.status == "open")
    )
    sealer = Sealer(session, keyring, user_id)
    return [
        (item, await sealer.open(ItemContent, "items", item.id, item.content))
        for item in await session.scalars(query)
    ]


async def record_paused(session: AsyncSession, user_id: UUID, event_id: UUID) -> None:
    """Crisis language on the hot path: nothing is sorted or scheduled (crisis protocol)."""
    session.add(Extraction(event_id=event_id, user_id=user_id, status="paused", reason="crisis"))
    await session.flush()


async def extract_event(
    runtime: LlmRuntime,
    sessions: async_sessionmaker[AsyncSession],
    keyring: Keyring,
    user_id: UUID,
    event_id: UUID,
    timezone: str,
) -> Result:
    """Sort one captured event into items and facts; safe to call again for the same event."""
    zone = ZoneInfo(timezone)
    async with user_session(sessions, user_id) as session:
        if (done := await session.get(Extraction, event_id)) is not None:
            return result_of(done)
        event = await session.get(Event, event_id)
        if event is None:
            return Result("skipped", "missing_event", dict.fromkeys(COUNTS, 0))
        text = await read_event_text(session, keyring, event_id) or ""
        trust, spoken_at = event.trust, event.occurred_at
    if trust not in USER_TRUST:
        # Connector and forwarded content get the quarantined reader (ADR 0010), not this.
        return await record_status(sessions, user_id, event_id, "skipped", "untrusted_source")
    if is_crisis(text):
        return await record_status(sessions, user_id, event_id, "paused", "crisis")
    try:
        run = await runtime.run(
            extract_agent(),
            build_prompt(text, spoken_at.astimezone(zone)),
            user_id=user_id,
            tier="fast",
            intimate=is_personal(text),
        )
    except NoZdrRouteError:
        return await record_status(sessions, user_id, event_id, "held", "no_zdr_route")
    except BudgetExceededError:
        return await record_status(sessions, user_id, event_id, "held", "budget")
    async with user_session(sessions, user_id) as session:
        counts = await _apply(session, keyring, user_id, event_id, text, zone, run.output)
        session.add(Extraction(event_id=event_id, user_id=user_id, status="done", **counts))
        await session.flush()
    return Result("done", None, counts)


async def _apply(
    session: AsyncSession, keyring: Keyring, user_id: UUID, event_id: UUID, text: str,
    zone: ZoneInfo, out: DumpExtraction,
) -> dict[str, int]:  # fmt: skip
    counts = dict.fromkeys(COUNTS, 0)
    sealer = Sealer(session, keyring, user_id)

    def said(name: str | None) -> str | None:
        """A person only links when the dump names them; the model may not invent people."""
        return name if name and quoted(name, text) else None

    async def add(
        kind: ItemKind, content: ItemContent, due: str | None, *, remind: bool = False,
        direction: str | None = None,
    ) -> None:  # fmt: skip
        due_at, all_day = local_due(due, zone)
        person_id = (
            await resolve_entity(sealer, session, content.person, "person")
            if content.person
            else None
        )
        item_id = uuid7()
        session.add(
            Item(
                id=item_id,
                user_id=user_id,
                kind=kind,
                due_at=due_at,
                all_day=all_day,
                remind_at=due_at if remind else None,
                direction=direction,
                person_entity_id=person_id,
                source_event_id=event_id,
                content=await sealer.seal("items", item_id, content),
            )
        )

    for task in out.tasks:
        if not quoted(task.quote, text):
            counts["dropped"] += 1
            continue
        content = ItemContent(title=task.title, quote=task.quote, person=said(task.person))
        await add("task", content, task.due, remind=task.remind)
        counts["reminders" if task.remind and task.due else "tasks"] += 1
    for promise in out.commitments:
        if not quoted(promise.quote, text):
            counts["dropped"] += 1
            continue
        person = said(promise.person)
        content = ItemContent(title=promise.title, quote=promise.quote, person=person)
        await add("commitment", content, promise.due, direction=promise.direction)
        counts["commitments"] += 1
    for note in out.notes:
        if not quoted(note.quote, text):
            counts["dropped"] += 1
            continue
        await add("note", ItemContent(title=note.text, quote=note.quote), None)
        counts["notes"] += 1
    for fact in out.facts:
        if not quoted(fact.quote, text) or (fact.person and not said(fact.person)):
            counts["dropped"] += 1
            continue
        candidate = Candidate(
            kind=fact.kind,
            content=FactContent(
                subject=fact.person or SELF,
                predicate=fact.predicate,
                value=fact.value,
                attribution="user said",
                sensitivity=fact.sensitivity,
            ),
            trust="inferred",  # a model's reading of what the user said, not the user's words
            confidence=fact.confidence,
            single_valued=not fact.many,
            evidence_event_ids=(event_id,),
        )
        outcome = await remember(session, keyring, user_id, candidate, actor="extractor")
        if outcome.action != "rejected":
            counts["facts"] += 1
    await session.flush()
    return counts
