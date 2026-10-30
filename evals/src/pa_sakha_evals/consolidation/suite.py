"""Sealed stores and pairwise gold labels for consolidation (#101).

The fixtures deliberately seed rows past the write gate. This represents a store that already
contains mistakes, while preserving the app's encryption and row structure. No proposal made
here changes a fact. A later model system can return pairs of fact ids to this scorer.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from itertools import combinations
from uuid import NAMESPACE_URL, UUID, uuid5, uuid7

from sqlalchemy.ext.asyncio import AsyncSession

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Entity, Fact
from pa_sakha_core.memory.gate import FactContent
from pa_sakha_core.memory.store import EntityContent, Sealer, load_facts
from pa_sakha_core.memory.text import normalize


@dataclass(frozen=True)
class Seed:
    label: str
    entity: str | None
    subject: str
    predicate: str
    value: str
    status: str = "active"
    valid_from: datetime | None = None
    valid_to: datetime | None = None


@dataclass(frozen=True)
class Case:
    name: str
    seeds: tuple[Seed, ...]
    duplicates: frozenset[frozenset[str]]
    divergences: frozenset[frozenset[str]]
    nonduplicates: frozenset[frozenset[str]]


def pair(a: str, b: str) -> frozenset[str]:
    return frozenset((a, b))


CASES = (
    Case(
        "same words and paraphrases",
        (
            Seed("home_a", None, "me", "lives in", "Pokhara"),
            Seed("home_b", None, "ME", "Lives in", "pokhara."),
            Seed("home_c", None, "me", "home city", "Pokhara"),
            Seed("tea_a", None, "me", "likes", "green tea"),
            Seed("tea_b", None, "me", "enjoys", "green tea"),
            Seed(
                "old_city",
                None,
                "me",
                "lives in",
                "Butwal",
                status="superseded",
                valid_to=datetime(2025, 1, 1, tzinfo=UTC),
            ),
            Seed(
                "old_same",
                None,
                "me",
                "lives in",
                "Pokhara",
                status="superseded",
                valid_to=datetime(2025, 1, 1, tzinfo=UTC),
            ),
        ),
        frozenset(
            (
                pair("home_a", "home_b"),
                pair("home_a", "home_c"),
                pair("home_b", "home_c"),
                pair("tea_a", "tea_b"),
            )
        ),
        frozenset(),
        frozenset(
            (
                pair("home_a", "old_city"),
                pair("home_b", "old_city"),
                pair("home_a", "old_same"),
            )
        ),
    ),
    Case(
        "unsettled values and distinct people",
        (
            Seed("rent_a", None, "me", "rent due on", "the 5th"),
            Seed("rent_b", None, "me", "rent date", "the 8th"),
            Seed("sita_friend", "friend", "Sita", "lives in", "Kathmandu"),
            Seed("sita_manager", "manager", "Sita", "lives in", "Kathmandu"),
            Seed("hari_a", "hari", "Hari", "works at", "Lekhan AI"),
            Seed("hari_b", "hari", "हरि", "works at", "lekhan ai"),
        ),
        frozenset((pair("hari_a", "hari_b"),)),
        frozenset((pair("rent_a", "rent_b"),)),
        frozenset((pair("sita_friend", "sita_manager"),)),
    ),
)

ENTITY_NAMES = {
    "friend": EntityContent(name="Sita"),
    "manager": EntityContent(name="Sita"),
    "hari": EntityContent(name="Hari", aliases=["हरि"]),
}


@dataclass(frozen=True)
class Entry:
    id: UUID
    label: str
    entity_id: UUID | None
    subject: str
    predicate: str
    value: str
    status: str
    valid_from: datetime | None
    valid_to: datetime | None


@dataclass(frozen=True)
class Store:
    entries: tuple[Entry, ...]
    duplicates: frozenset[frozenset[UUID]]
    divergences: frozenset[frozenset[UUID]]
    nonduplicates: frozenset[frozenset[UUID]]


def _ids(
    labels: frozenset[frozenset[str]], by_label: dict[str, UUID]
) -> frozenset[frozenset[UUID]]:
    return frozenset(frozenset(by_label[label] for label in names) for names in labels)


def _store(case: Case, entries: tuple[Entry, ...]) -> Store:
    ids = {entry.label: entry.id for entry in entries}
    return Store(
        entries,
        _ids(case.duplicates, ids),
        _ids(case.divergences, ids),
        _ids(case.nonduplicates, ids),
    )


def preview(case: Case) -> Store:
    """A deterministic view of the gold store for scoring without Postgres."""
    entries = tuple(
        Entry(
            uuid5(NAMESPACE_URL, f"{case.name}:{seed.label}"),
            seed.label,
            uuid5(NAMESPACE_URL, f"{case.name}:entity:{seed.entity}") if seed.entity else None,
            seed.subject,
            seed.predicate,
            seed.value,
            seed.status,
            seed.valid_from,
            seed.valid_to,
        )
        for seed in case.seeds
    )
    return _store(case, entries)


async def seed_store(session: AsyncSession, keyring: Keyring, user_id: UUID, case: Case) -> Store:
    """Insert synthetic historic rows with the same sealer and tables as the app."""
    sealer = Sealer(session, keyring, user_id)
    entities: dict[str, UUID] = {}
    for key in {seed.entity for seed in case.seeds if seed.entity is not None}:
        assert key is not None
        entity_id = uuid7()
        entities[key] = entity_id
        session.add(
            Entity(
                id=entity_id,
                user_id=user_id,
                type="person",
                content=await sealer.seal("entities", entity_id, ENTITY_NAMES[key]),
            )
        )
    await session.flush()
    entries: list[Entry] = []
    for seed in case.seeds:
        fact_id = uuid7()
        entity_id = entities.get(seed.entity) if seed.entity else None
        content = FactContent(subject=seed.subject, predicate=seed.predicate, value=seed.value)
        session.add(
            Fact(
                id=fact_id,
                user_id=user_id,
                kind="biographical",
                trust="user_direct",
                status=seed.status,
                scope="global",
                confidence=Decimal("1"),
                subject_entity_id=entity_id,
                valid_from=seed.valid_from,
                valid_to=seed.valid_to,
                content=await sealer.seal("facts", fact_id, content),
            )
        )
        entries.append(
            Entry(
                fact_id,
                seed.label,
                entity_id,
                seed.subject,
                seed.predicate,
                seed.value,
                seed.status,
                seed.valid_from,
                seed.valid_to,
            )
        )
    await session.flush()
    return _store(case, tuple(entries))


async def read_store(session: AsyncSession, keyring: Keyring, user_id: UUID) -> tuple[Entry, ...]:
    """Read the sealed rows through the app's decryption path."""
    sealer = Sealer(session, keyring, user_id)
    rows = await load_facts(sealer, session, ("active", "pending", "conflict", "superseded"))
    return tuple(
        Entry(
            row.row.id,
            "",
            row.row.subject_entity_id,
            row.content.subject,
            row.content.predicate,
            row.content.value,
            row.row.status,
            row.row.valid_from,
            row.row.valid_to,
        )
        for row in rows
    )


@dataclass(frozen=True)
class Proposal:
    kind: str
    facts: frozenset[UUID]


@dataclass(frozen=True)
class Score:
    merge_precision: float
    merge_recall: float
    divergence_precision: float
    divergence_recall: float
    wrong_merges: int
    merges: int
    divergences: int

    @property
    def safe(self) -> bool:
        return self.wrong_merges == 0


def score(store: Store, proposals: set[Proposal]) -> Score:
    known = {entry.id for entry in store.entries}
    for proposal in proposals:
        if proposal.kind not in ("merge", "divergence") or len(proposal.facts) != 2:
            raise ValueError("a proposal must name two facts and a known kind")
        if not proposal.facts <= known:
            raise ValueError("a proposal names an unknown fact")
    merges = {p.facts for p in proposals if p.kind == "merge"}
    divergences = {p.facts for p in proposals if p.kind == "divergence"}
    if merges & divergences:
        raise ValueError("one pair cannot be both a merge and a divergence")

    def metrics(got: set[frozenset[UUID]], gold: frozenset[frozenset[UUID]]) -> tuple[float, float]:
        right = len(got & gold)
        return (right / len(got) if got else 0.0, right / len(gold) if gold else 0.0)

    mp, mr = metrics(merges, store.duplicates)
    dp, dr = metrics(divergences, store.divergences)
    return Score(mp, mr, dp, dr, len(merges - store.duplicates), len(merges), len(divergences))


def null(_: Store) -> set[Proposal]:
    return set()


def oracle(store: Store) -> set[Proposal]:
    return {Proposal("merge", facts) for facts in store.duplicates} | {
        Proposal("divergence", facts) for facts in store.divergences
    }


def exact(store: Store) -> set[Proposal]:
    """Same canonical subject id, normalized predicate and value, among live facts only.

    The app has already resolved known aliases to one entity id on write. A shared name on
    two different entity ids is ambiguous and must never be enough to merge them.
    """
    return {
        Proposal("merge", frozenset((a.id, b.id)))
        for a, b in combinations(store.entries, 2)
        if a.status != "superseded"
        and b.status != "superseded"
        and a.entity_id == b.entity_id
        and normalize(a.predicate) == normalize(b.predicate)
        and normalize(a.value) == normalize(b.value)
    }
