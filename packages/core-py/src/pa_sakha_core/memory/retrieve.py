"""Memory retrieval in the application over the user's decrypted facts (ADR 0021, 0026).

Candidates are active facts inside their validity window; chat also asks for pending ones
(a model's reading of the user's words that the user has not confirmed, Q-36), which come
back marked so the answer can say so and ask.

Score = lexical match (IDF-weighted, Devanagari and Latin) + entity match (names and aliases in
the query) + a little confidence and recency. Only facts inside their validity window are
candidates. High-sensitivity facts surface only when the query matches their own words, so a
work-planning question never pulls up a health note (cross-domain leakage, report 03 section
8.6). Sharing a word is a loose test ("this month's rent" shares "month" with a salary), so
a turn that writes for someone else asks for none of them at all (`hide_sensitive`).

Decrypting and tokenizing every fact per question took over a second at 20,000 facts, so
each process keeps a user's decrypted, tokenized facts in memory (ADR 0026, step one) and
reuses them while `users.memory_version` is unchanged: one row read per question, a rebuild
only after the user's memory changed. Nothing decrypted leaves the process or reaches disk;
an idle user's memory is dropped after `IDLE_S`, and at most `MAX_USERS` are kept. Deleting an
account drops it at once in the deleting process and within `IDLE_S` in every other one.
"""

import math
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Fact, User
from pa_sakha_core.memory.gate import FactContent
from pa_sakha_core.memory.store import Sealer, load_entities, load_facts
from pa_sakha_core.memory.text import normalize, tokens

ENTITY_BONUS = 2.0
RECENCY_DAYS = 180.0
IDLE_S = 900.0
MAX_USERS = 256


@dataclass(frozen=True)
class Hit:
    fact_id: UUID
    kind: str
    content: FactContent
    confidence: float
    score: float
    confirmed: bool = True  # False: pending, the user has not said it is right


@dataclass(frozen=True)
class _Fact:
    id: UUID
    kind: str
    confidence: float
    recorded_at: datetime
    valid_to: datetime | None
    entities: frozenset[UUID]
    pending: bool
    content: FactContent
    own: frozenset[str]  # its predicate, value and domain
    doc: frozenset[str]  # those, its subject and the names of the people it links


@dataclass(frozen=True)
class Snapshot:
    """One user's active and pending facts at one memory version, ready to score."""

    version: int
    facts: list[_Fact]
    postings: dict[str, list[int]]  # token: positions in `facts`
    by_entity: dict[UUID, list[int]]
    names: dict[UUID, list[str]]  # entity: normalized name and aliases
    idf: dict[str, float]


class MemoryCache:
    """Snapshots by user, least recently used first out, dropped after `idle_s` unused."""

    def __init__(
        self,
        max_users: int = MAX_USERS,
        idle_s: float = IDLE_S,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._max, self._idle, self._clock = max_users, idle_s, clock
        self._snapshots: OrderedDict[UUID, tuple[Snapshot, float]] = OrderedDict()

    def get(self, user_id: UUID, version: int) -> Snapshot | None:
        entry = self._snapshots.get(user_id)
        if entry is None:
            return None
        snapshot, used = entry
        if snapshot.version != version or self._clock() - used > self._idle:
            del self._snapshots[user_id]
            return None
        self._snapshots[user_id] = (snapshot, self._clock())
        self._snapshots.move_to_end(user_id)
        return snapshot

    def put(self, user_id: UUID, snapshot: Snapshot) -> None:
        self._snapshots[user_id] = (snapshot, self._clock())
        self._snapshots.move_to_end(user_id)
        now = self._clock()
        for stale in [u for u, (_, used) in self._snapshots.items() if now - used > self._idle]:
            del self._snapshots[stale]
        while len(self._snapshots) > self._max:
            self._snapshots.popitem(last=False)

    def drop(self, user_id: UUID) -> None:
        self._snapshots.pop(user_id, None)

    def __len__(self) -> int:
        return len(self._snapshots)


CACHE = MemoryCache()


async def snapshot(
    session: AsyncSession, keyring: Keyring, user_id: UUID, cache: MemoryCache = CACHE
) -> Snapshot | None:
    """The user's memory, from the cache when nothing changed since it was built. The version
    is read before the facts, so a snapshot is never older than its version says."""
    version = await session.scalar(select(User.memory_version).where(User.id == user_id))
    if version is None:  # deleted: nothing of theirs stays decrypted here
        cache.drop(user_id)
        return None
    if (cached := cache.get(user_id, version)) is not None:
        return cached
    sealer = Sealer(session, keyring, user_id)
    names = {
        e.id: [normalize(n) for n in (c.name, *c.aliases)]
        for e, c in await load_entities(sealer, session)
    }
    facts: list[_Fact] = []
    for f in await load_facts(sealer, session, ("active", "pending")):
        linked = frozenset(e for e in (f.row.subject_entity_id, f.row.object_entity_id) if e)
        own = frozenset(tokens(f"{f.content.predicate} {f.content.value} {f.content.domain}"))
        people = " ".join([f.content.subject, *(n for e in linked for n in names.get(e, []))])
        facts.append(
            _Fact(f.row.id, f.row.kind, float(f.row.confidence), f.row.recorded_at,
                  f.row.valid_to, linked, f.row.status == "pending", f.content, own,
                  own | frozenset(tokens(people)))
        )  # fmt: skip
    postings: dict[str, list[int]] = {}
    by_entity: dict[UUID, list[int]] = {}
    for i, fact in enumerate(facts):
        for token in fact.doc:
            postings.setdefault(token, []).append(i)
        for entity_id in fact.entities:
            by_entity.setdefault(entity_id, []).append(i)
    idf = {t: math.log(1 + len(facts) / len(p)) for t, p in postings.items()}
    built = Snapshot(version, facts, postings, by_entity, names, idf)
    cache.put(user_id, built)
    return built


async def retrieve(
    session: AsyncSession,
    keyring: Keyring,
    user_id: UUID,
    query: str,
    *,
    now: datetime | None = None,
    limit: int = 10,
    include_sensitive: bool = False,
    hide_sensitive: bool = False,
    include_pending: bool = False,
    mark_used: bool = True,
    cache: MemoryCache = CACHE,
) -> list[Hit]:
    now = now or datetime.now(UTC)
    memory = await snapshot(session, keyring, user_id, cache)
    if memory is None or not memory.facts:
        return []
    query_tokens = set(tokens(query))
    padded_query = f" {normalize(query)} "
    mentioned = {
        entity_id
        for entity_id, entity_names in memory.names.items()
        if any(f" {n} " in padded_query for n in entity_names)
    }
    candidates = {i for t in query_tokens for i in memory.postings.get(t, ())}
    candidates |= {i for e in mentioned for i in memory.by_entity.get(e, ())}

    hits: list[Hit] = []
    for i in candidates:
        f = memory.facts[i]
        if f.valid_to is not None and f.valid_to <= now:
            continue
        if f.pending and not include_pending:
            continue
        lexical = sum(memory.idf[t] for t in query_tokens & f.doc)
        entity = ENTITY_BONUS if f.entities & mentioned else 0.0
        if f.content.sensitivity == "high" and not include_sensitive:
            if hide_sensitive or not query_tokens & f.own:
                continue  # asked about the person or topic, not about this sensitive detail
        age_days = max((now - f.recorded_at).total_seconds() / 86_400, 0.0)
        recency = math.exp(-age_days / RECENCY_DAYS)
        score = lexical + entity + 0.5 * f.confidence + 0.5 * recency
        hits.append(Hit(f.id, f.kind, f.content, f.confidence, score, not f.pending))
    hits.sort(key=lambda h: (-h.score, h.fact_id))
    hits = hits[:limit]
    if mark_used and hits:
        await session.execute(
            update(Fact)
            .where(Fact.id.in_([h.fact_id for h in hits]))
            .values(use_count=Fact.use_count + 1, last_used_at=now)
        )
    return hits
