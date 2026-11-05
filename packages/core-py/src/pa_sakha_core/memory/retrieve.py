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
reuses them while `users.memory_version` is unchanged: one row read per question. Nothing
decrypted leaves the process; an idle user's memory is dropped after `IDLE_S`, and at most
`MAX_USERS` are kept, holding about `MAX_BYTES` together. Deleting an account drops it at
once in the deleting process and within `IDLE_S` in every other one.

A process that does not hold the user's memory loads their sealed index segment (step two):
the same facts as columns with their inverted index, sealed with the user's key. It then
reads only the facts and entities changed since the segment was built. Segments are written
off the request path (`store_index`, from the memory queue), and a trigger drops a user's
segment whenever a fact or an entity is deleted, so nothing a person deleted stays in one.

A segment also holds the facts' vectors from the local embedding model (ADR 0036,
`memory.embed`), made on the memory queue (`index_memory`). A turn's question in other words
than its facts' gets the facts nearest it in meaning only in the places the words left empty
(`retrieve_following`); without the model, or for a fact not yet embedded, retrieval is
lexical alone.
"""

import asyncio
import hashlib
import json
import logging
import math
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid7

from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.crypto import DecryptionError, KeyShreddedError
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Entity, Fact, IndexSegment, User
from pa_sakha_core.db.session import user_session
from pa_sakha_core.memory import embed, gate, text
from pa_sakha_core.memory.gate import FactContent
from pa_sakha_core.memory.store import Sealer, load_entities, load_facts
from pa_sakha_core.memory.text import (
    STOPWORDS,
    asks_about_self,
    fold,
    has_devanagari,
    indexed_tokens,
    is_relation,
    phonetic_key,
    tokens,
    with_relations,
    with_same_words,
)

if TYPE_CHECKING:
    import numpy as np
    from numpy.typing import NDArray

log = logging.getLogger(__name__)

ENTITY_BONUS = 2.0
RECENCY_DAYS = 180.0
IDLE_S = 900.0
MAX_USERS = 256
# What the cached memories may hold together in one process, by `Snapshot.size`: 256 users
# of 20,000 facts are about 3.9 GiB, in a task of 1 GiB (hardening backlog B10).
MAX_BYTES = 256 * 1024 * 1024
# Measured with tracemalloc on synthetic facts (2026-11-04): about 800 bytes a fact at 2,000
# and 20,000 facts, most of it per fact and the rest by its words and its postings.
BYTES_A_FACT = 600
BYTES_A_POSTING = 8
SEARCHED = ("active", "pending")  # the statuses retrieval looks at
# At most this many places go to the vector side (ADR 0036). Granite's cosines are close
# together (answers 0.71 to 0.80 on the recall benchmark, wrong fills 0.74 at the median), so
# no floor tells them apart, but every answer it found was among its first four, alone and
# among 2,000 other facts, and four cut a third of the facts that only fill the prompt.
FILL_AT_MOST = 4
REBASE_AT = 500
# Vectors made since the stored segment before a new one is sealed, or half the person's facts
# if fewer: sealing every capture's one new vector rewrote the whole segment each time, and a
# vector not yet sealed costs a cold process only a few milliseconds to make again.
VECTORS_AT = 100  # changed facts since the stored segment before a new one is written
SEGMENTS = "memory_index_segments"


@dataclass(frozen=True)
class Hit:
    fact_id: UUID
    kind: str
    content: FactContent
    confidence: float
    score: float
    confirmed: bool = True  # False: pending, the user has not said it is right


CONTENT_FIELDS = tuple(FactContent.model_fields)
_PREDICATE, _VALUE, _DOMAIN, _SENSITIVITY = (
    CONTENT_FIELDS.index(f) for f in ("predicate", "value", "domain", "sensitivity")
)
_SUBJECT = CONTENT_FIELDS.index("subject")
Names = dict[str, list[str]]  # entity id: name and aliases, as `text.fold` leaves them
Sounds = dict[tuple[bool, str], set[str]]  # (written in Devanagari, strict key): entity ids


def by_sound(names: Names) -> Sounds:
    """Every name by its script and strict phonetic key, so that `named_across_scripts` looks a
    word up instead of keying every name again: at 20,000 facts that was nine tenths of a warm
    retrieval."""
    sounds: Sounds = {}
    for entity_id, entity_names in names.items():
        for n in entity_names:
            sounds.setdefault((has_devanagari(n), phonetic_key(n, strict=True)), set()).add(
                entity_id
            )
    return sounds


class Columns(BaseModel):
    """A user's searched facts as parallel lists, one position a fact, and the inverted index
    over them: what a segment seals and what scoring reads. Loading one builds nothing per
    fact, which is what keeps a cold start inside the budget at 20,000 facts."""

    model_config = ConfigDict(ser_json_bytes="base64", val_json_bytes="base64")

    ids: list[str] = []
    kinds: list[str] = []
    confidence: list[float] = []
    recorded: list[float] = []  # seconds since the epoch
    valid_to: list[float | None] = []
    pending: list[bool] = []
    entities: list[list[str]] = []
    contents: list[list[str | None]] = []  # FactContent's fields, in CONTENT_FIELDS order
    postings: dict[str, list[int]] = {}  # token: positions
    by_entity: dict[str, list[int]] = {}
    # `embed.DIMS` int8 values a position, from the first; a position past the end or all
    # zero has no vector yet (a fact added since, or a highly sensitive one, never embedded).
    vectors: bytes = b""
    embedded_by: str = ""  # `embed.made_by` of the model and code that made them

    def add(self, row: Fact, content: FactContent, names: Names) -> None:
        self._append(
            str(row.id), row.kind, float(row.confidence), row.recorded_at.timestamp(),
            row.valid_to.timestamp() if row.valid_to else None, row.status == "pending",
            sorted(str(e) for e in (row.subject_entity_id, row.object_entity_id) if e),
            [getattr(content, f) for f in CONTENT_FIELDS], names,
        )  # fmt: skip

    def again(self, position: int, names: Names) -> None:
        """The fact at `position` once more at the end, indexed with today's names (the
        caller marks the old position dead)."""
        self._append(
            self.ids[position], self.kinds[position], self.confidence[position],
            self.recorded[position], self.valid_to[position], self.pending[position],
            self.entities[position], self.contents[position], names,
        )  # fmt: skip

    def own(self, position: int) -> frozenset[str]:
        """The words of the fact itself: its predicate, value and domain."""
        content = self.contents[position]
        return indexed_tokens(f"{content[_PREDICATE]} {content[_VALUE]} {content[_DOMAIN]}")

    def _append(
        self, fact_id: str, kind: str, confidence: float, recorded: float,
        valid_to: float | None, pending: bool, linked: list[str],
        content: list[str | None], names: Names,
    ) -> None:  # fmt: skip
        position = len(self.ids)
        self.ids.append(fact_id)
        self.kinds.append(kind)
        self.confidence.append(confidence)
        self.recorded.append(recorded)
        self.valid_to.append(valid_to)
        self.pending.append(pending)
        self.entities.append(linked)
        self.contents.append(content)
        # A fact is found by its own words, its subject and the names of the people it links.
        people = " ".join([str(content[_SUBJECT]), *(n for e in linked for n in names.get(e, []))])
        for token in self.own(position) | indexed_tokens(people):
            self.postings.setdefault(token, []).append(position)
        for entity_id in linked:
            self.by_entity.setdefault(entity_id, []).append(position)

    def without(self, dead: set[int]) -> Columns:
        """The same facts with the dead positions closed up, for sealing."""
        if not dead:
            return self
        keep = [i for i in range(len(self.ids)) if i not in dead]
        moved = {old: new for new, old in enumerate(keep)}

        def index(lists: dict[str, list[int]]) -> dict[str, list[int]]:
            closed = {k: [moved[i] for i in v if i in moved] for k, v in lists.items()}
            return {k: v for k, v in closed.items() if v}

        vectors = b"".join(self.vector(i) for i in keep) if self.vectors else b""

        return Columns(
            ids=[self.ids[i] for i in keep],
            kinds=[self.kinds[i] for i in keep],
            confidence=[self.confidence[i] for i in keep],
            recorded=[self.recorded[i] for i in keep],
            valid_to=[self.valid_to[i] for i in keep],
            pending=[self.pending[i] for i in keep],
            entities=[self.entities[i] for i in keep],
            contents=[self.contents[i] for i in keep],
            postings=index(self.postings),
            by_entity=index(self.by_entity),
            vectors=vectors,
            embedded_by=self.embedded_by,
        )

    def vector(self, position: int) -> bytes:
        """The position's vector, `embed.ZERO` when it has none."""
        size = embed.DIMS
        return self.vectors[position * size : (position + 1) * size] or embed.ZERO


@dataclass
class Snapshot:
    """One user's active and pending facts at one memory version, ready to score."""

    version: int
    columns: Columns
    names: Names
    # Positions changed or gone since the segment the columns came from; never scored.
    dead: set[int] = field(default_factory=set[int])
    idf: dict[str, float] = field(default_factory=dict[str, float])
    own: dict[int, frozenset[str]] = field(default_factory=dict[int, frozenset[str]])
    sounds: Sounds = field(default_factory=Sounds)
    near: Near | None = None  # the vectors as a matrix, built on the first question that asks
    unsealed: int = 0  # vectors made since the segment was sealed (`embed_facts`)
    size: int = 0  # bytes held, estimated (`BYTES_A_FACT`)

    def __post_init__(self) -> None:
        live = self.live
        self.idf = {t: math.log(1 + live / len(p)) for t, p in self.columns.postings.items()}
        self.sounds = by_sound(self.names)
        columns = self.columns
        words = sum(len(field or "") for row in columns.contents for field in row)
        postings = sum(len(p) for p in columns.postings.values())
        self.size = BYTES_A_FACT * len(columns.ids) + 2 * words + BYTES_A_POSTING * postings

    @property
    def live(self) -> int:
        return len(self.columns.ids) - len(self.dead)

    def own_words(self, position: int) -> frozenset[str]:
        if position not in self.own:
            self.own[position] = self.columns.own(position)
        return self.own[position]


class Near:
    """A snapshot's vectors as one int8 matrix, and which positions the vector side may show:
    those with a vector, not dead, and not highly sensitive (shown only for their own words,
    and a near meaning is not their own words); `own` holds those about the person."""

    def __init__(self, memory: Snapshot) -> None:
        import numpy as np

        facts, size = memory.columns, embed.DIMS
        self.source = facts.vectors  # the bytes it was built from: new vectors, a new matrix
        rows = len(facts.vectors) // size
        self.matrix = np.frombuffer(facts.vectors, dtype=np.int8, count=rows * size)
        self.matrix = self.matrix.reshape(rows, size)
        lengths = np.sqrt(np.einsum("ij,ij->i", self.matrix, self.matrix, dtype=np.int32))
        self.inverse: NDArray[np.float32] = (1 / np.maximum(lengths, 1)).astype(np.float32)
        shown = lengths > 0
        about_self = np.zeros(rows, dtype=bool)
        for i in range(rows):
            content = facts.contents[i]
            if i in memory.dead or content[_SENSITIVITY] == "high":
                shown[i] = False
            about_self[i] = content[_SUBJECT] == gate.SELF
        self.shown = np.flatnonzero(shown)
        self.own = np.flatnonzero(shown & about_self)

    def order(self, asked: bytes, *, own: bool) -> list[int]:
        """Positions by cosine with the question's vector, nearest first."""
        import numpy as np

        question = np.frombuffer(asked, dtype=np.int8)
        cosine = np.einsum("ij,j->i", self.matrix, question, dtype=np.int32) * self.inverse
        pool = self.own if own else self.shown
        return pool[np.argsort(-cosine[pool], kind="stable")].tolist()


class MemoryCache:
    """Snapshots by user, least recently used first out, dropped after `idle_s` unused, and
    no more than `max_users` or `max_bytes` (the one just put is kept, however big)."""

    def __init__(
        self,
        max_users: int = MAX_USERS,
        idle_s: float = IDLE_S,
        clock: Callable[[], float] = time.monotonic,
        max_bytes: int = MAX_BYTES,
    ) -> None:
        self._max, self._idle, self._clock = max_users, idle_s, clock
        self._max_bytes = max_bytes
        self._snapshots: OrderedDict[UUID, tuple[Snapshot, float]] = OrderedDict()
        self._bytes = 0

    def get(self, user_id: UUID, version: int) -> Snapshot | None:
        entry = self._snapshots.get(user_id)
        if entry is None:
            return None
        snapshot, used = entry
        if snapshot.version != version or self._clock() - used > self._idle:
            self.drop(user_id)
            return None
        self._snapshots[user_id] = (snapshot, self._clock())
        self._snapshots.move_to_end(user_id)
        return snapshot

    def put(self, user_id: UUID, snapshot: Snapshot) -> None:
        self.drop(user_id)
        self._snapshots[user_id] = (snapshot, self._clock())
        self._bytes += snapshot.size
        now = self._clock()
        for stale in [u for u, (_, used) in self._snapshots.items() if now - used > self._idle]:
            self.drop(stale)
        while len(self._snapshots) > 1 and (
            len(self._snapshots) > self._max or self._bytes > self._max_bytes
        ):
            self.drop(next(iter(self._snapshots)))

    def drop(self, user_id: UUID) -> None:
        entry = self._snapshots.pop(user_id, None)
        if entry is not None:
            self._bytes -= entry[0].size

    @property
    def bytes(self) -> int:
        """What the cached snapshots hold, estimated."""
        return self._bytes

    def __len__(self) -> int:
        return len(self._snapshots)


CACHE = MemoryCache()


def _content(fields: list[str | None]) -> FactContent:
    """A fact's content from its column. Not validated again: it was when it was sealed, and
    rating the sensitivity of 20,000 facts was most of a second on every cold start."""
    values: dict[str, Any] = dict(zip(CONTENT_FIELDS, fields, strict=True))
    return FactContent.model_construct(**values)


# Bumped by hand when a segment's meaning changes in a way the probe below cannot see.
LAYOUT = 1

# Facts in the scripts and spellings people use, built into a segment by this code to
# fingerprint it: the subject, predicate, value and domain of each, and the names of the one
# person each links.
_PROBE = (
    ("me", "lives in", "Kathmandu, near Ratna Park", "home", ["Sita Didi", "sita"]),
    ("Hari", "birthday", "जेठ १५", "people", ["Hari Bahadur", "हरि"]),
    ("Bina", "owes me", "2,000 rupees for the trek", "money", ["Bina", "Binu"]),
    ("me", "likes", "chiya and old films...", "leisure", ["Ama"]),
    ("Anil", "works at", "Himal Bank's Pokhara branch", "work", ["Anil K.C."]),
    ("me", "studies", "Loksewa prep; mornings ko class", "learning", ["Guru-ji"]),
    ("मायाँ", "जन्मदिन", "असोज ३", "people", ["माया", "Maya"]),
)


def _format() -> str:
    """A fingerprint of what a stored segment holds: its columns, the content fields, and
    what this code's tokenizing and indexing make of the probe facts (hardening backlog B9).
    A segment sealed by code that would build it otherwise is rebuilt instead of read; an
    edit that changes nothing a segment holds no longer makes every user start cold."""
    columns = Columns()
    for i, (subject, predicate, value, domain, aliases) in enumerate(_PROBE):
        person = f"e{i}"
        content = FactContent.model_construct(
            subject=subject, predicate=predicate, value=value, domain=domain
        )
        names: Names = {person: [text.fold(a) for a in aliases]}
        fields = [getattr(content, f, None) for f in CONTENT_FIELDS]
        columns._append(  # pyright: ignore[reportPrivateUsage]
            f"f{i}", "biographical", 0.9, 0.0, None, False, [person], fields, names
        )
    built = json.dumps(
        [LAYOUT, CONTENT_FIELDS, Columns.model_json_schema(), columns.model_dump(mode="json")],
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(built.encode()).hexdigest()[:16]


FORMAT = _format()


async def _from_segment(
    session: AsyncSession, sealer: Sealer, version: int, names: Names
) -> tuple[Columns, set[int]] | None:
    """The user's facts from their sealed segment, brought up to `version` with the rows
    changed since it was built, and the positions those changes made dead; None when there
    is no segment that can be trusted, and the caller decrypts everything as before."""
    row = await session.get(IndexSegment, sealer.user_id)
    if row is None or row.format != FORMAT:
        return None
    try:
        columns = await sealer.open(Columns, SEGMENTS, row.id, row.content)
    # A damaged blob, or a segment left under a key version that was destroyed since.
    except DecryptionError, KeyShreddedError, ValidationError:
        return None
    dead: set[int] = set()
    if row.version != version:
        mine, since = Fact.user_id == sealer.user_id, row.version
        changed = list(
            await session.scalars(
                select(Fact).where(mine, Fact.changed_version > since).order_by(Fact.id)
            )
        )
        renamed = list(
            await session.scalars(
                select(Entity.id).where(
                    Entity.user_id == sealer.user_id, Entity.changed_version > since
                )
            )
        )
        position = {fact_id: i for i, fact_id in enumerate(columns.ids)} if changed else {}
        for fact in changed:
            if (old := position.get(str(fact.id))) is not None:
                dead.add(old)
            if fact.status in SEARCHED:
                content = await sealer.open(FactContent, "facts", fact.id, fact.content)
                columns.add(fact, content, names)
        for entity_id in renamed:  # the facts that link it are found by its names
            for linked in list(columns.by_entity.get(str(entity_id), ())):
                if linked not in dead:
                    dead.add(linked)
                    columns.again(linked, names)
    # A deleted fact leaves no row to read. The delete trigger drops the segment, and this
    # count is the second lock on the same door: a forgotten fact must never come back.
    live = await session.scalar(
        select(func.count()).select_from(Fact).where(
            Fact.user_id == sealer.user_id, Fact.status.in_(SEARCHED)
        )
    )  # fmt: skip
    return (columns, dead) if live == len(columns.ids) - len(dead) else None


class Kept(BaseModel):
    """Of a stored segment, only its vectors: a segment sealed by other code is not read,
    but the vectors of the facts unchanged since it was built still hold, since `embedded_by`
    names the model and code that made them. A deploy that changes retrieval then costs no
    re-embedding."""

    model_config = ConfigDict(val_json_bytes="base64")

    ids: list[str] = []
    vectors: bytes = b""
    embedded_by: str = ""


async def _keep_vectors(session: AsyncSession, sealer: Sealer, columns: Columns) -> None:
    """Give `columns`, built by decrypting every fact, the stored segment's vectors for the
    facts that did not change since it was built."""
    row = await session.get(IndexSegment, sealer.user_id)
    if row is None:
        return
    try:
        kept = await sealer.open(Kept, SEGMENTS, row.id, row.content)
    except DecryptionError, KeyShreddedError, ValidationError:
        return
    size = embed.DIMS
    if not kept.vectors or len(kept.vectors) % size or len(kept.vectors) > len(kept.ids) * size:
        return
    changed = set(
        map(
            str,
            await session.scalars(
                select(Fact.id).where(
                    Fact.user_id == sealer.user_id, Fact.changed_version > row.version
                )
            ),
        )
    )
    old = Columns(ids=kept.ids, vectors=kept.vectors)
    position = {fact_id: i for i, fact_id in enumerate(kept.ids) if fact_id not in changed}
    columns.vectors = b"".join(
        old.vector(position[f]) if f in position else embed.ZERO for f in columns.ids
    )
    columns.embedded_by = kept.embedded_by


async def snapshot(
    session: AsyncSession, keyring: Keyring, user_id: UUID, cache: MemoryCache = CACHE
) -> Snapshot | None:
    """The user's memory: from the cache when nothing changed since it was built, else from
    their sealed segment and what changed since, else by decrypting every fact. The version
    is read before the facts, so a snapshot is never older than its version says."""
    version = await session.scalar(select(User.memory_version).where(User.id == user_id))
    if version is None:  # deleted: nothing of theirs stays decrypted here
        cache.drop(user_id)
        return None
    if (cached := cache.get(user_id, version)) is not None:
        return cached
    sealer = Sealer(session, keyring, user_id)
    names = {
        str(e.id): [fold(n) for n in (c.name, *c.aliases)]
        for e, c in await load_entities(sealer, session)
    }
    loaded = await _from_segment(session, sealer, version, names)
    if loaded is None:
        columns, dead = Columns(), set[int]()
        for f in await load_facts(sealer, session, SEARCHED):
            columns.add(f.row, f.content, names)
        await _keep_vectors(session, sealer, columns)
    else:
        columns, dead = loaded
    built = Snapshot(version, columns, names, dead)
    cache.put(user_id, built)
    return built


async def embed_facts(memory: Snapshot, embedder: embed.Embedder | None = None) -> int:
    """Vectors for the snapshot's facts that have none yet, every fact's after a change of
    model, on the indexing thread; the next `store_index` seals them. Highly sensitive facts
    are never embedded: the vector side never shows them. Off the request path and outside
    any transaction, since 20,000 facts take about a minute. The count embedded."""
    embedder = embedder or embed.current()
    if embedder is None:
        return 0
    facts, maker = memory.columns, embed.made_by(embedder)
    have = facts if facts.embedded_by == maker else Columns()
    missing = [
        i
        for i, content in enumerate(facts.contents)
        if i not in memory.dead and content[_SENSITIVITY] != "high" and have.vector(i) == embed.ZERO
    ]
    if not missing and facts.embedded_by == maker:
        return 0
    said = [
        embed.fact_text(str(c[_SUBJECT]), str(c[_PREDICATE]), str(c[_VALUE]))
        for c in (facts.contents[i] for i in missing)
    ]
    made = Columns(vectors=await embed.facts(embedder, said))
    new = {i: made.vector(n) for n, i in enumerate(missing)}
    facts.vectors = b"".join(new.get(i) or have.vector(i) for i in range(len(facts.ids)))
    facts.embedded_by = maker
    memory.near = None
    memory.unsealed += len(missing)
    return len(missing)


def _carry(old: Snapshot, new: Snapshot) -> None:
    """Give `new`, built while `old` was being embedded (the memory moved on), the vectors
    `old` made, by fact id: without them every one would be made again next time."""
    was, now = old.columns, new.columns
    if not was.vectors or not was.embedded_by:
        return
    if now.embedded_by != was.embedded_by:
        now.vectors, now.embedded_by = b"", was.embedded_by
    position = {fact_id: i for i, fact_id in enumerate(was.ids)}
    carried = 0
    vectors = list[bytes]()
    for i, fact_id in enumerate(now.ids):
        mine = now.vector(i)
        if mine == embed.ZERO and fact_id in position and i not in new.dead:
            mine = was.vector(position[fact_id])
            carried += mine != embed.ZERO
        vectors.append(mine)
    now.vectors = b"".join(vectors)
    new.near = None
    new.unsealed += carried


async def index_memory(
    sessions: async_sessionmaker[AsyncSession],
    keyring: Keyring,
    user_id: UUID,
    cache: MemoryCache = CACHE,
) -> bool:
    """What the memory queue does after it wrote: vectors for the new facts with no
    transaction open, then `store_index`. True when a segment was written."""
    async with user_session(sessions, user_id) as session:
        memory = await snapshot(session, keyring, user_id, cache)
    if memory is not None:
        await embed_facts(memory)
    async with user_session(sessions, user_id) as session:
        now = await snapshot(session, keyring, user_id, cache)
        if memory is not None and now is not None and now is not memory:
            _carry(memory, now)
        return await store_index(session, keyring, user_id, cache)


async def store_index(
    session: AsyncSession, keyring: Keyring, user_id: UUID, cache: MemoryCache = CACHE
) -> bool:
    """Off the request path (the memory queue, after it wrote): warms this process's cache
    and seals a new segment when the user has none, theirs was sealed by other code, facts
    were embedded since, or `REBASE_AT` facts changed since it was built. True when one was
    written."""
    memory = await snapshot(session, keyring, user_id, cache)
    if memory is None:
        return False
    stored = (
        await session.execute(
            select(IndexSegment.version, IndexSegment.format).where(IndexSegment.user_id == user_id)
        )
    ).one_or_none()
    enough = min(VECTORS_AT, len(memory.columns.ids) // 2 + 1)
    if stored is not None and stored.format == FORMAT and memory.unsealed < enough:
        drift = await session.scalar(
            select(func.count()).select_from(Fact).where(
                Fact.user_id == user_id, Fact.changed_version > stored.version
            )
        )  # fmt: skip
        if (drift or 0) < REBASE_AT:
            return False
    # The user's row lock, which a delete takes before it drops the segment: a forget in
    # flight has either moved the version on, and nothing is stored, or it waits and then
    # drops what is stored here.
    current = await session.scalar(
        select(User.memory_version).where(User.id == user_id).with_for_update(key_share=True)
    )
    if current != memory.version:
        return False
    segment_id, columns = uuid7(), memory.columns.without(memory.dead)
    values = {
        "id": segment_id,
        "version": memory.version,
        "format": FORMAT,
        "facts": len(columns.ids),
        "built_at": datetime.now(UTC),
        "content": await Sealer(session, keyring, user_id).seal(SEGMENTS, segment_id, columns),
    }
    await session.execute(
        pg_insert(IndexSegment)
        .values(user_id=user_id, **values)
        .on_conflict_do_update(index_elements=[IndexSegment.user_id], set_=values)
    )
    memory.unsealed = 0
    return True


async def told(
    session: AsyncSession,
    keyring: Keyring,
    user_id: UUID,
    *,
    now: datetime | None = None,
    cache: MemoryCache = CACHE,
) -> dict[str, int]:
    """How many confirmed facts about the user themselves each domain holds now. Counts
    only, from the same snapshot a search reads, so it costs no decryption of its own."""
    at = (now or datetime.now(UTC)).timestamp()
    memory = await snapshot(session, keyring, user_id, cache)
    counts: dict[str, int] = {}
    if memory is None:
        return counts
    facts = memory.columns
    for i, content in enumerate(facts.contents):
        until = facts.valid_to[i]
        if i in memory.dead or facts.pending[i] or (until is not None and until <= at):
            continue
        if content[_SUBJECT] == gate.SELF:
            domain = str(content[_DOMAIN])
            counts[domain] = counts.get(domain, 0) + 1
    return counts


def named_across_scripts(word: str, names: Names, sounds: Sounds | None = None) -> str | None:
    """The one entity whose name is `word` written in the other script ("माया" for "Maya"),
    by strict phonetic key; None when no entity or several answer. `sounds` is `by_sound(names)`
    when the caller has it."""
    key = phonetic_key(word, strict=True)
    if len(key) < 2:
        return None
    sounds = by_sound(names) if sounds is None else sounds
    found = sounds.get((not has_devanagari(word), key), set[str]())
    return next(iter(found)) if len(found) == 1 else None


def _named(names: Names, said: str, sounds: Sounds | None = None) -> set[str]:
    """The entities `said` names, by any of their names or across scripts."""
    padded = f" {fold(said)} "
    words = [t for t in text.normalize(said).split() if t not in STOPWORDS]
    sounds = by_sound(names) if sounds is None else sounds
    across = {e for t in words if (e := named_across_scripts(t, names, sounds)) is not None}
    return {e for e, ns in names.items() if any(f" {n} " in padded for n in ns)} | across


# Lines and predicates a line shows at most: what memory holds is listed, not all of it.
SLOTS_SHOWN, PREDICATES_SHOWN = 40, 12


async def known_slots(
    session: AsyncSession,
    keyring: Keyring,
    user_id: UUID,
    said: str,
    *,
    now: datetime | None = None,
    cache: MemoryCache = CACHE,
) -> list[str]:
    """The predicates memory holds for the person and for each person `said` names, as lines
    such as "Gita: lives in, works at" ("you" for the person). A dump that changes one is then
    sorted under the same predicate, so the new value supersedes the old (report 38, gap 4):
    worded another way, the old value stays true beside it. Predicates only, never a value,
    and none of a highly sensitive fact."""
    memory = await snapshot(session, keyring, user_id, cache)
    if memory is None:
        return []
    at = (now or datetime.now(UTC)).timestamp()
    named = _named(memory.names, said, memory.sounds)
    facts = memory.columns
    slots: dict[str, list[str]] = {}
    for i, content in enumerate(facts.contents):
        until = facts.valid_to[i]
        if i in memory.dead or facts.pending[i] or (until is not None and until <= at):
            continue
        if content[_SENSITIVITY] == "high":
            continue
        subject = str(content[_SUBJECT])
        if subject != gate.SELF and not any(
            e in named and fold(subject) in memory.names.get(e, []) for e in facts.entities[i]
        ):
            continue
        shown = slots.setdefault("you" if subject == gate.SELF else subject, [])
        predicate = str(content[_PREDICATE])
        if predicate not in shown and len(shown) < PREDICATES_SHOWN:
            shown.append(predicate)
    return [f"{who}: {', '.join(predicates)}" for who, predicates in slots.items()][:SLOTS_SHOWN]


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
    fill: bool = False,
    cache: MemoryCache = CACHE,
) -> list[Hit]:
    """The facts for `query`, best first; with `fill`, the places the words leave empty
    among `limit` go to the facts nearest it in meaning (`_filled`)."""
    now = now or datetime.now(UTC)
    hits, memory = await _ranked(
        session, keyring, user_id, query, now=now, limit=limit,
        include_sensitive=include_sensitive, hide_sensitive=hide_sensitive,
        include_pending=include_pending, cache=cache,
    )  # fmt: skip
    if fill and memory is not None:
        hits += await _filled(
            memory, query, hits, limit=limit, now=now, include_pending=include_pending
        )
    if mark_used and hits:
        await session.execute(
            update(Fact)
            .where(Fact.id.in_([h.fact_id for h in hits]))
            .values(use_count=Fact.use_count + 1, last_used_at=now)
        )
    return hits


async def _ranked(
    session: AsyncSession,
    keyring: Keyring,
    user_id: UUID,
    query: str,
    *,
    now: datetime,
    limit: int,
    include_sensitive: bool,
    hide_sensitive: bool,
    include_pending: bool,
    cache: MemoryCache,
) -> tuple[list[Hit], Snapshot | None]:
    """The lexical ranking, and the snapshot it read."""
    memory = await snapshot(session, keyring, user_id, cache)
    if memory is None or not memory.live:
        return [], memory
    facts = memory.columns
    query_tokens = set(tokens(query))
    # "dai" asks about a fact stored as "brother". A word no fact holds asks in everyday words
    # for the same thing ("boss" about "my manager"); a word some fact holds asks only for
    # itself, or a rare other word ("job title") would come before the facts in its own words
    # ("works at") once the others' facts make those words common.
    asked = with_relations(query_tokens)
    unheard = {
        t for t in asked if t not in facts.postings and f"~{phonetic_key(t)}" not in facts.postings
    }
    asked |= with_same_words(unheard)
    padded_query = f" {fold(query)} "
    mentioned = _named(memory.names, query, memory.sounds)
    lexical: dict[int, float] = {}
    matched_by_token: dict[int, set[str]] = {}
    for token in asked:
        idf = memory.idf.get(token, 0.0)
        for i in facts.postings.get(token, ()):
            lexical[i] = lexical.get(i, 0.0) + idf
            matched_by_token.setdefault(i, set()).add(token)
    for token in asked:
        pkey = phonetic_key(token)
        if len(pkey) < 2:
            continue
        key = f"~{pkey}"
        idf = memory.idf.get(key, 0.0)
        for i in facts.postings.get(key, ()):
            if token not in matched_by_token.get(i, ()):
                lexical[i] = lexical.get(i, 0.0) + idf
                matched_by_token.setdefault(i, set()).add(token)
    # One hop through the person's own relations: "my brother" names nobody, but a fact about
    # the person whose predicate is in the question ("brother") and whose whole value is
    # someone's name says who is meant. What is known of that person is then found as if they
    # had been named; a sensitive fact still needs its own words in the question. Onboarding
    # writes the link the other way round ("Hari is father"): there the whole value is the
    # relation and the subject is the name.
    by_name = {n: e for e, entity_names in memory.names.items() for n in entity_names}
    hop_words = set(query_tokens)
    for name in by_name:
        for following in padded_query.split(f" {name} ")[1:]:
            honorific = tokens(following.partition(" ")[0])
            if len(honorific) == 1 and is_relation(set(honorific)):
                hop_words.discard(honorific[0])
    hop_asked = with_relations(hop_words)
    for i in lexical:
        content = facts.contents[i]
        if i in memory.dead or facts.pending[i]:
            continue
        until = facts.valid_to[i]
        if until is not None and until <= now.timestamp():
            continue
        if content[_SUBJECT] == gate.SELF:
            name, relation = content[_VALUE], set(tokens(str(content[_PREDICATE])))
        else:
            name = content[_SUBJECT]
            value = fold(str(content[_VALUE]))
            value = value.removeprefix("my ").removeprefix("the user s ")
            relation = set(tokens(value))
            if not is_relation(relation) or tokens(str(content[_PREDICATE])):
                continue
        if not hop_asked & relation:
            continue  # before the name: across scripts it is looked for among every name
        related = by_name.get(fold(str(name)))
        if related is None:
            related = named_across_scripts(str(name), memory.names, memory.sounds)
        if related is not None:
            mentioned.add(related)
    # A shared verb like "live" must not return another person's facts once a kin query
    # has identified its subject. With no identified subject, keep the lexical matches.
    if mentioned and any(is_relation({word}) for word in query_tokens):
        lexical = {
            i: score
            for i, score in lexical.items()
            if not facts.entities[i] or any(entity in mentioned for entity in facts.entities[i])
        }
    linked = {i for e in mentioned for i in facts.by_entity.get(e, ())}
    # A question in the first person that names nobody is about the person, as a question
    # that names someone is about them: her own facts among the matches count as named.
    if not mentioned and asks_about_self(query):
        linked |= {i for i in lexical if facts.contents[i][_SUBJECT] == gate.SELF}

    at = now.timestamp()
    ranked: list[tuple[float, str, int]] = []
    for i in lexical.keys() | linked:
        if i in memory.dead:
            continue
        until = facts.valid_to[i]
        if until is not None and until <= at:
            continue
        if facts.pending[i] and not include_pending:
            continue
        if facts.contents[i][_SENSITIVITY] == "high" and not include_sensitive:
            asked_keys = {f"~{phonetic_key(t)}" for t in query_tokens if len(phonetic_key(t)) >= 2}
            if hide_sensitive or not (query_tokens | asked_keys) & memory.own_words(i):
                continue  # asked about the person or topic, not about this sensitive detail
        entity = ENTITY_BONUS if i in linked else 0.0
        age_days = max((at - facts.recorded[i]) / 86_400, 0.0)
        recency = math.exp(-age_days / RECENCY_DAYS)
        score = lexical.get(i, 0.0) + entity + 0.5 * facts.confidence[i] + 0.5 * recency
        ranked.append((-score, facts.ids[i], i))
    ranked.sort()
    hits = [
        Hit(
            UUID(facts.ids[i]),
            facts.kinds[i],
            _content(facts.contents[i]),
            facts.confidence[i],
            -negated,
            not facts.pending[i],
        )
        for negated, _, i in ranked[:limit]
    ]
    return hits, memory


async def _filled(
    memory: Snapshot,
    query: str,
    found: list[Hit],
    *,
    limit: int,
    now: datetime,
    include_pending: bool,
) -> list[Hit]:
    """The facts nearest `query` in meaning, for the places among `limit` the lexical ranking
    left empty, after it (report 46): never a highly sensitive fact, and for a question in the
    first person only the person's own facts. Fusing the two lists instead halved the rank of
    answers the words already find, so the words' order is never touched. Nothing without an
    embedder, or when the words filled every place."""
    embedder, facts = embed.current(), memory.columns
    if (
        embedder is None
        or len(found) >= limit
        or not facts.vectors
        or facts.embedded_by != embed.made_by(embedder)
    ):
        return []
    own = asks_about_self(query)

    def nearest() -> list[int]:
        # Off the event loop with the question's vector: at 20,000 facts the pass over the
        # matrix, and building it after new vectors, would hold every other request.
        asked = embedder.embed([query], query=True)
        near = memory.near
        if near is None or near.source is not facts.vectors:
            near = memory.near = Near(memory)
        return near.order(asked, own=own)

    try:
        nearest_first = await asyncio.to_thread(nearest)
    except Exception as exc:  # the words alone, as with no model
        log.warning("embedding a question failed: %s", type(exc).__name__)
        return []
    shown, at, extra = {h.fact_id for h in found}, now.timestamp(), list[Hit]()
    room = min(limit - len(found), FILL_AT_MOST)
    for i in nearest_first:
        if len(extra) >= room:
            break
        until = facts.valid_to[i]
        if (facts.pending[i] and not include_pending) or (until is not None and until <= at):
            continue
        if (fact_id := UUID(facts.ids[i])) not in shown:
            extra.append(
                Hit(fact_id, facts.kinds[i], _content(facts.contents[i]), facts.confidence[i],
                    0.0, not facts.pending[i])
            )  # fmt: skip
    return extra


# What the message before counts for, against the message itself (report 45, I12).
BEFORE_WEIGHT = 0.5


async def retrieve_following(
    session: AsyncSession,
    keyring: Keyring,
    user_id: UUID,
    query: str,
    before: str | None,
    *,
    now: datetime | None = None,
    limit: int = 10,
    hide_sensitive: bool = False,
    include_pending: bool = False,
    fill: bool = True,
    cache: MemoryCache = CACHE,
) -> list[Hit]:
    """`retrieve` for a message that may follow on from the person's message before it: "and
    when is it due?" names nothing, the message before named the task (report 45, I12). Both
    are asked, the earlier at `BEFORE_WEIGHT` of its score, and the best `limit` of the two
    kept. Only the message itself shows a highly sensitive fact: its own words must ask. With
    `fill`, the places still empty go to the facts nearest the message itself in meaning."""
    now = now or datetime.now(UTC)
    found, memory = await _ranked(
        session, keyring, user_id, query, now=now, limit=limit, include_sensitive=False,
        hide_sensitive=hide_sensitive, include_pending=include_pending, cache=cache,
    )  # fmt: skip
    if before:
        earlier = await retrieve(
            session, keyring, user_id, before, now=now, limit=limit, hide_sensitive=True,
            include_pending=include_pending, mark_used=False, cache=cache,
        )  # fmt: skip
        scored = {h.fact_id: h for h in found}
        for h in earlier:
            mine = scored.get(h.fact_id)
            weighed = (mine.score if mine else 0.0) + BEFORE_WEIGHT * h.score
            scored[h.fact_id] = replace(mine or h, score=weighed)
        found = sorted(scored.values(), key=lambda h: (-h.score, str(h.fact_id)))[:limit]
    if fill and memory is not None:
        found += await _filled(
            memory, query, found, limit=limit, now=now, include_pending=include_pending
        )
    if found:
        await session.execute(
            update(Fact)
            .where(Fact.id.in_([h.fact_id for h in found]))
            .values(use_count=Fact.use_count + 1, last_used_at=now)
        )
    return found
