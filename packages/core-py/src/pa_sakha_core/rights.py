"""What Sakha knows, why, and the user's rights over it (#32, privacy policy sections 8 and 9).

`knowledge` lists the user's facts with their sources; `why` explains one fact from the events
it came from and its version history; `episodes` lists what was kept from their days, which
`correct_episode` and `forget_episode` change; `delete_event` removes a captured event and
what was built only from it; `export` returns everything held for the user in an open format.
All take a session from `user_session`.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, literal, or_, select, text, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from pa_sakha_core.db import undone
from pa_sakha_core.db.events import read_event_text
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import (
    Entity,
    Episode,
    Event,
    Extraction,
    Fact,
    FactStatus,
    FactVersion,
    Item,
    Message,
    UserSettings,
)
from pa_sakha_core.db.sealed import SEALED
from pa_sakha_core.dump.extract import EpisodeContent, ItemContent
from pa_sakha_core.memory.gate import SELF, FactContent
from pa_sakha_core.memory.pages import read_pages
from pa_sakha_core.memory.store import LIVE, EntityContent, Sealer, VersionContent, one_writer
from pa_sakha_core.memory.text import normalize
from pa_sakha_core.safety import is_sensitive


class MessageText(BaseModel):
    """The part of a sealed message the export needs (the full shape is in `chat`)."""

    text: str


class FactView(BaseModel):
    id: UUID
    kind: str
    status: str
    trust: str
    confidence: float
    subject: str  # "you" for the user, otherwise the person's or thing's name
    predicate: str
    value: str
    object: str | None
    attribution: str
    domain: str
    sensitivity: str
    valid_from: datetime | None
    valid_to: datetime | None
    recorded_at: datetime
    sources: list[UUID]
    # For a fact in conflict: the value Sakha holds now, which it would replace (A-62).
    replaces: str | None = None


class Source(BaseModel):
    event_id: UUID
    occurred_at: datetime
    source: str
    text: str


class Change(BaseModel):
    version: int
    actor: str
    change: str
    reason: str
    at: datetime


class Why(BaseModel):
    fact: FactView
    sources: list[Source]
    history: list[Change]


@dataclass(frozen=True)
class Deleted:
    items: int
    facts: int  # built only from this event, so deleted with it
    facts_kept: int  # still supported by other events; this one is no longer cited
    people: int  # left with nothing pointing at them


async def _names(sealer: Sealer, session: AsyncSession, facts: Sequence[Fact]) -> dict[UUID, str]:
    """The names of the people and things these facts point at, and of no others."""
    ids = {i for f in facts for i in (f.subject_entity_id, f.object_entity_id) if i}
    if not ids:
        return {}
    rows = await session.scalars(
        select(Entity).where(Entity.user_id == sealer.user_id, Entity.id.in_(ids))
    )
    return {
        e.id: (await sealer.open(EntityContent, "entities", e.id, e.content)).name for e in rows
    }


async def _change(sealer: Sealer, v: FactVersion) -> Change:
    snapshot = await sealer.open(VersionContent, "fact_versions", v.fact_id, v.content)
    return Change(
        version=v.version, actor=v.actor, change=v.change, reason=snapshot.reason, at=v.created_at
    )


def _view(
    fact: Fact, content: FactContent, names: dict[UUID, str], replaces: str | None = None
) -> FactView:
    subject = "you" if content.subject == SELF else content.subject
    if fact.subject_entity_id is not None:
        subject = names.get(fact.subject_entity_id, subject)
    obj = content.object
    if fact.object_entity_id is not None:
        obj = names.get(fact.object_entity_id, obj)
    return FactView(
        id=fact.id,
        kind=fact.kind,
        status=fact.status,
        trust=fact.trust,
        confidence=float(fact.confidence),
        subject=subject,
        predicate=content.predicate,
        value=content.value,
        object=obj,
        attribution=content.attribution,
        domain=content.domain,
        sensitivity=content.sensitivity,
        valid_from=fact.valid_from,
        valid_to=fact.valid_to,
        recorded_at=fact.recorded_at,
        sources=list(fact.evidence_event_ids),
        replaces=replaces,
    )


async def knowledge(
    session: AsyncSession, keyring: Keyring, user_id: UUID,
    statuses: tuple[FactStatus, ...] = LIVE,
) -> list[FactView]:  # fmt: skip
    """The user's facts, by domain then newest first."""
    sealer = Sealer(session, keyring, user_id)
    rows = list(
        await session.scalars(
            select(Fact)
            .where(Fact.user_id == user_id, Fact.status.in_(statuses))
            # Facts written in one transaction share `recorded_at`: without this, their
            # order is whatever the table's scan gives, and changes when a row is rewritten.
            .order_by(Fact.id.desc())
        )
    )
    names = await _names(sealer, session, rows)
    opened = [(f, await sealer.open(FactContent, "facts", f.id, f.content)) for f in rows]
    held = await _held(sealer, session, opened, active_loaded="active" in statuses)
    # Only the conflict names what it would replace: the active fact it disputes shares the key.
    views = [
        _view(f, c, names, held.get((f.subject_entity_id, normalize(c.predicate))))
        if f.status == "conflict"
        else _view(f, c, names)
        for f, c in opened
    ]
    views.sort(key=lambda v: v.recorded_at, reverse=True)
    views.sort(key=lambda v: v.domain)
    return views


async def _held(
    sealer: Sealer,
    session: AsyncSession,
    opened: list[tuple[Fact, FactContent]],
    *,
    active_loaded: bool,
) -> dict[tuple[UUID | None, str], str]:
    """The active values that facts in conflict stand against, by subject and predicate.
    Reuse active facts already opened for the full list; query them for a conflict-only list."""
    conflicts = [(f, c) for f, c in opened if f.status == "conflict"]
    if not conflicts:
        return {}
    subjects = {f.subject_entity_id for f, _ in conflicts}
    wanted = {(f.subject_entity_id, normalize(c.predicate)) for f, c in conflicts}
    named = [s for s in subjects if s is not None]
    if active_loaded:
        candidates = sorted(
            ((f, c) for f, c in opened if f.status == "active" and f.subject_entity_id in subjects),
            key=lambda pair: (pair[0].recorded_at, pair[0].id),
        )
    else:
        query = select(Fact).where(
            Fact.user_id == sealer.user_id,
            Fact.status == "active",
            or_(Fact.subject_entity_id.in_(named), Fact.subject_entity_id.is_(None))
            if None in subjects
            else Fact.subject_entity_id.in_(named),
        )
        candidates = [
            (f, await sealer.open(FactContent, "facts", f.id, f.content))
            for f in await session.scalars(query.order_by(Fact.recorded_at, Fact.id))
        ]
    held: dict[tuple[UUID | None, str], str] = {}
    for fact, content in candidates:
        key = (fact.subject_entity_id, normalize(content.predicate))
        if key in wanted:
            held[key] = content.value  # the newest active value wins
    return held


async def fact_view(
    session: AsyncSession, keyring: Keyring, user_id: UUID, fact_id: UUID
) -> FactView | None:
    """One fact as the memory list shows it, without opening the rest (a correction answered
    with the whole list opened every fact: 1.3 s at 20,000, report 29 G6)."""
    fact = await session.get(Fact, fact_id)
    if fact is None:
        return None
    sealer = Sealer(session, keyring, user_id)
    content = await sealer.open(FactContent, "facts", fact.id, fact.content)
    return _view(fact, content, await _names(sealer, session, [fact]))


async def why(session: AsyncSession, keyring: Keyring, user_id: UUID, fact_id: UUID) -> Why | None:
    """The fact, the user's own words it came from, and every change to it."""
    fact = await session.get(Fact, fact_id)
    if fact is None:
        return None
    sealer = Sealer(session, keyring, user_id)
    content = await sealer.open(FactContent, "facts", fact.id, fact.content)
    sources: list[Source] = []
    events = await session.scalars(
        select(Event)
        .where(Event.id.in_(fact.evidence_event_ids))
        .order_by(Event.occurred_at, Event.id)
    )
    for event in events:
        said = await read_event_text(session, keyring, event.id) or ""
        sources.append(
            Source(event_id=event.id, occurred_at=event.occurred_at, source=event.source, text=said)
        )
    versions = await session.scalars(
        select(FactVersion).where(FactVersion.fact_id == fact_id).order_by(FactVersion.version)
    )
    history = [await _change(sealer, v) for v in versions]
    names = await _names(sealer, session, [fact])
    return Why(fact=_view(fact, content, names), sources=sources, history=history)


async def delete_event(session: AsyncSession, user_id: UUID, event_id: UUID) -> Deleted | None:
    """Delete a captured event and the memories built from it (privacy policy section 8).

    Items made from it go; a fact whose only evidence it was goes with its versions; a fact
    that other events also support stays and stops citing it; a person or thing that nothing
    points to any more goes too.
    """
    if await session.get(Event, event_id) is None:
        return None
    await one_writer(session, user_id)
    items = list(await session.scalars(select(Item).where(Item.source_event_id == event_id)))
    touched = {i.person_entity_id for i in items}
    facts = list(
        await session.scalars(
            select(Fact).where(
                Fact.user_id == user_id, Fact.evidence_event_ids.contains([event_id])
            )
        )
    )
    deleted = kept = 0
    for fact in facts:
        touched |= {fact.subject_entity_id, fact.object_entity_id}
        rest = [e for e in fact.evidence_event_ids if e != event_id]
        if rest:
            fact.evidence_event_ids = rest
            kept += 1
        else:
            await session.delete(fact)
            deleted += 1
    for item in items:
        await session.delete(item)
    await session.execute(delete(Event).where(Event.id == event_id))
    await session.flush()
    people = 0
    for entity_id in touched - {None}:
        in_use = await session.scalar(
            select(Fact.id)
            .where(or_(Fact.subject_entity_id == entity_id, Fact.object_entity_id == entity_id))
            .union(select(Item.id).where(Item.person_entity_id == entity_id))
            .limit(1)
        )
        if in_use is None:
            await session.execute(delete(Entity).where(Entity.id == entity_id))
            people += 1
    await session.flush()
    await undone.note(user_id, "event", event_id)
    return Deleted(len(items), deleted, kept, people)


class EpisodeView(BaseModel):
    id: UUID
    day: date
    quote: str
    people: list[str]
    places: list[str]
    feeling: str | None
    sensitivity: str
    source_event_id: UUID


Name = Annotated[str, Field(min_length=1, max_length=200)]


class EpisodeChange(BaseModel):
    """What the person can correct: the day, the names and the feeling. The quote is what
    they said in the capture, so it is not here; a field left out is left alone."""

    model_config = ConfigDict(extra="forbid")

    day: date | None = None
    people: list[Name] | None = Field(default=None, max_length=20)
    places: list[Name] | None = Field(default=None, max_length=20)
    feeling: str | None = Field(default=None, max_length=500)


class Ahead(ValueError):
    """An episode is something that happened: its day cannot be one still to come."""


async def _episode_view(sealer: Sealer, row: Episode) -> EpisodeView:
    kept = await sealer.open(EpisodeContent, "episodes", row.id, row.content)
    return EpisodeView(
        id=row.id, day=row.day, source_event_id=row.source_event_id, **kept.model_dump()
    )


async def episodes(
    session: AsyncSession, keyring: Keyring, user_id: UUID,
    since: date | None = None, until: date | None = None, limit: int | None = None,
    before: tuple[date, UUID] | None = None,
) -> list[EpisodeView]:  # fmt: skip
    """What was kept from the person's days, the newest day first. `before` is the day and
    id of the last episode of a previous page: a day can hold several episodes, so the page
    after it starts at the next one in this order, never skipping or repeating one."""
    query = select(Episode).where(Episode.user_id == user_id)
    if since is not None:
        query = query.where(Episode.day >= since)
    if until is not None:
        query = query.where(Episode.day <= until)
    if before is not None:
        query = query.where(tuple_(Episode.day, Episode.id) < tuple_(*map(literal, before)))
    rows = await session.scalars(query.order_by(Episode.day.desc(), Episode.id.desc()).limit(limit))
    sealer = Sealer(session, keyring, user_id)
    return [await _episode_view(sealer, row) for row in rows]


async def correct_episode(
    session: AsyncSession, keyring: Keyring, user_id: UUID, episode_id: UUID, change: EpisodeChange
) -> EpisodeView | None:
    """The person's own correction, so a name need not be in the capture. Health and money
    stay highly sensitive, and a feeling about either makes the episode so."""
    row = await session.get(Episode, episode_id, with_for_update=True)
    if row is None:
        return None
    old_day = row.day
    given = change.model_fields_set
    if "day" in given and change.day is not None:
        # The person's zone is not known here: no local day is more than one ahead of UTC's.
        if change.day > datetime.now(UTC).date() + timedelta(days=1):
            raise Ahead
        row.day = change.day
    sealer = Sealer(session, keyring, user_id)
    kept = await sealer.open(EpisodeContent, "episodes", row.id, row.content)
    before = (old_day, kept.people.copy(), kept.places.copy(), kept.feeling)
    if "people" in given and change.people is not None:
        kept.people = list(dict.fromkeys(change.people))
    if "places" in given and change.places is not None:
        kept.places = list(dict.fromkeys(change.places))
    if "feeling" in given:
        kept.feeling = (change.feeling or "").strip() or None
    if (row.day, kept.people, kept.places, kept.feeling) != before:
        if is_sensitive(f"{kept.quote} {kept.feeling or ''}"):
            kept.sensitivity = "high"
        row.content = await sealer.seal("episodes", row.id, kept)
        row.registry_version = None
        row.prompt = None
        await session.flush()
    return await _episode_view(sealer, row)


async def forget_episode(session: AsyncSession, user_id: UUID, episode_id: UUID) -> bool:
    """Delete one episode; the capture it came from stays."""
    row = await session.get(Episode, episode_id)
    if row is None:
        return False
    await session.delete(row)
    await session.flush()
    await undone.note(user_id, "episode", episode_id)
    return True


class ExportedEvent(BaseModel):
    id: UUID
    occurred_at: datetime
    source: str
    trust: str
    text: str
    extraction: str | None


class ExportedItem(BaseModel):
    id: UUID
    kind: str
    status: str
    title: str
    quote: str
    person: str | None
    due_at: datetime | None
    remind_at: datetime | None
    direction: str | None
    source_event_id: UUID | None


class ExportedMessage(BaseModel):
    role: str
    at: datetime
    text: str


class ExportedEntity(BaseModel):
    id: UUID
    type: str
    name: str
    aliases: list[str]


class ExportedPage(BaseModel):
    path: str
    markdown: str


class ExportedRow(BaseModel):
    id: UUID
    content: object = Field(description="The row's sealed content as it is kept")


# Sealed places the sections above export in their own shape.
IN_SECTIONS = frozenset(
    {"entities", "episodes", "events", "facts", "fact_versions", "items", "messages", "pages"}
)
# Sealed places that are not the person's content: a calendar's tokens (a credential, never
# handed out), the retrieval index (rebuilt from the facts) and one-use speech tickets.
NOT_CONTENT = frozenset(
    {"connections", "pending_calendar_connections", "memory_index_segments", "speech_tickets"}
)


class Export(BaseModel):
    """Everything held for the user's content; accounts, keys and cost records are not content.
    `other` holds every sealed place the sections do not, as it is kept (documents' names and
    text, rituals, tasks and plans, questions, approvals and the actions taken, the calendar's
    copy, notes to the team, reports, consented captures); `settings` the person's settings.
    A test holds that every sealed place is in a section, in `other`, or named as not content.
    """

    format: str = "pa-sakha-export-v1"
    events: list[ExportedEvent]
    items: list[ExportedItem]
    facts: list[FactView]
    history: dict[UUID, list[Change]]
    entities: list[ExportedEntity]
    messages: list[ExportedMessage] = []
    pages: list[ExportedPage] = []
    episodes: list[EpisodeView] = []
    other: dict[str, list[ExportedRow]] = {}
    settings: dict[str, object] = {}


async def export(session: AsyncSession, keyring: Keyring, user_id: UUID) -> Export:
    sealer = Sealer(session, keyring, user_id)
    statuses = {
        e.event_id: e.status
        for e in await session.scalars(select(Extraction).where(Extraction.user_id == user_id))
    }
    events = [
        ExportedEvent(
            id=e.id,
            occurred_at=e.occurred_at,
            source=e.source,
            trust=e.trust,
            text=await read_event_text(session, keyring, e.id) or "",
            extraction=statuses.get(e.id),
        )
        for e in await session.scalars(
            select(Event).where(Event.user_id == user_id).order_by(Event.occurred_at, Event.id)
        )
    ]
    items: list[ExportedItem] = []
    for item in await session.scalars(
        select(Item).where(Item.user_id == user_id).order_by(Item.created_at, Item.id)
    ):
        c = await sealer.open(ItemContent, "items", item.id, item.content)
        items.append(
            ExportedItem(
                id=item.id,
                kind=item.kind,
                status=item.status,
                title=c.title,
                quote=c.quote,
                person=c.person,
                due_at=item.due_at,
                remind_at=item.remind_at,
                direction=item.direction,
                source_event_id=item.source_event_id,
            )
        )
    every: tuple[FactStatus, ...] = ("active", "pending", "conflict", "superseded")
    facts = await knowledge(session, keyring, user_id, every)
    # One read for every change to every fact: asking fact by fact took three statements
    # and every name again for each (15 s at 2,000 facts, report 29, G6).
    history: dict[UUID, list[Change]] = {f.id: [] for f in facts}
    for v in await session.scalars(
        select(FactVersion)
        .where(FactVersion.user_id == user_id)
        .order_by(FactVersion.fact_id, FactVersion.version)
    ):
        if v.fact_id in history:
            history[v.fact_id].append(await _change(sealer, v))
    entities = [
        ExportedEntity(id=e.id, type=e.type, name=c.name, aliases=c.aliases)
        for e in await session.scalars(
            select(Entity).where(Entity.user_id == user_id).order_by(Entity.id)
        )
        for c in [await sealer.open(EntityContent, "entities", e.id, e.content)]
    ]
    messages: list[ExportedMessage] = []
    for m in await session.scalars(
        select(Message).where(Message.user_id == user_id).order_by(Message.created_at, Message.id)
    ):
        said = await sealer.open(MessageText, "messages", m.id, m.content)
        messages.append(ExportedMessage(role=m.role, at=m.created_at, text=said.text))
    pages = [
        ExportedPage(path=p.path, markdown=p.markdown)
        for p in await read_pages(session, keyring, user_id)
    ]
    days = await episodes(session, keyring, user_id)
    return Export(
        events=events,
        items=items,
        facts=facts,
        history=history,
        entities=entities,
        messages=messages,
        pages=pages,
        episodes=days[::-1],  # oldest first, as the events are
        other=await _the_rest(session, sealer, user_id),
        settings=await _settings(session, user_id),
    )


async def _the_rest(
    session: AsyncSession, sealer: Sealer, user_id: UUID
) -> dict[str, list[ExportedRow]]:
    """Every sealed place no section exports, oldest first (row ids are UUIDv7)."""
    rest: dict[str, list[ExportedRow]] = {}
    for place in SEALED:
        if place.table in IN_SECTIONS or place.table in NOT_CONTENT or place.column != "content":
            continue
        rows = await session.execute(
            text(
                f"SELECT {place.row_id}, content FROM {place.table} "
                f"WHERE user_id = :user AND content IS NOT NULL ORDER BY {place.row_id}"
            ),
            {"user": user_id},
        )
        kept = [
            ExportedRow(
                id=row_id, content=_as_kept(await sealer.open_raw(place.table, row_id, blob))
            )
            for row_id, blob in rows
        ]
        if kept:
            rest[place.table] = kept
    return rest


def _as_kept(opened: bytes) -> object:
    """What a sealed place holds: JSON as nearly every place keeps it, or its text."""
    try:
        return json.loads(opened)
    except ValueError:
        return opened.decode("utf-8", "replace")


async def _settings(session: AsyncSession, user_id: UUID) -> dict[str, object]:
    found = await session.get(UserSettings, user_id)
    if found is None:
        return {}
    return {
        column.key: getattr(found, column.key)
        for column in UserSettings.__table__.columns
        if column.key != "user_id"
    }


def export_markdown(data: Export) -> str:
    """The same export as a readable document."""
    lines = ["# Everything Sakha holds for you", "", f"Format: {data.format}", ""]
    lines += ["## What you told Sakha", ""]
    lines += [f"- {e.occurred_at:%Y-%m-%d %H:%M} UTC ({e.source}): {e.text}" for e in data.events]
    lines += ["", "## Tasks, reminders, commitments and notes", ""]
    for i in data.items:
        due = f", due {i.due_at:%Y-%m-%d %H:%M} UTC" if i.due_at else ""
        who = f", with {i.person}" if i.person else ""
        lines.append(f"- {i.kind} ({i.status}): {i.title}{who}{due}")
    lines += ["", "## What happened", ""]
    for e in data.episodes:
        felt = f" ({e.feeling})" if e.feeling else ""
        lines.append(f"- {e.day:%Y-%m-%d}: {e.quote}{felt}")
    lines += ["", "## What Sakha remembers", ""]
    for domain in sorted({f.domain for f in data.facts}):
        lines += [f"### {domain}", ""]
        for f in (f for f in data.facts if f.domain == domain):
            lines.append(f"- {f.subject}, {f.predicate}: {f.value} ({f.status}, {f.attribution})")
        lines.append("")
    lines += ["## Conversation", ""]
    lines += [f"- {m.at:%Y-%m-%d %H:%M} UTC, {m.role}: {m.text}" for m in data.messages]
    lines += ["", "## People and things", ""]
    lines += [f"- {e.name} ({e.type})" for e in data.entities]
    lines += ["", "## Compiled pages", ""]
    for page in data.pages:  # each page's own headings, pushed two levels down
        lines += [f"### {page.path}", ""]
        lines += [
            f"##{line}" if line.startswith("#") else line for line in page.markdown.splitlines()
        ]
        lines.append("")
    lines += ["## Everything else Sakha keeps", ""]
    for table, rows in data.other.items():
        lines += [f"### {table.replace('_', ' ')}", ""]
        lines += [f"- {json.dumps(r.content, ensure_ascii=False, default=str)}" for r in rows]
        lines.append("")
    if data.settings:
        lines += ["## Settings", ""]
        lines += [f"- {key}: {value}" for key, value in data.settings.items()]
    return "\n".join(lines).rstrip("\n") + "\n"
