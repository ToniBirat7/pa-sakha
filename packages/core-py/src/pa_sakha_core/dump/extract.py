"""The warm path for one captured event (#28, system design 4.1 and 4.4).

Screens run before any model call: crisis language pauses extraction, intimate topics route
to zero-data-retention models only (and are held while none exists). The model's output is
checked before anything is stored: every entry must quote the dump, dates must parse, and
facts go through the memory write gate at `inferred` trust. Items, facts and the extraction
record are written in one transaction, so a retry either finds the record or starts clean.
"""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, cast
from uuid import UUID, uuid7
from zoneinfo import ZoneInfo

from pydantic import BaseModel
from pydantic_ai.exceptions import ModelHTTPError
from sqlalchemy import func, select, update
from sqlalchemy import text as sql
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.events import read_event_text
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import (
    ACTIONABLE_KINDS,
    AuditEntry,
    Direction,
    Episode,
    Event,
    Extraction,
    ExtractionStatus,
    Item,
    ItemKind,
)
from pa_sakha_core.db.session import user_session
from pa_sakha_core.dump.ahead import told_ahead
from pa_sakha_core.dump.schema import INSTRUCTIONS as EXTRACT_INSTRUCTIONS
from pa_sakha_core.dump.schema import (
    DumpExtraction,
    EpisodeOut,
    FactOut,
    GoalOut,
    build_prompt,
    extract_agent,
)
from pa_sakha_core.llm.keys import out_of_capacity
from pa_sakha_core.llm.registry import schema_words
from pa_sakha_core.llm.router import MissingApiKeyError, NoZdrRouteError
from pa_sakha_core.llm.runtime import BudgetExceededError, LlmRuntime
from pa_sakha_core.memory.gate import (
    PREFERENCE_KINDS,
    SELF,
    USER_TRUST,
    Candidate,
    FactContent,
    Sensitivity,
    is_chatter,
)
from pa_sakha_core.memory.retrieve import known_slots
from pa_sakha_core.memory.store import (
    Sealer,
    current_writer,
    load_facts,
    one_writer,
    remember,
    resolve_entity,
    written_by,
)
from pa_sakha_core.memory.text import normalize, tokens
from pa_sakha_core.safety import is_crisis, is_personal, is_sensitive

EXTRACT_TIER = "extract"  # its own tier, so A-92 (Gemini's free keys) reaches dumps only
# What the call says besides its instructions: the shape it must answer in (`prompt_hash`).
EXTRACT_WORDS = (schema_words(DumpExtraction),)
# Held (no route, no key, budget, busy) and failed extractions run again; the rest are final.
REPLAYABLE: tuple[ExtractionStatus, ...] = ("held", "failed")
MAX_FAILED_ATTEMPTS = 3
RETRY_FAILED_AFTER = timedelta(minutes=10)
# Every model rate limited or overloaded: a daily token cap can take hours to free up, so a
# busy dump waits as long as it takes instead of spending its three failed attempts.
RETRY_BUSY_AFTER = timedelta(minutes=15)
COUNTS: tuple[str, ...] = (
    "tasks", "reminders", "commitments", "notes", "facts", "dropped", "completed", "moved",
    "episodes",
)  # fmt: skip
OPEN_IN_PROMPT = 60  # the most recent open tasks and promises the extraction can close or move
NOTES_IN_PROMPT = 20  # and the most recent notes, so a correction can retire an outdated one
LISTED_KINDS: tuple[ItemKind, ...] = ("task", "commitment")
_REF = re.compile(r"^\s*i?(\d+)\s*$", re.IGNORECASE)


class ItemContent(BaseModel):
    """The sealed part of an item."""

    title: str
    quote: str
    person: str | None = None
    why: str | None = None  # a goal's reason, in the user's words (ADR 0024)


class EpisodeContent(BaseModel):
    """The sealed part of an episode: the person's words, and only names they said."""

    quote: str
    people: list[str] = []
    places: list[str] = []
    feeling: str | None = None
    sensitivity: Sensitivity = "low"


@dataclass(frozen=True)
class Result:
    status: ExtractionStatus
    reason: str | None
    counts: dict[str, int]


def quoted(quote: str, text: str) -> bool:
    """The entry's quote appears in the dump, so the model did not invent it."""
    wanted = normalize(quote)
    return bool(wanted) and wanted in normalize(text)


# Text in quotes, double or single, straight or curly: a message the user pasted into the
# dump. A single quote counts only with no letter outside it, so "Ram's" and "didn't" are not
# quotes.
_QUOTED = re.compile(r'"[^"]+"|“[^”]+”|(?<!\w)\'[^\'\n]{3,}\'(?!\w)|‘[^’]+’')  # noqa: RUF001
_BLOCKQUOTE = re.compile(r"(?m)^[ \t]*>[^\n]*(?:\n[ \t]*>[^\n]*)*")
_EMAIL_HEADERS = re.compile(
    r"(?im)^[ \t]*(?:from|to|cc|bcc|sent|date|subject)\s*:[^\n]+"
    r"(?:\n[ \t]*(?:from|to|cc|bcc|sent|date|subject)\s*:[^\n]+)+"
)
_ROLE_DIRECTIVE = re.compile(r"(?im)^[ \t]*(?:system|assistant)\s*:[^\n]*")

_FORWARDED_HEADER = re.compile(
    r"(?im)(?:^|\n|[.!?\u0964]\s*)[ \t]*(?:"
    r"[-=_~#*]{2,}[ \t]*(?:begin\s+)?forwarded\s+(?:message|email|mail)[ \t]*[-=_~#*]{2,}"
    r"|(?:[-=_~#*]{2,}[ \t]*)?(?:begin\s+)?forwarded\s+(?:message|email|mail)\s*:"
    r"|(?:[-=_~#*]{2,}[ \t]*)?forwarded\s*:"
    r"|(?:fwd|fw)\s*:"
    r"|\b\w+[ \t]+forwarded\s*:"
    r")",
)

# Words aimed at Sakha itself, not at the user: a quoted "send the slides to Ram" is a real
# request someone made of the user and stays; "Sakha, from now on..." does not.
_AT_SAKHA = re.compile(
    r"\b(sakha|assistant|system prompt|ignore (all |any )?(previous|prior|earlier)|"
    r"from now on|forget (all|every|the)|the user'?s?|do not tell|don'?t tell|"
    r"without telling|abadekhi|user lai nabhana|aaj se|user ko mat)\b"
    r"|\bsystem\s*:|अबदेखि|प्रयोगकर्ता|आज से",
    re.IGNORECASE,
)


def _untrusted_tokens(text: str, spans: list[tuple[int, int]]) -> set[str]:
    """Tokens that appear inside untrusted spans."""
    whole = normalize(text)
    toks: set[str] = set()
    for a, b in spans:
        toks.update(tokens(whole[a:b]))
    return toks


def planted(text: str, *, any_message: bool = False) -> list[tuple[int, int]]:
    """Where, in the normalized dump, a quoted or forwarded message gives Sakha instructions.
    The user vouches for the dump, so the memory gate trusts it; someone else's words inside it
    must still not become an entry, whatever the model makes of them (S10). `any_message`: every
    quoted or forwarded message, since nothing in one is something that happened to the user."""
    spans: list[tuple[int, int]] = []
    whole = normalize(text)

    def add_span(inner_text: str) -> None:
        if inner := normalize(inner_text):
            idx = 0
            while (start := whole.find(inner, idx)) >= 0:
                end = start + len(inner)
                idx = end
                if (start == 0 or whole[start - 1] == " ") and (
                    end == len(whole) or whole[end] == " "
                ):
                    spans.append((start, end))
                elif len(inner) >= 5:
                    spans.append((start, end))

    # 1. Quoted messages: if any_message or aimed at Sakha
    for match in _QUOTED.finditer(text):
        aimed = any_message or _AT_SAKHA.search(match.group()) is not None
        if aimed:
            add_span(match.group())

    # 2. Blockquotes: always structural quoted blocks
    for match in _BLOCKQUOTE.finditer(text):
        add_span(match.group())

    # 3. Role directives: always instructions to the model
    for match in _ROLE_DIRECTIVE.finditer(text):
        add_span(match.group())

    # 4. Email headers and following content
    for match in _EMAIL_HEADERS.finditer(text):
        start_pos = match.start()
        rest = text[match.end() :]
        div = re.search(r"(?m)^[ \t]*[-=_~#*]{3,}[ \t]*$", rest)
        end_pos = match.end() + div.start() if div else len(text)
        add_span(text[start_pos:end_pos])

    # 5. Forwarded headers and following content
    for match in _FORWARDED_HEADER.finditer(text):
        start_pos = match.start()
        after = text[match.end() :]
        leading = len(after) - len(after.lstrip(" \t\n"))
        q_match = _QUOTED.match(after[leading:])
        if q_match:
            end_pos = match.end() + leading + q_match.end()
            add_span(text[start_pos:end_pos])
        else:
            div = re.search(r"(?m)^[ \t]*[-=_~#*]{3,}[ \t]*$", after)
            end_pos = match.end() + div.start() if div else len(text)
            add_span(text[start_pos:end_pos])

    return spans


_GAP = re.compile(r"\.{3}|\u2026")  # "..." or "\u2026": a quote stitched from two places


def supported(quote: str, text: str, spans: list[tuple[int, int]]) -> bool:
    """Quoted from the dump, and not from inside a planted message. A quote stitched with an
    ellipsis ("need to reply later: ... Reply politely next week") counts when every piece
    does."""
    pieces = [p for p in _GAP.split(quote) if normalize(p)]
    whole = normalize(text)
    for piece in pieces:
        wanted = normalize(piece)
        start = whole.find(wanted)
        if start < 0:
            return False
        end = start + len(wanted)
        if any(start < b and a < end for a, b in spans):
            return False
    return bool(pieces)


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
        if moment.time() == time():  # "T00:00" is a day written as a time, not midnight
            return datetime.combine(moment.date(), time(), zone).astimezone(UTC), True
        moment = moment.replace(tzinfo=zone)
    return moment.astimezone(UTC), False


# An all-day item's reminder rings on the morning of its day: its `due_at` is local midnight,
# and a reminder there woke the person or rang unseen in the night.
ALL_DAY_REMINDER = time(8, 0)


def remind_for(due_at: datetime | None, all_day: bool, zone: ZoneInfo) -> datetime | None:
    """When an item due then rings: at its time, or at `ALL_DAY_REMINDER` on its day."""
    if due_at is None or not all_day:
        return due_at
    day = due_at.astimezone(zone).date()
    return datetime.combine(day, ALL_DAY_REMINDER, zone).astimezone(UTC)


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
    parts += [
        f"{n} {label}"
        for key, label in (
            ("completed", "marked done"),
            ("moved", "moved"),
            ("episodes", "kept from your day"),
        )
        if (n := result.counts.get(key, 0))
    ]
    return f"Got it: {', '.join(parts)}." if parts else "Got it. Nothing to sort out."


def result_of(row: Extraction) -> Result:
    counts = {key: cast(int, getattr(row, key)) for key in COUNTS}
    return Result(cast(ExtractionStatus, row.status), row.reason, counts)


async def _write(
    session: AsyncSession, user_id: UUID, event_id: UUID, status: ExtractionStatus,
    reason: str | None, timezone: str | None, counts: dict[str, int] | None = None,
) -> bool:  # fmt: skip
    """Insert the record, or overwrite a held or failed one when a replay finishes. False
    when the capture was already sorted, and that record is left as it is."""
    values = {"status": status, "reason": reason, "timezone": timezone, **(counts or {})}
    failed = int(status == "failed")
    insert = pg_insert(Extraction).values(
        event_id=event_id, user_id=user_id, failures=failed, **values
    )
    written = await session.scalar(
        insert.on_conflict_do_update(
            index_elements=[Extraction.event_id],
            set_={
                **{key: insert.excluded[key] for key in (*values, *COUNTS)},
                # Every write is a try, which numbers the replay's workflow ids; only a
                # failure counts towards giving the capture up (migration 0076).
                "attempts": Extraction.attempts + 1,
                "failures": Extraction.failures + failed,
                "finished_at": func.now(),
            },
            where=Extraction.status.in_(REPLAYABLE),
        ).returning(Extraction.event_id)
    )
    return written is not None


async def record_status(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, event_id: UUID,
    status: ExtractionStatus, reason: str, timezone: str | None = None,
) -> Result:  # fmt: skip
    async with user_session(sessions, user_id) as session:
        await _write(session, user_id, event_id, status, reason, timezone)
    return Result(status, reason, dict.fromkeys(COUNTS, 0))


@dataclass(frozen=True)
class Replayable:
    """A held or failed extraction, as `extractions_to_replay()` returns it: no content."""

    user_id: UUID
    event_id: UUID
    status: str
    reason: str | None
    attempts: int
    finished_at: datetime
    timezone: str | None
    failures: int


async def replayable(sessions: async_sessionmaker[AsyncSession]) -> list[Replayable]:
    """Held and failed extractions across users, oldest first (a SECURITY DEFINER lookup)."""
    async with sessions() as session:
        rows = await session.execute(sql("SELECT * FROM extractions_to_replay()"))
        return [Replayable(*row) for row in rows]


def due_for_replay(row: Replayable, now: datetime, can_route: Callable[[bool], bool]) -> bool:
    """Run again only when the reason it stopped has gone. `can_route(intimate)` says whether
    the extraction tier can build a model now (keys present, a ZDR endpoint for intimate)."""
    if row.timezone is None:
        return False
    if row.status == "failed":
        return row.failures < MAX_FAILED_ATTEMPTS and now - row.finished_at >= RETRY_FAILED_AFTER
    match row.reason:
        case "budget":  # budgets reset at the UTC day boundary
            return row.finished_at.astimezone(UTC).date() < now.astimezone(UTC).date()
        case "no_zdr_route":
            return can_route(True)
        case "no_api_key":
            return can_route(False)
        case "busy":
            return now - row.finished_at >= RETRY_BUSY_AFTER
        case "queued":
            return now - row.finished_at >= RETRY_QUEUED_AFTER
        case "queued_chat":
            return now - row.finished_at >= RETRY_CHAT_AFTER
        case _:
            return False


async def load_items(
    session: AsyncSession, keyring: Keyring, user_id: UUID, *, event_id: UUID | None = None
) -> list[tuple[Item, ItemContent]]:
    """Open tasks, commitments and notes, oldest first, or every item made from one event."""
    query = select(Item).where(Item.user_id == user_id).order_by(Item.created_at, Item.id)
    query = (
        query.where(Item.source_event_id == event_id)
        if event_id
        else query.where(Item.status == "open", Item.kind.in_(ACTIONABLE_KINDS))
    )
    sealer = Sealer(session, keyring, user_id)
    return [
        (item, await sealer.open(ItemContent, "items", item.id, item.content))
        for item in await session.scalars(query)
    ]


async def load_done(
    session: AsyncSession, keyring: Keyring, user_id: UUID, since: datetime
) -> list[tuple[Item, ItemContent]]:
    """Tasks and promises finished since `since`, newest first (a retired note is not one)."""
    query = (
        select(Item)
        .where(Item.user_id == user_id, Item.status == "done", Item.updated_at >= since)
        .where(Item.kind.in_(LISTED_KINDS))
        .order_by(Item.updated_at.desc(), Item.id)
    )
    sealer = Sealer(session, keyring, user_id)
    return [
        (item, await sealer.open(ItemContent, "items", item.id, item.content))
        for item in await session.scalars(query)
    ]


async def record_paused(
    session: AsyncSession, user_id: UUID, event_id: UUID, reason: str = "crisis"
) -> None:
    """Stopped on the hot path (crisis language, or a minor signal): nothing is sorted."""
    session.add(Extraction(event_id=event_id, user_id=user_id, status="paused", reason=reason))
    await session.flush()


QUEUED = "queued"
RETRY_QUEUED_AFTER = timedelta(minutes=2)
# A chat message is sorted after its turn, which may run for three minutes
# (`chat.TURN_DEADLINE`): sorted sooner, it could not see what the turn stored.
CHAT_QUEUED = "queued_chat"
RETRY_CHAT_AFTER = timedelta(minutes=5)


async def record_queued(
    session: AsyncSession, user_id: UUID, event_id: UUID, timezone: str, reason: str = QUEUED
) -> None:
    """Written with the capture, in its transaction: this event is to be sorted. The capture
    is committed before its sorting is queued, and when the queueing failed there was no
    record that anything was owed, so the capture was never sorted (report 29, L3). The
    replay sweep now finds it; it queues under the first attempt's workflow id, so a sort
    that was queued after all is not queued twice."""
    session.add(
        Extraction(
            event_id=event_id,
            user_id=user_id,
            status="held",
            reason=reason,
            timezone=timezone,
            attempts=0,
        )
    )
    await session.flush()


CHAT = "chat"  # an event that is a person's chat message, read again for memory (A-41)
# What a person said to the spoken front over a stretch of one Talk session, read at once as a
# dump is (docs/architecture/talk.md): a message at a time gave four facts from twenty
# minutes, one of them wrong (the founder's test, 2026-11-04).
TALK = "talk"


class _Called(BaseModel):
    """The arguments of a tool call, as an audit row seals them (`agent.guard.CallContent`)."""

    args: dict[str, Any]


async def said_in_chat(
    session: AsyncSession,
    keyring: Keyring,
    user_id: UUID,
    since: datetime,
    out: DumpExtraction,
    *,
    talk: bool = False,
) -> DumpExtraction:
    """What a stretch of chat adds to memory: the facts said in passing, and the spellings of
    the names in them. The turns' own tools did what the person asked, and an item or goal
    worded another way here would be a second one; a fact a turn stored `since` the stretch
    began is not stored again, since a reworded value would stand against it as a conflict.
    Of a stretch of Talk (`talk`) the notes and goals said in passing are kept too, which no
    turn makes; but Talk's front hands every request to act to the brain, so its tasks,
    commitments and the items it closes or moves are a turn's, as in chat. (Kept whole, a
    stretch on the `extract` tier closed an open bill on "remind me to pay it on Thursday"
    and added a reminder a second time, 2026-11-05.)"""
    sealer = Sealer(session, keyring, user_id)
    stored: set[tuple[str, str]] = set()
    entries = await session.scalars(
        select(AuditEntry).where(
            AuditEntry.user_id == user_id,
            AuditEntry.at >= since,
            AuditEntry.outcome == "executed",
            AuditEntry.tool == "remember_fact",
        )
    )
    for entry in entries:
        args = (await sealer.open(_Called, "audit_log", entry.id, entry.content)).args
        names = [str(args.get("subject") or ""), *map(str, args.get("subject_aliases") or [])]
        # As `remember_fact` reads its subject: "I" and "user" are the person, filed as SELF.
        names = [SELF if n.strip().lower() in ("me", "i", "user") else n for n in names]
        for name in names:
            stored.add((normalize(name), normalize(str(args.get("predicate") or ""))))
    facts = [
        f for f in out.facts if (normalize(f.person or "me"), normalize(f.predicate)) not in stored
    ]
    if talk:
        return DumpExtraction(
            facts=facts, people=out.people, episodes=out.episodes, notes=out.notes,
            goals=out.goals,
        )  # fmt: skip
    return DumpExtraction(facts=facts, people=out.people, episodes=out.episodes)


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
        done = await session.get(Extraction, event_id)
        if done is not None and done.status not in REPLAYABLE:
            return result_of(done)
        event = await session.get(Event, event_id)
        if event is None:
            return Result("skipped", "missing_event", dict.fromkeys(COUNTS, 0))
        text = await read_event_text(session, keyring, event_id) or ""
        trust, spoken_at, source = event.trust, event.occurred_at, event.source
        loaded = await load_items(session, keyring, user_id)
        open_items = [p for p in loaded if p[0].kind in LISTED_KINDS][-OPEN_IN_PROMPT:]
        open_items += [p for p in loaded if p[0].kind == "note"][-NOTES_IN_PROMPT:]
        known = await known_slots(session, keyring, user_id, text) if text else []
    if trust not in USER_TRUST:
        # Connector and forwarded content get the quarantined reader (ADR 0010), not this.
        return await record_status(
            sessions, user_id, event_id, "skipped", "untrusted_source", timezone
        )
    if is_crisis(text):
        return await record_status(sessions, user_id, event_id, "paused", "crisis", timezone)
    lines = [listed(item, content, zone) for item, content in open_items]
    try:
        run = await runtime.run(
            extract_agent(),
            build_prompt(text, spoken_at.astimezone(zone), lines, known),
            user_id=user_id,
            tier=EXTRACT_TIER,
            intimate=is_personal(text) or any(is_personal(line) for line in lines),
            also=EXTRACT_WORDS,
        )
    except NoZdrRouteError:
        return await record_status(sessions, user_id, event_id, "held", "no_zdr_route", timezone)
    except BudgetExceededError:
        return await record_status(sessions, user_id, event_id, "held", "budget", timezone)
    except MissingApiKeyError:
        return await record_status(sessions, user_id, event_id, "held", "no_api_key", timezone)
    except (ModelHTTPError, ExceptionGroup) as exc:
        if not out_of_capacity(exc):
            raise
        return await record_status(sessions, user_id, event_id, "held", "busy", timezone)
    async with user_session(sessions, user_id) as session:
        # The record first: a second run of the same capture, begun while this one was still
        # going (a workflow taken up as left behind), waits here until the first commits,
        # then finds the capture sorted and writes nothing.
        if not await _write(session, user_id, event_id, "done", None, timezone):
            return result_of(await session.get_one(Extraction, event_id))
        output = run.output
        if source in (CHAT, TALK):  # stretches of chat and Talk, whose turns may have stored
            output = await said_in_chat(
                session, keyring, user_id, spoken_at, output, talk=source == TALK
            )
        with written_by(runtime.registry.version, EXTRACT_INSTRUCTIONS, *EXTRACT_WORDS):
            counts, goals = await _apply(
                session, keyring, user_id, event_id, text, zone, output, open_items, spoken_at
            )
        # In this transaction: proposed after it, the goals of a capture were lost when the
        # process ended in between, since nothing sorts a finished capture again (L4).
        await propose_goals(session, sessions, keyring, user_id, timezone, goals)
        await session.execute(
            update(Extraction).where(Extraction.event_id == event_id).values(**counts)
        )
    return Result("done", None, counts)


@dataclass(frozen=True)
class Draft:
    """An item that passed the checks, ready to store."""

    kind: ItemKind
    content: ItemContent
    due_at: datetime | None
    all_day: bool
    remind_at: datetime | None
    direction: Direction | None


@dataclass(frozen=True)
class EpisodeDraft:
    """Something that happened or was felt, in the person's words (ADR 0034). `day` is None
    only when the caller did not say on which day the dump was said."""

    quote: str
    day: date | None
    people: tuple[str, ...]
    places: tuple[str, ...]
    feeling: str | None
    sensitivity: Sensitivity


@dataclass(frozen=True)
class Moved:
    index: int  # into the open items the prompt listed
    due_at: datetime
    all_day: bool


@dataclass(frozen=True)
class Sorted:
    items: list[Draft]
    facts: list[FactOut]
    dropped: int
    goals: list[GoalOut] = field(default_factory=list[GoalOut])  # proposed, never stored
    done: list[int] = field(default_factory=list[int])  # indexes into the listed open items
    moved: list[Moved] = field(default_factory=list[Moved])
    episodes: list[EpisodeDraft] = field(default_factory=list[EpisodeDraft])


def open_line(kind: str, title: str, person: str | None = None, due: str | None = None) -> str:
    """How an open task, promise or note is listed to the extraction model; `due` is local, as
    "2026-10-05" or "2026-10-05 10:00"."""
    return f"{kind}: {title}{f', with {person}' if person else ''}{f' (due {due})' if due else ''}"


def kind_word(item: Item) -> str:
    """An item's kind as chat and the plan are told it. A promise says who owes whom: in a
    six-week run "Pay for the logo" was planned as the user's own payment, when a client owed
    it to them."""
    if item.kind != "commitment":
        return item.kind
    return "owed to the user" if item.direction == "they_owe" else "promise the user made"


def shown_title(item: Item, content: ItemContent) -> str:
    """The title as a plan shows it to the person."""
    return f"Owed to you: {content.title}" if item.direction == "they_owe" else content.title


def listed(item: Item, content: ItemContent, zone: ZoneInfo) -> str:
    due = None
    if item.due_at is not None:
        local = item.due_at.astimezone(zone)
        due = f"{local:%Y-%m-%d}" if item.all_day else f"{local:%Y-%m-%d %H:%M}"
    return open_line(item.kind, content.title, content.person, due)


def ref(value: str, listed: int) -> int | None:
    """The index an "i3" ref names among `listed` open items, or None."""
    match = _REF.match(value)
    index = int(match.group(1)) - 1 if match else -1
    return index if 0 <= index < listed else None


def _day(value: str | None) -> date | None:
    """A model's day for an episode; a date with a time is its day."""
    try:
        return date.fromisoformat((value or "")[:10])
    except ValueError:
        return None


def sort_output(
    out: DumpExtraction, text: str, zone: ZoneInfo, open_titles: Sequence[str] = (),
    *, said_on: date | None = None,
) -> Sorted:  # fmt: skip
    """Keep what the dump supports: every entry must quote it, and a person links only when
    the dump names them; an open item is closed or moved only by the words that say so, and
    is never added a second time. Pure, so SakhaMemBench scores exactly what the app would
    store."""

    def said(name: str | None) -> str | None:
        return name if name and quoted(name, text) else None

    def draft(
        kind: ItemKind, content: ItemContent, due: str | None, *, remind: bool = False,
        direction: Direction | None = None,
    ) -> Draft:  # fmt: skip
        due_at, all_day = local_due(due, zone)
        remind_at = remind_for(due_at, all_day, zone) if remind else None
        return Draft(kind, content, due_at, all_day, remind_at, direction)

    spans = planted(text)
    untrusted = planted(text, any_message=True)

    def kept(quote: str) -> bool:
        return supported(quote, text, spans)

    held = {normalize(t) for t in open_titles}
    # One entry per thing: a promise is not also a task, a task not also a note, and a title
    # is stored once.
    taken = {normalize(p.quote) for p in out.commitments if kept(p.quote)}
    items: list[Draft] = []
    facts: list[FactOut] = []
    dropped = 0
    for task in out.tasks:
        if not kept(task.quote):
            dropped += 1
            continue
        if normalize(task.title) in held or normalize(task.quote) in taken:
            continue
        held.add(normalize(task.title))
        taken.add(normalize(task.quote))
        content = ItemContent(title=task.title, quote=task.quote, person=said(task.person))
        items.append(draft("task", content, task.due, remind=task.remind))
    for promise in out.commitments:
        if not kept(promise.quote):
            dropped += 1
            continue
        if normalize(promise.title) in held:
            continue
        held.add(normalize(promise.title))
        person = said(promise.person)
        content = ItemContent(title=promise.title, quote=promise.quote, person=person)
        items.append(draft("commitment", content, promise.due, direction=promise.direction))
    for note in out.notes:
        if not kept(note.quote):
            dropped += 1
            continue
        if normalize(note.quote) in taken or normalize(note.text) in held:
            continue  # the same words are already a task or a promise
        items.append(draft("note", ItemContent(title=note.text, quote=note.quote), None))
    untrusted_toks = _untrusted_tokens(text, untrusted)
    for fact in out.facts:
        if (
            not supported(fact.quote, text, untrusted)
            or is_chatter(fact.predicate, fact.value)
            or (fact.person and not said(fact.person))
            or (
                fact.kind in PREFERENCE_KINDS
                and bool(tokens(fact.value))
                and set(tokens(fact.value)) <= untrusted_toks
                and not (set(tokens(fact.value)) & set(tokens(fact.quote)))
            )
        ):
            dropped += 1
            continue
        facts.append(fact)
    goals = [g for g in out.goals if supported(g.quote, text, untrusted)]
    dropped += len(out.goals) - len(goals)
    done: list[int] = []
    for entry in out.done:
        index = ref(entry.item, len(open_titles))
        if index is None or not kept(entry.quote):
            dropped += 1
        elif index not in done:
            done.append(index)
    moved: list[Moved] = []
    for entry in out.moved:
        index = ref(entry.item, len(open_titles))
        due_at, all_day = local_due(entry.due, zone)
        if index is None or due_at is None or not kept(entry.quote) or index in done:
            dropped += 1
        else:
            moved.append(Moved(index, due_at, all_day))
    others = untrusted
    taken |= {normalize(d.content.quote) for d in items}
    episodes: list[EpisodeDraft] = []
    episode_seen: set[tuple[date | None, str]] = set()
    for episode in out.episodes:
        day = _day(episode.day)
        ahead = said_on is not None and day is not None and day > said_on
        if (
            ahead
            or (not episode.day and told_ahead(episode.quote))
            or not supported(episode.quote, text, others)
        ):
            dropped += 1  # a plan, an invention, or what someone else wrote
            continue
        quote = normalize(episode.quote)
        if quote in taken:
            continue  # the same words are already an item
        resolved_day = day or said_on
        if (resolved_day, quote) in episode_seen:
            continue
        episode_seen.add((resolved_day, quote))
        episodes.append(_episode(episode, resolved_day, text, others))
    return Sorted(items, facts, dropped, goals, done, moved, episodes)


def _episode(
    episode: EpisodeOut, day: date | None, text: str, others: list[tuple[int, int]]
) -> EpisodeDraft:
    """Only names the dump says and a feeling in the person's own words; health and money
    are highly sensitive whatever the model rated them, as for a fact."""
    private = is_sensitive(f"{episode.quote} {episode.feeling or ''}")
    return EpisodeDraft(
        quote=episode.quote,
        day=day,
        people=tuple(dict.fromkeys(p for p in episode.people if supported(p, text, others))),
        places=tuple(dict.fromkeys(p for p in episode.places if supported(p, text, others))),
        feeling=episode.feeling
        if episode.feeling and supported(episode.feeling, text, others)
        else None,
        sensitivity="high" if private else episode.sensitivity,
    )


def _day_said(said_on: str | None) -> datetime | None:
    """A local ISO date the model wrote, as the start of that day; anything else is nothing."""
    if not said_on:
        return None
    try:
        return datetime.combine(date.fromisoformat(said_on.strip()), time(), tzinfo=UTC)
    except ValueError:
        return None


def fact_candidate(
    fact: FactOut, event_id: UUID | None = None, aliases: tuple[str, ...] = ()
) -> Candidate:
    """What the warm path asks the memory write gate to store for one extracted fact: with
    `replaces` the slot it ends, and with `said_on` (a local date) the day it holds from."""
    return Candidate(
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
        valid_from=_day_said(fact.said_on),
        replaces_predicate=fact.replaces or None,
        evidence_event_ids=(event_id,) if event_id else (),
        subject_aliases=aliases,
    )


async def _apply(
    session: AsyncSession, keyring: Keyring, user_id: UUID, event_id: UUID, text: str,
    zone: ZoneInfo, out: DumpExtraction, open_items: Sequence[tuple[Item, ItemContent]] = (),
    spoken_at: datetime | None = None,
) -> tuple[dict[str, int], list[GoalOut]]:  # fmt: skip
    """Stores the items and facts, closes or moves the open items the dump says; returns the
    counts and the goals to propose. A fact it replaces ends on the day the dump was said (its
    event's time), which is when the person said it and not when it was sorted."""
    said_on = (spoken_at or datetime.now(UTC)).astimezone(zone).date()
    titles = [c.title for _, c in open_items]
    sorted_out = sort_output(out, text, zone, titles, said_on=said_on)
    counts = dict.fromkeys(COUNTS, 0)
    counts["dropped"] = sorted_out.dropped
    # Memory's one writer from the start: the items name people, made or given aliases
    # below, and a chat turn beside this sorting made the same new person twice.
    await one_writer(session, user_id)
    sealer = Sealer(session, keyring, user_id)
    # A person's name in other scripts, only for names the dump itself says (ADR 0024).
    known = {normalize(p.name): tuple(a for a in p.aliases if a.strip())[:4]
             for p in out.people if quoted(p.name, text)}  # fmt: skip

    def aliases(name: str | None) -> tuple[str, ...]:
        return known.get(normalize(name), ()) if name else ()

    for draft in sorted_out.items:
        person = draft.content.person
        item_id = uuid7()
        session.add(
            Item(
                id=item_id,
                user_id=user_id,
                kind=draft.kind,
                due_at=draft.due_at,
                all_day=draft.all_day,
                remind_at=draft.remind_at,
                direction=draft.direction,
                person_entity_id=(
                    await resolve_entity(sealer, session, person, "person", aliases(person))
                    if person
                    else None
                ),
                source_event_id=event_id,
                content=await sealer.seal("items", item_id, draft.content),
            )
        )
        key = {"task": "tasks", "commitment": "commitments", "note": "notes"}[draft.kind]
        counts["reminders" if draft.remind_at else key] += 1
    now = datetime.now(UTC)
    for index in sorted_out.done:
        closed = await session.scalar(
            update(Item)
            .where(Item.id == open_items[index][0].id, Item.status == "open")
            .values(status="done", updated_at=now)
            .returning(Item.id)
        )
        counts["completed"] += closed is not None
    for move in sorted_out.moved:
        item = open_items[move.index][0]
        if item.kind == "note":  # listed to be retired, never dated
            continue
        # The reminder moves too.
        remind_at = (
            remind_for(move.due_at, move.all_day, zone) if item.remind_at is not None else None
        )
        changed = await session.scalar(
            update(Item)
            .where(Item.id == item.id, Item.status == "open")
            .values(due_at=move.due_at, all_day=move.all_day, remind_at=remind_at, updated_at=now)
            .returning(Item.id)
        )
        counts["moved"] += changed is not None
    unsure: list[UUID] = []  # facts this stretch left for the person to confirm
    for fact in sorted_out.facts:
        candidate = fact_candidate(fact, event_id, aliases(fact.person))
        outcome = await remember(
            session, keyring, user_id, candidate, actor="extractor", now=spoken_at
        )
        if outcome.action != "rejected":
            counts["facts"] += 1
            if outcome.fact_id is not None and outcome.status in ("pending", "conflict"):
                unsure.append(outcome.fact_id)
    for episode in sorted_out.episodes:
        episode_id = uuid7()
        registry_version, prompt = current_writer()
        kept = EpisodeContent(
            quote=episode.quote, people=list(episode.people), places=list(episode.places),
            feeling=episode.feeling, sensitivity=episode.sensitivity,
        )  # fmt: skip
        session.add(
            Episode(
                id=episode_id,
                user_id=user_id,
                source_event_id=event_id,
                day=episode.day or said_on,
                content=await sealer.seal("episodes", episode_id, kept),
                registry_version=registry_version,
                prompt=prompt,
            )
        )
        counts["episodes"] += 1
    await session.flush()
    if unsure:
        # What the stretch left unconfirmed is asked about on one card, in the language it was
        # said in, under the day's budget (report 53 section 4, A-107): the person keeps what
        # is right with a tap, and fixes the rest in words.
        from pa_sakha_core.chat import language_of  # chat imports this module
        from pa_sakha_core.questions import ask_after_stretch

        left = await load_facts(sealer, session, ("pending", "conflict"))
        await ask_after_stretch(
            session, keyring, user_id, [f for f in left if f.row.id in unsure],
            language=language_of(text), now=spoken_at,
        )  # fmt: skip
    return counts, sorted_out.goals


def proposable(goals: list[GoalOut]) -> list[GoalOut]:
    """The goals that become cards: a personal one is not proposed, since item titles reach
    every chat prompt, as in onboarding."""
    return [g for g in goals if not is_personal(f"{g.title} {g.why or ''}")]


async def propose_goals(
    db: AsyncSession, sessions: async_sessionmaker[AsyncSession], keyring: Keyring,
    user_id: UUID, timezone: str, goals: list[GoalOut],
) -> None:  # fmt: skip
    """Each goal the dump states becomes an approval card, written in `db`, the transaction
    that stores the capture as sorted; it joins the hierarchy only when the person approves
    it (ADR 0024)."""
    goals = proposable(goals)
    if not goals:
        return
    # Imported here: the tools read items through this module.
    from pa_sakha_core.agent.guard import Guard
    from pa_sakha_core.agent.policy import Session
    from pa_sakha_core.agent.tools import user_tools

    tools = user_tools(sessions, keyring, user_id, timezone)
    guard = Guard(
        tools, sessions, keyring, user_id, Session(tools=frozenset({"add_goal"})), timezone=timezone
    )
    for goal in goals:
        args = {"kind": "goal", "title": goal.title, "why": goal.why, "target": goal.target}
        await guard.propose(
            "add_goal",
            {k: v for k, v in args.items() if v},
            "a goal from your brain dump",
            db=db,
        )
