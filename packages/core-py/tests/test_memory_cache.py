from datetime import UTC, datetime
from uuid import UUID, uuid7

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.accounts import create_account, delete_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Fact, User
from pa_sakha_core.db.session import user_session
from pa_sakha_core.memory.gate import Candidate, FactContent
from pa_sakha_core.memory.retrieve import CACHE, MemoryCache, Snapshot, retrieve, snapshot
from pa_sakha_core.memory.store import Sealer, forget, remember, resolve_entity

Sessions = async_sessionmaker[AsyncSession]
NOW = datetime(2026, 9, 30, tzinfo=UTC)


def _fact(predicate: str, value: str) -> Candidate:
    return Candidate(
        kind="biographical",
        content=FactContent(subject="me", predicate=predicate, value=value),
        trust="user_direct",
        confidence=1.0,
    )


async def _version(sessions: Sessions, user: UUID) -> int:
    async with user_session(sessions, user) as db:
        return await db.scalar(select(User.memory_version).where(User.id == user)) or 0


async def _remember(sessions: Sessions, keyring: Keyring, user: UUID, c: Candidate) -> UUID:
    async with user_session(sessions, user) as db:
        outcome = await remember(db, keyring, user, c, actor="extractor", now=NOW)
    assert outcome.fact_id is not None
    return outcome.fact_id


async def _ask(sessions: Sessions, keyring: Keyring, user: UUID, query: str) -> list[str]:
    async with user_session(sessions, user) as db:
        return [h.content.value for h in await retrieve(db, keyring, user, query, now=NOW)]


async def test_writes_change_the_version_and_retrieval_does_not(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    start = await _version(sessions, user)
    fact_id = await _remember(sessions, keyring, user, _fact("works at", "Himal Bank"))
    written = await _version(sessions, user)
    assert written > start
    assert await _ask(sessions, keyring, user, "where do I work") == ["Himal Bank"]
    assert await _version(sessions, user) == written  # use_count changed, memory did not
    async with user_session(sessions, user) as db:
        await resolve_entity(Sealer(db, keyring, user), db, "Sita", "person", ())
    named = await _version(sessions, user)
    assert named > written
    async with user_session(sessions, user) as db:
        await forget(db, user, fact_id)
    assert await _version(sessions, user) > named


async def test_a_new_fact_is_found_right_after_it_is_written(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    await _remember(sessions, keyring, user, _fact("works at", "Himal Bank"))
    assert await _ask(sessions, keyring, user, "where do I live") == []  # cached now
    await _remember(sessions, keyring, user, _fact("lives in", "Pokhara"))
    assert await _ask(sessions, keyring, user, "where do I live") == ["Pokhara"]
    async with user_session(sessions, user) as db:  # written and read in one transaction
        await remember(db, keyring, user, _fact("likes", "momo"), actor="extractor", now=NOW)
        hits = await retrieve(db, keyring, user, "what do I like", now=NOW)
    assert [h.content.value for h in hits] == ["momo"]


async def test_a_rolled_back_write_never_serves_stale_memory(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    await _remember(sessions, keyring, user, _fact("works at", "Himal Bank"))
    try:
        async with user_session(sessions, user) as db:
            await remember(db, keyring, user, _fact("likes", "momo"), actor="extractor", now=NOW)
            assert [h.content.value for h in await retrieve(db, keyring, user, "like")] == ["momo"]
            raise RuntimeError("roll back")
    except RuntimeError:
        pass
    assert await _ask(sessions, keyring, user, "what do I like") == []
    await _remember(sessions, keyring, user, _fact("likes", "chiya"))
    assert await _ask(sessions, keyring, user, "what do I like") == ["chiya"]


async def test_a_changed_value_is_seen_even_when_written_behind_the_cache(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    fact_id = await _remember(sessions, keyring, user, _fact("lives in", "Dharan"))
    assert await _ask(sessions, keyring, user, "where do I live") == ["Dharan"]
    async with user_session(sessions, user) as db:
        sealed = await Sealer(db, keyring, user).seal(
            "facts", fact_id, FactContent(subject="me", predicate="lives in", value="Butwal")
        )
        await db.execute(update(Fact).where(Fact.id == fact_id).values(content=sealed))
    assert await _ask(sessions, keyring, user, "where do I live") == ["Butwal"]


async def test_a_deleted_account_leaves_nothing_decrypted(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    await _remember(sessions, keyring, user, _fact("works at", "Himal Bank"))
    await _ask(sessions, keyring, user, "where do I work")
    assert CACHE.get(user, await _version(sessions, user)) is not None
    await delete_account(sessions, keyring, user)
    assert CACHE.get(user, 0) is None and all(
        CACHE.get(user, v) is None for v in range(0, 10**6, 10**5)
    )
    async with user_session(sessions, user) as db:
        assert await snapshot(db, keyring, user) is None


def _snap(version: int) -> Snapshot:
    return Snapshot(version, [], {}, {}, {}, {})


def test_the_cache_forgets_idle_users_and_keeps_the_most_recent() -> None:
    clock = [0.0]
    cache = MemoryCache(max_users=2, idle_s=60, clock=lambda: clock[0])
    a, b, c = uuid7(), uuid7(), uuid7()
    cache.put(a, _snap(1))
    cache.put(b, _snap(1))
    assert cache.get(a, 1) is not None  # a is now the most recent
    cache.put(c, _snap(1))
    assert cache.get(b, 1) is None and len(cache) == 2  # b was least recently used
    assert cache.get(a, 2) is None  # a changed since
    clock[0] = 61
    assert cache.get(c, 1) is None  # idle too long
