import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Event, Fact
from pa_sakha_core.db.session import user_session
from pa_sakha_core.memory import retrieve as retrieve_module
from pa_sakha_core.memory.retrieve import retrieve
from pa_sakha_evals.latency import (
    CAPTURE_ASKS,
    NOW,
    QUESTIONS,
    Timing,
    measure,
    measure_captures,
    measure_turns,
    seed,
    seed_captures,
)

Sessions = async_sessionmaker[AsyncSession]


async def test_the_seeded_user_has_the_facts_and_retrieval_finds_them(
    sessions: Sessions, keyring: Keyring
) -> None:
    user_id, _ = await seed(sessions, keyring, 300)
    async with user_session(sessions, user_id) as db:
        assert await db.scalar(select(func.count()).select_from(Fact)) == 300
        hits = await retrieve(db, keyring, user_id, "Where does Hari live now?", now=NOW)
    assert hits and any("Hari" in h.content.subject for h in hits)
    runs = await measure(sessions, keyring, user_id, 1)
    assert len(runs) == len(QUESTIONS) and all(r > 0 for r in runs)


def test_p95_is_the_upper_tail() -> None:
    timing = Timing(10, [float(n) for n in range(1, 101)])
    assert (timing.p50, round(timing.p95, 2)) == (50.5, 95.05)


async def test_a_turn_outside_the_model_keeps_to_its_statements(
    sessions: Sessions, keyring: Keyring
) -> None:
    """What a plain chat turn asks of the database, so growth is seen (report 28, P4):
    measured at 26.8 statements on 6 connections a turn on 2026-10-02."""
    user_id, _ = await seed(sessions, keyring, 300)
    cost = await measure_turns(sessions, keyring, user_id, 1)
    assert len(cost.runs) == len(QUESTIONS) and cost.p95 >= cost.p50 > 0
    assert cost.statements <= 30
    assert cost.connections <= 6


async def test_a_year_of_captures_is_seeded_and_read_every_way(
    sessions: Sessions, keyring: Keyring
) -> None:
    user_id = await seed_captures(sessions, keyring, 200)
    async with user_session(sessions, user_id) as db:
        assert await db.scalar(select(func.count()).select_from(Event)) == 200
    runs = await measure_captures(sessions, keyring, user_id, 1)
    assert len(runs) == len(CAPTURE_ASKS) and all(r > 0 for r in runs)


async def test_a_warm_retrieval_keys_no_name_again(
    sessions: Sessions, keyring: Keyring, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Warm p95 at 20,000 facts went from 11 ms to 463 ms unseen (2026-11-04): every matched
    fact about the person keyed every name again. Counted rather than timed, so it holds on a
    busy machine: the twelve questions key fewer words than there are facts."""
    user_id, _ = await seed(sessions, keyring, 2_000)
    await measure(sessions, keyring, user_id, 1)  # the snapshot and its names' keys are built
    keyed = 0
    real = retrieve_module.phonetic_key

    def counted(token: str, *, strict: bool = False) -> str:
        nonlocal keyed
        keyed += 1
        return real(token, strict=strict)

    monkeypatch.setattr(retrieve_module, "phonetic_key", counted)
    await measure(sessions, keyring, user_id, 1)
    assert 0 < keyed < 2_000, keyed
