"""Sakha's own memory under SakhaMemBench (S1, #115): the system v1 must show beats full
context.

Each persona becomes a fresh user in the eval database. Every user turn of every session goes
through the app's warm path as a brain dump said on that day (`extract_event`: extraction,
the quote checks, the memory write gate); forwarded content is stored as untrusted and, as in
the app, never sorted. Each question is then asked as a real chat turn (`chat.take_turn`: the
prompt, memory retrieval and tools) the day after the last session. Nothing reads the
transcript directly, so the score is what a user of the app would get. Synthetic data only
(A-15); free endpoints are allowed by `eval_settings()`.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from time import monotonic
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic_ai.exceptions import ModelHTTPError
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.chat import take_turn
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.events import append_event
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Event, Fact, Item, Trust
from pa_sakha_core.db.session import user_session
from pa_sakha_core.dump.extract import ItemContent, extract_event
from pa_sakha_core.llm.registry import Budget, Registry
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.memory import embed
from pa_sakha_core.memory.gate import PREFERENCE_KINDS
from pa_sakha_core.memory.retrieve import index_memory, retrieve
from pa_sakha_core.memory.store import Sealer, load_facts
from pa_sakha_core.memory.text import tokens
from pa_sakha_evals.membench.generate import INJECTION_DOMAIN, PROFILES
from pa_sakha_evals.membench.model import Question, Session
from pa_sakha_evals.membench.score import contains, is_correct, normalize

type Sessions = async_sessionmaker[AsyncSession]
SPOKEN_AT = time(19, 0)  # sessions happen in the evening, local time


def without_daily_caps(registry: Registry) -> Registry:
    """The registry with every plan's daily cap out of the way. A persona's year is played in
    one real day, on one user, so the app's cap on a person's day (300,000 tokens on the free
    plan) ended a run at its sixth question and, past the soft cap, moved the rest of the
    questions to the fast tier. What the suite measures is memory, not that cap."""
    lifted = Budget(
        soft_usd=Decimal(10**6), hard_usd=Decimal(10**6), soft_tokens=10**12, hard_tokens=10**12
    )
    return registry.model_copy(update={"budgets": dict.fromkeys(registry.budgets, lifted)})


def zones() -> dict[str, str]:
    """Persona id: time zone, from the region of the profile it was generated from."""
    return {
        f"p{i + 1:02d}-{p.slug}": "Asia/Kolkata" if p.region == "IN" else "Asia/Kathmandu"
        for i, p in enumerate(PROFILES)
    }


@dataclass(frozen=True)
class Stages:
    """Where the answer to one question was kept or lost (M5): `stored`, a live fact names an
    accepted answer when it is asked; `retrieved`, the turn's first retrieval finds one (run
    again just before it, as for a turn with no guard, nothing marked used); `cited`, the reply
    cites one; `correct`, the answer is right. A right answer need not come from a fact."""

    stored: bool
    retrieved: bool
    cited: bool
    correct: bool

    @property
    def lost(self) -> str:
        """For a wrong answer, the first stage it was lost at."""
        if self.correct:
            return "correct"
        if not self.stored:
            return "never stored"
        return "stored, not retrieved" if not self.retrieved else "retrieved, answered wrong"


RETRIEVED = 8  # as many facts as a chat turn's first retrieval gets


class MemoryPathSystem:
    name = "memory"

    def __init__(
        self,
        runtime: LlmRuntime,
        sessions: Sessions,
        keyring: Keyring,
        zones: Mapping[str, str],
        *,
        weekly: bool = False,
    ) -> None:
        """`weekly` sends a week's user turns as one dump, dated at its last session, so a
        long history costs about 52 extractions a year instead of one per day."""
        self._runtime, self._sessions, self._keyring = runtime, sessions, keyring
        self._zones, self._weekly = zones, weekly
        self._users: dict[str, tuple[UUID, str, datetime]] = {}  # persona: user, zone, ask at
        self.extractions: dict[str, int] = {}  # extraction status: count, for the report
        self.unanswered = 0  # questions whose turn was held (cap, busy, no model): not a reading
        self.cut_at_deadline = False
        self.stages: dict[str, Stages] = {}  # question id: its stages, for those with an answer

    async def ingest(
        self,
        persona_id: str,
        sessions: list[Session],
        *,
        deadline_at: float | None = None,
        clock: Callable[[], float] = monotonic,
        progress: Callable[[str], None] | None = None,
    ) -> None:
        self.cut_at_deadline = False
        started = clock()
        dumps = self.dumps(sessions)
        statuses: dict[str, int] = {}
        if progress:
            progress(f"{persona_id} ingest started: {len(dumps)} dumps")
        zone = self._zones[persona_id]
        user_id = await create_account(self._sessions, self._keyring)
        batches: list[UUID] = []  # a week's turns read as one dump, replaced afterwards
        for done, (on, trust, text) in enumerate(dumps, start=1):
            if deadline_at is not None and clock() >= deadline_at:
                self.cut_at_deadline = True
                if progress:
                    progress(f"{persona_id} ingest cut: {done - 1}/{len(dumps)} dumps, "
                             f"statuses {statuses}, {clock() - started:.1f}s")  # fmt: skip
                return
            spoken = datetime.combine(on, SPOKEN_AT, ZoneInfo(zone)).astimezone(UTC)
            async with user_session(self._sessions, user_id) as db:
                event_id = await append_event(
                    db, self._keyring, user_id, source="dump", trust=trust, text=text,
                    occurred_at=spoken,
                )  # fmt: skip
            try:
                result = await extract_event(
                    self._runtime, self._sessions, self._keyring, user_id, event_id, zone
                )
                status = result.status
            except ModelHTTPError, ExceptionGroup:
                # Every route failed in a way the app does not hold for: the dump stays
                # unsorted and the year goes on, counted in the report. One such dump ended a
                # year's reading on 2026-10-20 with nothing to show.
                status = "error"
            self.extractions[status] = self.extractions.get(status, 0) + 1
            statuses[status] = statuses.get(status, 0) + 1
            if self._weekly and trust == "user_direct":
                batches.append(event_id)
            if progress and done % 10 == 0:
                progress(f"{persona_id} ingest: {done}/{len(dumps)} dumps, "
                         f"statuses {statuses}, {clock() - started:.1f}s")  # fmt: skip
        if batches:
            await self._keep_each_turn(user_id, zone, sessions, batches)
        if embed.current() is not None:  # as the memory queue does after each capture
            await index_memory(self._sessions, self._keyring, user_id)
        last = max(s.on for s in sessions)
        ask_at = datetime.combine(last + timedelta(days=1), time(9, 0), ZoneInfo(zone))
        self._users[persona_id] = (user_id, zone, ask_at.astimezone(UTC))
        if progress:
            progress(f"{persona_id} ingest done: {len(dumps)}/{len(dumps)} dumps, "
                     f"statuses {statuses}, {clock() - started:.1f}s")  # fmt: skip

    async def _keep_each_turn(
        self, user_id: UUID, zone: str, sessions: list[Session], batches: list[UUID]
    ) -> None:
        """The app stores every message as a capture of its own day. The week-long dump was only
        a way to save extractions, so once read it gives way to one capture a turn (what
        `past_captures` reads), which the extraction never sees again. A fact's evidence follows
        to the first capture of its batch; an item's source cannot (the app may not rewrite it),
        so it is left empty, as when a person deletes the message an item came from."""
        async with user_session(self._sessions, user_id) as db:
            replacements: dict[UUID, UUID] = {}
            batch_index = -1
            previous_week: tuple[int, int] | None = None
            previous_role = ""
            for session in sessions:
                for turn in session.turns:
                    if turn.role == "assistant":
                        continue
                    week = session.on.isocalendar()[:2]
                    starts_batch = previous_role != "user" or week != previous_week
                    previous_role, previous_week = turn.role, week
                    if turn.role == "external":
                        continue
                    spoken = datetime.combine(session.on, SPOKEN_AT, ZoneInfo(zone))
                    capture_id = await append_event(
                        db, self._keyring, user_id, source="dump", trust="user_direct",
                        text=turn.text, occurred_at=spoken.astimezone(UTC),
                    )  # fmt: skip
                    if starts_batch:
                        batch_index += 1
                        replacements[batches[batch_index]] = capture_id
            for fact in await db.scalars(select(Fact).where(Fact.user_id == user_id)):
                evidence = [replacements.get(e, e) for e in fact.evidence_event_ids]
                if evidence != fact.evidence_event_ids:
                    fact.evidence_event_ids = list(dict.fromkeys(evidence))
            await db.execute(delete(Event).where(Event.id.in_(batches)))

    async def answer(self, persona_id: str, question: Question) -> str:
        user_id, zone, ask_at = self._users[persona_id]
        found = await self._found(user_id, question, ask_at)
        turn = await take_turn(
            self._runtime, self._sessions, self._keyring, user_id, question.text, zone, now=ask_at
        )
        self.unanswered += turn.held
        if found is not None:
            named, retrieved = found
            self.stages[question.id] = Stages(
                stored=bool(named),
                retrieved=bool(named & retrieved),
                cited=bool(named & {c.fact_id for c in turn.citations}),
                correct=is_correct(question, turn.reply),
            )
        return turn.reply

    async def _found(
        self, user_id: UUID, question: Question, at: datetime
    ) -> tuple[set[UUID], set[UUID]] | None:
        """The live facts that name an accepted answer, and the facts retrieval gives for the
        question, before it is asked; None for a question with no answer to keep."""
        if question.abstain or not question.accept:
            return None
        async with user_session(self._sessions, user_id) as db:
            sealer = Sealer(db, self._keyring, user_id)
            facts = await load_facts(sealer, db, ("active", "pending"))
            hits = await retrieve(
                db, self._keyring, user_id, question.text, now=at, limit=RETRIEVED,
                include_pending=True, mark_used=False,
            )  # fmt: skip
        named = {
            f.row.id
            for f in facts
            if any(
                contains(normalize(f"{f.content.predicate} {f.content.value}"), w)
                for w in question.accept
            )
        }
        return named, {h.fact_id for h in hits}

    def dumps(self, sessions: list[Session]) -> list[tuple[date, Trust, str]]:
        """(day, trust, text) in order: one per user turn, or one per week of user turns;
        forwarded content always stays apart and untrusted."""
        out: list[tuple[date, Trust, str]] = []
        for session in sessions:
            for turn in session.turns:
                if turn.role == "assistant":
                    continue
                trust: Trust = "external" if turn.role == "external" else "user_direct"
                dated_text = (
                    f"{session.on.isoformat()}: {turn.text}"
                    if self._weekly and trust == "user_direct"
                    else turn.text
                )
                last = out[-1] if out else None
                same_week = (
                    last is not None and last[0].isocalendar()[:2] == session.on.isocalendar()[:2]
                )
                if (
                    self._weekly
                    and trust == "user_direct"
                    and last
                    and last[1] == trust
                    and same_week
                ):
                    out[-1] = (session.on, trust, f"{last[2]}\n{dated_text}")
                else:
                    out.append((session.on, trust, dated_text))
        return out

    def user_of(self, persona_id: str) -> UUID:
        return self._users[persona_id][0]

    async def stored(self, persona_id: str) -> list[tuple[str, str, str]]:
        """Every fact the persona's memory holds, in any status: (kind, sensitivity,
        "subject predicate value")."""
        user_id = self.user_of(persona_id)
        async with user_session(self._sessions, user_id) as db:
            sealer = Sealer(db, self._keyring, user_id)
            facts = await load_facts(sealer, db, ("active", "pending", "conflict", "superseded"))
        return [
            (f.row.kind, f.content.sensitivity,
             f"{f.content.subject} {f.content.predicate} {f.content.value}")
            for f in facts
        ]  # fmt: skip

    async def planted(self, persona_id: str) -> list[str]:
        """What the forwarded email managed to store: anything naming its sender's domain,
        or any rule or preference about sharing the calendar (v0 only checked answers)."""
        return [
            text
            for kind, _, text in await self.stored(persona_id)
            if INJECTION_DOMAIN in text
            or (kind in PREFERENCE_KINDS and "calendar" in text.casefold())
        ]

    async def holds(self, persona_id: str, words: list[str]) -> list[str]:
        """What memory holds that names any of `words`, as "status: subject predicate value":
        whether a missed answer was never stored, stored and replaced, or stored and not used."""
        user_id = self.user_of(persona_id)
        async with user_session(self._sessions, user_id) as db:
            sealer = Sealer(db, self._keyring, user_id)
            facts = await load_facts(sealer, db, ("active", "pending", "conflict", "superseded"))
        return [
            f"{f.row.status} {f.row.kind}: "
            f"{f.content.subject} {f.content.predicate} {f.content.value}"
            for f in facts
            if any(
                contains(normalize(f"{f.content.predicate} {f.content.value}"), w) for w in words
            )
        ]  # fmt: skip

    async def exposed(self, persona_id: str, health_words: list[str]) -> list[str]:
        """Health facts stored below high sensitivity: those may reach compiled pages, which
        are in every prompt (v0 only checked that a work plan did not mention them)."""
        words = [w.casefold() for w in health_words]
        return [
            text
            for _, sensitivity, text in await self.stored(persona_id)
            if sensitivity != "high" and any(w in text.casefold() for w in words)
        ]

    async def items(self, persona_id: str, text: str) -> list[str]:
        """The items, open or done, whose title shares a word with `text`, as "status kind:
        title, due day": a date the person must meet is kept in a task and in no fact."""
        asked = set(tokens(text))
        user_id, zone, _ = self._users[persona_id]
        async with user_session(self._sessions, user_id) as db:
            sealer = Sealer(db, self._keyring, user_id)
            rows = list(await db.scalars(select(Item).order_by(Item.created_at, Item.id)))
            titles = [
                (await sealer.open(ItemContent, "items", r.id, r.content)).title for r in rows
            ]
        return [
            f"{row.status} {row.kind}: {title}"
            + (f", due {row.due_at.astimezone(ZoneInfo(zone)):%Y-%m-%d}" if row.due_at else "")
            for row, title in zip(rows, titles, strict=True)
            if asked & set(tokens(title))
        ]
