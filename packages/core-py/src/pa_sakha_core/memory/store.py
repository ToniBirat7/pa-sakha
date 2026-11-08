"""Curated memory writes (ADR 0006, ADR 0021): gate, reconcile, version, seal.

Automated writers (`actor` extractor or consolidator) never delete: a candidate is added,
reinforces a matching fact, supersedes an older value, or is flagged as a conflict. A user's
own `forget` deletes the fact and its versions. All calls take a session from `user_session`.
"""

import json
import re
from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from dataclasses import replace as with_fields
from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal, cast
from uuid import UUID, uuid7

from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from pa_sakha_core.crypto import field_aad, key_version_of, open_sealed, seal
from pa_sakha_core.db import undone
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import (
    Actor,
    Entity,
    EntityType,
    Fact,
    FactStatus,
    FactVersion,
    User,
)
from pa_sakha_core.llm.registry import prompt_hash
from pa_sakha_core.memory.gate import (
    AREAS,
    SELF,
    TRUST_RANK,
    Candidate,
    FactContent,
    gate,
    names_the_person,
    status_for,
)
from pa_sakha_core.memory.text import across_scripts, fold, normalize, phonetic_key

Action = Literal["added", "reinforced", "superseded", "conflict", "rejected"]
LIVE: tuple[FactStatus, ...] = ("active", "pending", "conflict")


class UnfitContent(ValueError):
    """Opened content that does not fit its model. Pydantic's own error quotes the input, the
    person's words, into the journal and DBOS's unsealed error column; this one names only
    the table and the model."""


def _fit[M: BaseModel](model: type[M], table: str, raw: bytes, context: dict[str, object]) -> M:
    try:
        return model.model_validate_json(raw, context=context)
    except ValidationError as error:
        problems = error.error_count()
        raise UnfitContent(f"{table} content does not fit {model.__name__} ({problems})") from None


class EntityContent(BaseModel):
    name: str
    aliases: list[str] = []


class VersionContent(BaseModel):
    fact: FactContent
    reason: str


@dataclass(frozen=True)
class Outcome:
    action: Action
    fact_id: UUID | None
    status: FactStatus | None
    reason: str = ""


@dataclass(frozen=True)
class StoredFact:
    row: Fact
    content: FactContent


class Sealer:
    """Seals and opens memory blobs for one user, unwrapping each key version once."""

    def __init__(self, session: AsyncSession, keyring: Keyring, user_id: UUID) -> None:
        self._session, self._keyring, self.user_id = session, keyring, user_id
        self._keys: dict[int, bytes] = {}
        self._current: int | None = None
        # Private text is kept only for this Sealer, never in a process-wide cache.
        self._sensitivity_cache: dict[str, bool] = {}

    async def seal(
        self, table: str, row_id: UUID, model: BaseModel, column: str = "content"
    ) -> bytes:
        if self._current is None:
            self._current, key = await self._keyring.current(self._session, self.user_id)
            self._keys[self._current] = key
        aad = field_aad(self.user_id, table, column, row_id)
        return seal(
            self._keys[self._current], self._current, model.model_dump_json().encode(), aad=aad
        )

    async def open[M: BaseModel](
        self, model: type[M], table: str, row_id: UUID, blob: bytes, column: str = "content"
    ) -> M:
        raw = await self._open_raw(table, row_id, blob, column)
        return _fit(model, table, raw, {"sensitivity_cache": self._sensitivity_cache})

    async def open_matching_fact(
        self, row_id: UUID, blob: bytes, predicate: str
    ) -> FactContent | None:
        """Validate only facts in the requested slot after opening their sealed content."""
        raw = await self._open_raw("facts", row_id, blob)
        data: object = json.loads(raw)
        if isinstance(data, dict):
            field = cast(dict[str, object], data).get("predicate")
            if isinstance(field, str) and normalize(field) != predicate:
                return None
        return _fit(FactContent, "facts", raw, {"sensitivity_cache": self._sensitivity_cache})

    async def open_raw(
        self, table: str, row_id: UUID, blob: bytes, column: str = "content"
    ) -> bytes:
        """The sealed bytes opened, as they were stored (the export reads every place so)."""
        return await self._open_raw(table, row_id, blob, column)

    async def _open_raw(
        self, table: str, row_id: UUID, blob: bytes, column: str = "content"
    ) -> bytes:
        version = key_version_of(blob)
        if version not in self._keys:
            self._keys[version] = await self._keyring.get(self._session, self.user_id, version)
        aad = field_aad(self.user_id, table, column, row_id)
        return open_sealed(self._keys[version], blob, aad=aad)


async def load_entities(
    sealer: Sealer, session: AsyncSession
) -> list[tuple[Entity, EntityContent]]:
    rows = await session.scalars(
        select(Entity).where(Entity.user_id == sealer.user_id).order_by(Entity.id)
    )
    return [(e, await sealer.open(EntityContent, "entities", e.id, e.content)) for e in rows]


ANYONE = object()  # `load_facts(about=...)`: facts about every subject


async def load_facts(
    sealer: Sealer,
    session: AsyncSession,
    statuses: tuple[FactStatus, ...] = LIVE,
    *,
    about: object = ANYONE,
    predicate: str | None = None,
) -> list[StoredFact]:
    """The person's facts in these statuses, opened. `about` narrows them in the database to
    one subject: an entity's id, or None for the person themselves. The subject is a plain
    column, so a write about one person does not have to open what is known about everyone
    else (report 29, G5). `predicate` skips full validation of facts outside that slot,
    after each sealed blob has been authenticated and opened."""
    # In write order (ids are UUIDv7): heap order changes once rows are updated or vacuumed,
    # and retrieval's ties and `known_slots` follow this order.
    query = (
        select(Fact)
        .where(Fact.user_id == sealer.user_id, Fact.status.in_(statuses))
        .order_by(Fact.id)
    )
    if about is not ANYONE:
        query = query.where(
            Fact.subject_entity_id.is_(None) if about is None else Fact.subject_entity_id == about
        )
    rows = await session.scalars(query)
    if predicate is None:
        return [
            StoredFact(f, await sealer.open(FactContent, "facts", f.id, f.content)) for f in rows
        ]
    wanted = normalize(predicate)
    matched: list[StoredFact] = []
    for fact in rows:
        content = await sealer.open_matching_fact(fact.id, fact.content, wanted)
        if content is not None:
            matched.append(StoredFact(fact, content))
    return matched


EARLIER_SHOWN = 3  # earlier values shown for one current fact, newest first


async def earlier_values(
    sealer: Sealer, session: AsyncSession, fact_ids: list[UUID]
) -> dict[UUID, list[StoredFact]]:
    """For each fact, the values it replaced, newest first, followed back along
    `superseded_by`: what a question about before a change needs ("which city did I live in
    before I moved?"), and retrieval searches current facts only (report 38)."""
    found: dict[UUID, list[StoredFact]] = {i: [] for i in fact_ids}
    heads = {i: i for i in fact_ids}  # whose predecessor is looked up next: the fact asked
    for _ in range(EARLIER_SHOWN):
        if not heads:
            break
        rows = await session.scalars(
            select(Fact).where(
                Fact.user_id == sealer.user_id,
                Fact.status == "superseded",
                Fact.superseded_by.in_(list(heads)),
            )
        )
        before: dict[UUID, Fact] = {}
        for row in rows:
            # Of two values one fact replaced, the later is the one right before it.
            if row.superseded_by is None:
                continue
            kept = before.get(row.superseded_by)
            if kept is None or kept.recorded_at < row.recorded_at:
                before[row.superseded_by] = row
        following: dict[UUID, UUID] = {}
        for head, asked in heads.items():
            if (row := before.get(head)) is not None:
                content = await sealer.open(FactContent, "facts", row.id, row.content)
                found[asked].append(StoredFact(row, content))
                following[row.id] = asked
        heads = following
    return found


def _names(content: EntityContent) -> set[str]:
    return {normalize(n) for n in (content.name, *content.aliases)}


def own_names(value: str) -> list[str]:
    """A name fact's value as the names it gives the person: the whole, folded, and the first
    word, which is what people are called ("Birat" for "Birat Gautam"); report 53 section 2.3."""
    whole = fold(value)
    return list(dict.fromkeys(n for n in (whole, whole.partition(" ")[0]) if n))


async def load_own_names(sealer: Sealer, session: AsyncSession) -> set[str]:
    """The person's own names from their confirmed name facts, folded."""
    return {
        n
        for f in await load_facts(sealer, session, ("active",), about=None)
        if names_the_person(f.content.subject, f.content.predicate)
        for n in own_names(f.content.value)
    }


async def resolve_entity(
    sealer: Sealer,
    session: AsyncSession,
    name: str,
    entity_type: EntityType,
    aliases: tuple[str, ...] = (),
) -> UUID | None:
    """The entity called `name` (or one of its aliases), created if new; None for the user.

    Aliases come from the extracting model (ADR 0024), so they are trusted only as far as
    they cannot merge two people: when they match several entities the spoken name alone
    decides, and an alias that already names someone else is never added."""
    if normalize(name) == SELF:
        return None
    entities = [(e, c) for e, c in await load_entities(sealer, session) if e.type == entity_type]
    spoken = normalize(name)
    wanted = {spoken, *(normalize(a) for a in aliases)}
    matches = [(e, c) for e, c in entities if wanted & _names(c)]
    by_name = [(e, c) for e, c in matches if spoken in _names(c)]
    found = by_name[0] if by_name else matches[0] if len(matches) == 1 else None
    if found is None and not matches:
        # The same name in the other script ("Maya", "माया"), only when one entity answers.
        key = phonetic_key(spoken, strict=True)
        if len(key) >= 2:
            phonetic_matches = [
                (e, c)
                for e, c in entities
                if any(
                    across_scripts(spoken, n) and phonetic_key(n, strict=True) == key
                    for n in _names(c)
                )
            ]
            if len(phonetic_matches) == 1:
                found = phonetic_matches[0]
    if found is not None:
        entity, content = found
        taken = {n for e, c in entities if e.id != entity.id for n in _names(c)}
        missing = [
            a for a in dict.fromkeys((name, *aliases))
            if normalize(a) and normalize(a) not in _names(content) | taken
        ]  # fmt: skip
        if missing:
            content.aliases.extend(missing)
            entity.content = await sealer.seal("entities", entity.id, content)
            entity.updated_at = datetime.now(UTC)
        return entity.id
    if matches:  # the aliases point at several people and the name at none: keep them apart
        aliases = ()
    # The person themselves by one of their own names ("Keshav" when memory holds it as their
    # nickname), before a second person is made of them; only here, so a write about someone
    # already known opens none of the person's own facts.
    if fold(name) in await load_own_names(sealer, session):
        return None
    entity_id = uuid7()
    content = EntityContent(name=name, aliases=list(aliases))
    session.add(
        Entity(
            id=entity_id,
            user_id=sealer.user_id,
            type=entity_type,
            content=await sealer.seal("entities", entity_id, content),
        )
    )
    await session.flush()
    return entity_id


# The registry version and a hash of the instructions behind the writes in progress: set by
# the code that runs a model and then stores what it said, read when a version is written.
_WRITER: ContextVar[tuple[int, str] | None] = ContextVar("fact_writer", default=None)


@contextmanager
def written_by(registry_version: int, instructions: str, *also: str) -> Generator[None]:
    """Fact versions written inside record which registry and which words a model was
    working under (`prompt_hash`), so a bad prompt or model can be traced to what it wrote
    (ADR 0030)."""
    token = _WRITER.set((registry_version, prompt_hash(instructions, *also)))
    try:
        yield
    finally:
        _WRITER.reset(token)


def current_writer() -> tuple[int | None, str | None]:
    """The registry version and prompt hash of the model writing now, if any."""
    return _WRITER.get() or (None, None)


async def history(
    sealer: Sealer, session: AsyncSession, fact: Fact, content: FactContent, actor: Actor,
    change: str, reason: str,
) -> None:  # fmt: skip
    registry_version, prompt = current_writer()
    session.add(
        FactVersion(
            fact_id=fact.id,
            version=fact.version,
            user_id=sealer.user_id,
            actor=actor,
            change=change,
            registry_version=registry_version,
            prompt=prompt,
            content=await sealer.seal(
                "fact_versions", fact.id, VersionContent(fact=content, reason=reason)
            ),
        )
    )
    await session.flush()


async def one_writer(session: AsyncSession, user_id: UUID) -> None:
    """Hold the person's row until this transaction ends, so memory has one writer at a time
    (report 19 row 17). A write reads the facts and then decides; two at once, from two
    devices or from chat beside an extraction, each saw no such fact and each added it. The
    same lock the index writer takes (`retrieve.store_index`). Every writer takes it before
    it touches a fact: a fact's triggers lock this row too, so taking it afterwards in one
    place and first in another would let two writers wait on each other.

    The lock is the one an update of the row takes (`FOR NO KEY UPDATE`), not `FOR UPDATE`:
    that one also stops every insert into a table that refers to the person, so a chat
    message, an audit row or a new capture waited for the whole of a memory write (report
    29, D4). Writers still exclude each other, and an account deletion still waits."""
    await session.execute(select(User.id).where(User.id == user_id).with_for_update(key_share=True))


async def remember(
    session: AsyncSession,
    keyring: Keyring,
    user_id: UUID,
    candidate: Candidate,
    *,
    actor: Actor,
    now: datetime | None = None,
) -> Outcome:
    """Gate the candidate, then add, reinforce, supersede, or flag a conflict."""
    now = now or datetime.now(UTC)
    verdict = gate(candidate)
    if verdict.status is None:
        return Outcome("rejected", None, None, verdict.reason)
    await one_writer(session, user_id)
    sealer = Sealer(session, keyring, user_id)
    if not candidate.single_valued and not candidate.content.many:
        candidate = with_fields(
            candidate, content=candidate.content.model_copy(update={"many": True})
        )
    c = candidate.content
    subject_id = await resolve_entity(
        sealer, session, c.subject, candidate.subject_type, candidate.subject_aliases
    )
    if subject_id is None and c.subject != SELF:  # told by one of their own names
        c = c.model_copy(update={"subject": SELF})
        candidate = with_fields(candidate, content=c, subject_aliases=())
    object_id = (
        await resolve_entity(sealer, session, c.object, candidate.object_type) if c.object else None
    )
    same_slot = await load_facts(sealer, session, about=subject_id, predicate=c.predicate)
    for existing in same_slot:
        if normalize(existing.content.value) == normalize(c.value):
            if actor == "user" and existing.row.status in ("pending", "conflict"):
                # The person says the value that waits: that settles it, as a tap on its
                # card does; held on, it stayed beside the value it was to replace.
                await confirm(session, keyring, user_id, existing.row.id)
                return Outcome("reinforced", existing.row.id, "active")
            return await _reinforce(sealer, session, existing, candidate, actor, now)
    replaced = candidate.replaces_predicate
    if replaced and normalize(replaced) != normalize(c.predicate):
        # The slot the candidate says it replaces, worded another way (report 53 section
        # 3.3): its value ends as one under the same predicate would, with the same trust rule.
        same_slot += await load_facts(sealer, session, about=subject_id, predicate=replaced)
    current = [f for f in same_slot if f.row.status == "active"]
    if actor == "user" and candidate.single_valued and any(f.content.many for f in current):
        # A slot that holds several values ("allergic to", "likes") takes one more the person
        # says and replaces none of them: the chat tool and a correction write single values.
        # A value read for them (a dump) still waits beside the one it would replace (A-62).
        c = c.model_copy(update={"many": True})
        candidate = with_fields(candidate, content=c, single_valued=False)
    if candidate.single_valued and current:
        old = max(current, key=lambda f: f.row.recorded_at)
        if TRUST_RANK[candidate.trust] >= TRUST_RANK[old.row.trust] and verdict.status == "active":
            candidate = with_fields(candidate, content=kept_apart_as(old.content, c))
            fact_id = await _insert(
                sealer, session, candidate, "active", subject_id, object_id, actor
            )
            old.row.status, old.row.superseded_by = "superseded", fact_id
            old.row.valid_to = candidate.valid_from or now
            old.row.version += 1
            old.row.updated_at = now
            await history(
                sealer, session, old.row, old.content, actor, "supersede", "a newer value"
            )
            return Outcome("superseded", fact_id, "active")
        if agrees(old.content.value, c.value):  # the same thing in more or fewer words
            if set(normalize(c.value).split()) <= set(normalize(old.content.value).split()):
                return await _reinforce(sealer, session, old, candidate, actor, now)
            # It says more ("peanuts and shellfish" over "peanuts"): nothing lost, and no
            # conflict either; it waits to be confirmed, which supersedes the one held.
            fact_id = await _insert(
                sealer, session, candidate, "pending", subject_id, object_id, actor
            )
            return Outcome("added", fact_id, "pending", "says more than the fact held")
        fact_id = await _insert(
            sealer, session, candidate, "conflict", subject_id, object_id, actor
        )
        return Outcome("conflict", fact_id, "conflict", "contradicts a stronger or confirmed value")
    fact_id = await _insert(
        sealer, session, candidate, verdict.status, subject_id, object_id, actor
    )
    return Outcome("added", fact_id, verdict.status)


# Words that turn a value against what is held: never read as agreement ("not in Pokhara any
# more" holds every word of "Pokhara"). `normalize` parts "don't" into "don" and "t".
_DENIAL = frozenset(
    "not no never longer anymore former ex used stopped quit left moved t cannot nor without "
    "hoina haina chaina chhaina xaina hoena nai na होइन हैन छैन नभएको पहिले पूर्व छोडे छोडेँ".split()
)
# Nepali says no in the verb: "basdina", "mandaina", "garinna", "बस्दिनँ", "पर्दैन".
_DENYING_ENDS = ("aina", "ainan", "dina", "dinna", "daina", "inna", "unna", "दैन", "दैनन्", "छैन",
                 "छैनन्", "दिनँ", "दिन्न", "न्न", "होइन", "हैन")  # fmt: skip


def agrees(held: str, said: str) -> bool:
    """Whether `said` says what `held` says in more or fewer words: one's words hold all the
    other's, the figures are the same, and neither has a word of denial. The chatter suite,
    2026-11-08: "playing the madal on weekends" read from the sitting where the person had
    said "playing the madal" was held again in conflict."""
    x, y = set(normalize(held).split()), set(normalize(said).split())
    if not x or not y or (x | y) & _DENIAL or any(w.endswith(_DENYING_ENDS) for w in x | y):
        return False
    # Bounded runs, so thousands of digits never reach `int` (it refuses over 4,300).
    if set(re.findall(r"\d{1,15}", held.replace(",", ""))) != set(
        re.findall(r"\d{1,15}", said.replace(",", ""))
    ):
        return False
    return x <= y or y <= x


def kept_apart_as(held: FactContent, new: FactContent) -> FactContent:
    """A value that takes the place of one held, and comes unfiled, keeps the area that one
    was filed under: a rent read from a dump comes unfiled, and would otherwise go onto
    core.md, in every prompt, where the money it replaced never was (ADR 0034). Its own
    sensitivity stands: "lives with nobody" is not as private as the name it replaced."""
    if new.domain in AREAS or held.domain not in AREAS:
        return new
    return new.model_copy(update={"domain": held.domain})


async def _insert(
    sealer: Sealer, session: AsyncSession, candidate: Candidate, status: FactStatus,
    subject_id: UUID | None, object_id: UUID | None, actor: Actor,
) -> UUID:  # fmt: skip
    fact_id = uuid7()
    fact = Fact(
        id=fact_id,
        user_id=sealer.user_id,
        kind=candidate.kind,
        trust=candidate.trust,
        status=status,
        scope=candidate.scope,
        confidence=_confidence(candidate.confidence),
        subject_entity_id=subject_id,
        object_entity_id=object_id,
        valid_from=candidate.valid_from,
        valid_to=candidate.valid_to,
        evidence_event_ids=list(candidate.evidence_event_ids),
        version=1,
        content=await sealer.seal("facts", fact_id, candidate.content),
    )
    session.add(fact)
    await session.flush()
    await history(sealer, session, fact, candidate.content, actor, "add", status)
    return fact_id


async def _reinforce(
    sealer: Sealer, session: AsyncSession, existing: StoredFact, candidate: Candidate,
    actor: Actor, now: datetime,
) -> Outcome:  # fmt: skip
    row = existing.row
    combined = 1 - (1 - float(row.confidence)) * (1 - candidate.confidence)  # noisy-or
    row.confidence = _confidence(combined)
    row.evidence_event_ids = list(
        dict.fromkeys([*row.evidence_event_ids, *candidate.evidence_event_ids])
    )
    if TRUST_RANK[candidate.trust] > TRUST_RANK[row.trust]:
        row.trust = candidate.trust
    if row.status == "pending":
        row.status = status_for(row.trust, combined, existing.content.sensitivity)
    row.version += 1
    row.updated_at = now
    await history(sealer, session, row, existing.content, actor, "reinforce", candidate.trust)
    return Outcome("reinforced", row.id, row.status)  # pyright: ignore[reportArgumentType]


def _confidence(value: float) -> Decimal:
    return Decimal(str(round(min(max(value, 0.0), 0.999), 3)))


async def confirm(session: AsyncSession, keyring: Keyring, user_id: UUID, fact_id: UUID) -> None:
    """The user says a pending or conflicting fact is right; it becomes active and confirmed."""
    await one_writer(session, user_id)
    sealer = Sealer(session, keyring, user_id)
    # Read again under the lock: a copy read before it may be one another writer changed.
    fact = await session.get(Fact, fact_id, populate_existing=True)
    if fact is None or fact.status not in ("pending", "conflict"):
        return
    content = await sealer.open(FactContent, "facts", fact.id, fact.content)
    now = datetime.now(UTC)
    rivals = await session.scalars(
        select(Fact).where(
            Fact.user_id == user_id,
            Fact.status == "active",
            Fact.subject_entity_id.is_not_distinct_from(fact.subject_entity_id),
            Fact.id != fact.id,
        )
    )
    for rival in rivals if not content.many else ():  # one of several replaces none
        rival_content = await sealer.open(FactContent, "facts", rival.id, rival.content)
        if normalize(rival_content.predicate) == normalize(content.predicate):
            rival.status, rival.superseded_by, rival.valid_to = "superseded", fact.id, now
            rival.version += 1
            await history(sealer, session, rival, rival_content, "user", "supersede", "confirmed")
    fact.status, fact.trust, fact.updated_at = "active", "user_confirmed", now
    fact.version += 1
    await history(sealer, session, fact, content, "user", "confirm", "confirmed by the user")


async def correct(
    session: AsyncSession, keyring: Keyring, user_id: UUID, fact_id: UUID, value: str
) -> Outcome:
    """The user fixes a fact's value: the corrected value supersedes it at user trust."""
    await one_writer(session, user_id)
    sealer = Sealer(session, keyring, user_id)
    fact = await session.get(Fact, fact_id, populate_existing=True)
    if fact is None:
        return Outcome("rejected", None, None, "no such fact")
    content = await sealer.open(FactContent, "facts", fact.id, fact.content)
    fixed = Candidate(
        kind=fact.kind,  # pyright: ignore[reportArgumentType]
        content=content.model_copy(update={"value": value}),
        trust="user_direct",
        confidence=1.0,
        single_valued=True,
    )
    return await replace(session, keyring, user_id, fact_id, fixed)


async def replace(
    session: AsyncSession, keyring: Keyring, user_id: UUID, fact_id: UUID, candidate: Candidate
) -> Outcome:
    """The user says a fact changed or was wrong: `candidate` is remembered and the named fact
    is superseded by it whatever its predicate, in one write under the person's row lock. The
    founder's live test of 2026-11-07 corrected a name through a forget card and a second
    remember, because the chat model used another predicate and nothing joined the two."""
    await one_writer(session, user_id)
    sealer = Sealer(session, keyring, user_id)
    fact = await session.get(Fact, fact_id, populate_existing=True)
    if fact is None:
        return Outcome("rejected", None, None, "no such fact")
    content = await sealer.open(FactContent, "facts", fact.id, fact.content)
    candidate = with_fields(candidate, content=kept_apart_as(content, candidate.content))
    outcome = await remember(session, keyring, user_id, candidate, actor="user")
    if outcome.fact_id is None or outcome.fact_id == fact.id or fact.status == "superseded":
        return outcome
    now = datetime.now(UTC)
    fact.status, fact.superseded_by = "superseded", outcome.fact_id
    fact.valid_to = candidate.valid_from or now
    fact.version += 1
    fact.updated_at = now
    await history(sealer, session, fact, content, "user", "supersede", "replaced by the user")
    return Outcome("superseded", outcome.fact_id, outcome.status)


async def relabel(
    session: AsyncSession, keyring: Keyring, user_id: UUID, fact_id: UUID, area: str
) -> bool:
    """File a fact under a life area (ADR 0029): what it says is unchanged, so its status,
    trust and standing stay; the change is kept in its history like any other."""
    await one_writer(session, user_id)
    sealer = Sealer(session, keyring, user_id)
    fact = await session.get(Fact, fact_id)
    if fact is None or fact.status not in LIVE:
        return False
    content = await sealer.open(FactContent, "facts", fact.id, fact.content)
    if content.domain == area:
        return False
    content = content.model_copy(update={"domain": area})
    fact.content = await sealer.seal("facts", fact.id, content)
    fact.version += 1
    await history(sealer, session, fact, content, "system", "label", area)
    return True


async def forget(session: AsyncSession, user_id: UUID, fact_id: UUID) -> bool:
    """The user deletes a fact: the row and every version go (ADR 0021)."""
    await one_writer(session, user_id)
    fact = await session.get(Fact, fact_id, populate_existing=True)
    if fact is None or fact.user_id != user_id:
        return False
    await session.delete(fact)  # versions cascade; links from older facts are set to null
    await session.flush()
    await undone.note(user_id, "fact", fact_id)
    return True
