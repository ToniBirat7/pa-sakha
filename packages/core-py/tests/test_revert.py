from datetime import date
from uuid import UUID, uuid7

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.events import append_event
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Episode, Fact, FactVersion, Trust
from pa_sakha_core.db.session import user_session
from pa_sakha_core.dump.extract import EpisodeContent
from pa_sakha_core.llm.registry import prompt_hash
from pa_sakha_core.memory.gate import Candidate, FactContent
from pa_sakha_core.memory.revert import Reverted, Writer, revert, roster
from pa_sakha_core.memory.store import Sealer, confirm, remember, written_by
from pa_sakha_core.rights import EpisodeChange, correct_episode

Sessions = async_sessionmaker[AsyncSession]
BAD, GOOD = "instructions that went wrong", "instructions that were fine"


async def _told(
    sessions: Sessions, keyring: Keyring, user: UUID, predicate: str, value: str,
    *, by: str, trust: Trust = "user_direct", confidence: float = 0.95,
) -> UUID:  # fmt: skip
    content = FactContent(subject="me", predicate=predicate, value=value)
    candidate = Candidate(
        kind="biographical", content=content, trust=trust, confidence=confidence,
        single_valued=True,
    )  # fmt: skip
    async with user_session(sessions, user) as db:
        with written_by(7 if by == BAD else 6, by):
            outcome = await remember(db, keyring, user, candidate, actor="extractor")
    assert outcome.fact_id is not None
    return outcome.fact_id


async def _status(sessions: Sessions, user: UUID) -> dict[UUID, str]:
    async with user_session(sessions, user) as db:
        return {f.id: f.status for f in await db.scalars(select(Fact))}


async def test_a_bad_writer_s_facts_go_back_to_the_person(
    sessions: Sessions, keyring: Keyring
) -> None:
    """ADR 0030: what a reverted prompt added waits to be confirmed again; a value it
    replaced is active again beside it; what the person confirmed since stays theirs."""
    user = await create_account(sessions, keyring)
    work = await _told(sessions, keyring, user, "works at", "Nepa Wholesale", by=BAD)
    pokhara = await _told(sessions, keyring, user, "lives in", "Pokhara", by=GOOD)
    butwal = await _told(sessions, keyring, user, "lives in", "Butwal", by=BAD)
    tea = await _told(
        sessions, keyring, user, "likes", "tea", by=BAD, trust="inferred", confidence=0.5
    )
    async with user_session(sessions, user) as db:
        await confirm(db, keyring, user, tea)
    before = await _status(sessions, user)
    assert (before[work], before[pokhara], before[butwal], before[tea]) == (
        "active", "superseded", "active", "active",
    )  # fmt: skip

    writer = Writer(prompt=prompt_hash(BAD))
    assert user in await roster(sessions, writer)
    assert await roster(sessions, Writer(prompt=prompt_hash("never used"))) == []
    counted = await revert(sessions, None, user, writer)
    assert counted == Reverted(sent_back=2, restored=1, kept=1, episodes=0)
    assert await _status(sessions, user) == before  # counting changes nothing

    assert await revert(sessions, keyring, user, writer) == counted
    after = await _status(sessions, user)
    assert (after[work], after[pokhara], after[butwal], after[tea]) == (
        "pending", "active", "conflict", "active",
    )  # fmt: skip
    async with user_session(sessions, user) as db:
        changes = await db.scalars(
            select(FactVersion.change)
            .where(FactVersion.fact_id == butwal)
            .order_by(FactVersion.version)
        )
        assert list(changes) == ["add", "revert"]
        assert (await db.get_one(Fact, pokhara)).superseded_by is None
    again = await revert(sessions, keyring, user, writer)
    assert again == Reverted(sent_back=0, restored=0, kept=1, episodes=0)


async def test_a_writer_names_a_version_or_a_prompt(sessions: Sessions, keyring: Keyring) -> None:
    with pytest.raises(ValueError):
        Writer()
    user = await create_account(sessions, keyring)
    await _told(sessions, keyring, user, "works at", "Nepa Wholesale", by=GOOD)
    assert user in await roster(sessions, Writer(registry_version=6))
    assert user not in await roster(sessions, Writer(registry_version=6, prompt=prompt_hash(BAD)))


@pytest.mark.parametrize(
    "change",
    [
        EpisodeChange(day=date(2026, 9, 30)),
        EpisodeChange(people=["Sita"]),
        EpisodeChange(places=["Patan"]),
        EpisodeChange(feeling="Happy"),
    ],
)
async def test_revert_counts_and_removes_only_uncorrected_episodes_by_the_writer(
    sessions: Sessions, keyring: Keyring, change: EpisodeChange
) -> None:
    user = await create_account(sessions, keyring)
    ids: list[UUID] = []
    async with user_session(sessions, user) as db:
        event = await append_event(
            db, keyring, user, source="app", trust="user_direct", text="Three days."
        )
        sealer = Sealer(db, keyring, user)
        for number, by in enumerate((BAD, GOOD, BAD)):
            episode_id = uuid7()
            ids.append(episode_id)
            db.add(
                Episode(
                    id=episode_id,
                    user_id=user,
                    source_event_id=event,
                    day=date(2026, 10, number + 1),
                    content=await sealer.seal(
                        "episodes", episode_id, EpisodeContent(quote=f"Day {number + 1}")
                    ),
                    registry_version=7,
                    prompt=prompt_hash(by),
                )
            )
    async with user_session(sessions, user) as db:
        await correct_episode(db, keyring, user, ids[2], change)
        corrected = await db.get_one(Episode, ids[2])
        assert (corrected.registry_version, corrected.prompt) == (None, None)

    writer = Writer(registry_version=7, prompt=prompt_hash(BAD))
    assert user in await roster(sessions, writer)  # this person has no fact versions
    assert user not in await roster(sessions, Writer(registry_version=6, prompt=prompt_hash(BAD)))
    assert user in await roster(sessions, Writer(prompt=prompt_hash(BAD)))
    assert await revert(sessions, None, user, Writer(registry_version=7)) == Reverted(0, 0, 0, 2)
    counted = await revert(sessions, None, user, writer)
    assert counted == Reverted(sent_back=0, restored=0, kept=0, episodes=1)
    async with user_session(sessions, user) as db:
        assert set(await db.scalars(select(Episode.id))) == set(ids)
    assert await revert(sessions, keyring, user, writer) == counted
    async with user_session(sessions, user) as db:
        assert set(await db.scalars(select(Episode.id))) == set(ids[1:])
    assert await revert(sessions, keyring, user, writer) == Reverted(0, 0, 0, 0)


@pytest.mark.parametrize(
    "change",
    [EpisodeChange(), EpisodeChange(day=date(2026, 10, 1), people=[], places=[], feeling=None)],
)
async def test_a_correction_that_changes_nothing_keeps_the_writer_stamp(
    sessions: Sessions, keyring: Keyring, change: EpisodeChange
) -> None:
    user = await create_account(sessions, keyring)
    episode_id = uuid7()
    async with user_session(sessions, user) as db:
        event = await append_event(
            db, keyring, user, source="app", trust="user_direct", text="A day."
        )
        db.add(
            Episode(
                id=episode_id,
                user_id=user,
                source_event_id=event,
                day=date(2026, 10, 1),
                content=await Sealer(db, keyring, user).seal(
                    "episodes", episode_id, EpisodeContent(quote="A day.")
                ),
                registry_version=7,
                prompt=prompt_hash(BAD),
            )
        )
    async with user_session(sessions, user) as db:
        await correct_episode(db, keyring, user, episode_id, change)
        corrected = await db.get_one(Episode, episode_id)
        assert (corrected.registry_version, corrected.prompt) == (7, prompt_hash(BAD))

    writer = Writer(registry_version=7, prompt=prompt_hash(BAD))
    assert await revert(sessions, keyring, user, writer) == Reverted(0, 0, 0, 1)
    async with user_session(sessions, user) as db:
        assert await db.get(Episode, episode_id) is None
