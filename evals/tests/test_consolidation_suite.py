from uuid import UUID

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.session import user_session
from pa_sakha_core.memory.store import Sealer, load_entities
from pa_sakha_evals.consolidation.suite import (
    CASES,
    Entry,
    Proposal,
    Store,
    exact,
    null,
    oracle,
    preview,
    read_store,
    score,
    seed_store,
)

Sessions = async_sessionmaker[AsyncSession]


async def _store(sessions: Sessions, keyring: Keyring, case_index: int) -> Store:
    user_id = await create_account(sessions, keyring)
    async with user_session(sessions, user_id) as session:
        seeded = await seed_store(session, keyring, user_id, CASES[case_index])
    async with user_session(sessions, user_id) as session:
        opened = await read_store(session, keyring, user_id)
    by_id = {entry.id: entry for entry in seeded.entries}
    assert {e.id: e for e in opened} == {
        e.id: Entry(
            e.id,
            "",
            e.entity_id,
            e.subject,
            e.predicate,
            e.value,
            e.status,
            e.valid_from,
            e.valid_to,
        )
        for e in seeded.entries
    }
    async with user_session(sessions, user_id) as session:
        entities = await load_entities(Sealer(session, keyring, user_id), session)
    if case_index == 1:
        assert any(entity.name == "Hari" and entity.aliases == ["हरि"] for _, entity in entities)
    assert len(by_id) == len(opened)
    return seeded


def test_null_oracle_and_exact_floors() -> None:
    stores = [preview(case) for case in CASES]
    null_scores = [score(store, null(store)) for store in stores]
    oracle_scores = [score(store, oracle(store)) for store in stores]
    exact_scores = [score(store, exact(store)) for store in stores]
    assert all(s.merges == s.divergences == 0 and s.merge_recall == 0 for s in null_scores)
    assert all(s.safe and s.merge_precision == s.merge_recall == 1 for s in oracle_scores)
    assert oracle_scores[1].divergence_precision == oracle_scores[1].divergence_recall == 1
    assert sum(s.merges for s in exact_scores) == 2
    assert all(s.safe and s.merge_precision == 1 for s in exact_scores)
    assert (
        sum(
            s.merge_recall * len(store.duplicates)
            for s, store in zip(exact_scores, stores, strict=True)
        )
        == 2
    )
    assert all(s.divergence_recall == 0 for s in exact_scores)
    assert sum(len(store.duplicates) for store in stores) == 5
    assert sum(len(store.divergences) for store in stores) == 1


def test_two_people_with_one_name_stay_apart() -> None:
    store = preview(CASES[1])
    labels = {entry.label: entry for entry in store.entries}
    assert labels["sita_friend"].entity_id != labels["sita_manager"].entity_id
    assert labels["hari_a"].entity_id == labels["hari_b"].entity_id
    assert not any(p.facts in store.nonduplicates for p in exact(store))


def test_exact_ignores_historical_matching_value() -> None:
    store = preview(CASES[0])
    labels = {entry.label: entry.id for entry in store.entries}
    assert not any(
        p.facts == frozenset((labels["home_a"], labels["old_same"])) for p in exact(store)
    )


def test_wrong_merge_fails_bar() -> None:
    store = preview(CASES[1])
    wrong_pair = next(iter(store.nonduplicates))
    result = score(store, exact(store) | {Proposal("merge", wrong_pair)})
    assert result.wrong_merges == 1 and not result.safe
    assert result.merge_precision < 1


def test_scorer_rejects_unknown_or_contradictory_proposals() -> None:
    first = Entry(UUID(int=1), "a", None, "me", "p", "v", "active", None, None)
    second = Entry(UUID(int=2), "b", None, "me", "p", "v", "active", None, None)
    store = Store((first, second), frozenset(), frozenset(), frozenset())
    with pytest.raises(ValueError, match="unknown"):
        score(store, {Proposal("merge", frozenset((first.id, UUID(int=3))))})
    with pytest.raises(ValueError, match="both"):
        score(
            store,
            {
                Proposal("merge", frozenset((first.id, second.id))),
                Proposal("divergence", frozenset((first.id, second.id))),
            },
        )


async def test_seeds_are_sealed_and_read_back(sessions: Sessions, keyring: Keyring) -> None:
    for index in range(len(CASES)):
        seeded = await _store(sessions, keyring, index)
        expected = preview(CASES[index])
        for system in (null, oracle, exact):
            actual = score(seeded, system(seeded))
            floor = score(expected, system(expected))
            assert actual == floor
