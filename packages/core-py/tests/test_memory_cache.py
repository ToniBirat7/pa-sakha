from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid7

import pytest
from sqlalchemy import delete, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.accounts import create_account, delete_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Fact, IndexSegment, User, UserKey
from pa_sakha_core.db.session import user_session
from pa_sakha_core.memory import retrieve as retrieval
from pa_sakha_core.memory.gate import Candidate, FactContent
from pa_sakha_core.memory.retrieve import (
    CACHE,
    Columns,
    MemoryCache,
    Snapshot,
    retrieve,
    snapshot,
    store_index,
)
from pa_sakha_core.memory.store import (
    Sealer,
    StoredFact,
    forget,
    load_facts,
    remember,
    resolve_entity,
)

Sessions = async_sessionmaker[AsyncSession]
NOW = datetime(2026, 9, 30, tzinfo=UTC)


def _fact(predicate: str, value: str, subject: str = "me") -> Candidate:
    return Candidate(
        kind="biographical",
        content=FactContent(subject=subject, predicate=predicate, value=value),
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


# The sealed index segment (ADR 0026 step two).


async def _cold(sessions: Sessions, keyring: Keyring, user: UUID, query: str) -> list[str]:
    """The answer of a process that does not hold the user's memory."""
    async with user_session(sessions, user) as db:
        hits = await retrieve(db, keyring, user, query, now=NOW, cache=MemoryCache())
    return [h.content.value for h in hits]


async def _store(sessions: Sessions, keyring: Keyring, user: UUID) -> bool:
    async with user_session(sessions, user) as db:
        return await store_index(db, keyring, user, MemoryCache())


async def _segment(sessions: Sessions, user: UUID) -> IndexSegment | None:
    async with user_session(sessions, user) as db:
        return await db.get(IndexSegment, user)


def _never_decrypt_everything(monkeypatch: pytest.MonkeyPatch) -> None:
    async def refuse(*args: object, **kwargs: object) -> list[object]:
        raise AssertionError("every fact was decrypted although a segment exists")

    monkeypatch.setattr(retrieval, "load_facts", refuse)


async def test_another_process_loads_the_segment_and_only_what_changed_since(
    sessions: Sessions, keyring: Keyring, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = await create_account(sessions, keyring)
    await _remember(sessions, keyring, user, _fact("works at", "Himal Bank"))
    home = await _remember(sessions, keyring, user, _fact("lives in", "Dharan"))
    await _remember(sessions, keyring, user, _fact("birthday", "12 October", subject="Sita"))
    assert await _segment(sessions, user) is None
    assert await _store(sessions, keyring, user) is True
    assert await _store(sessions, keyring, user) is False  # nothing changed since
    stored = await _segment(sessions, user)
    assert stored is not None
    assert (stored.version, stored.facts) == (await _version(sessions, user), 3)
    assert b"Himal" not in stored.content and b"Sita" not in stored.content  # sealed

    _never_decrypt_everything(monkeypatch)
    assert await _cold(sessions, keyring, user, "where do I work") == ["Himal Bank"]
    # Written behind the segment: a new fact, a corrected one, and a new name for Sita.
    await _remember(sessions, keyring, user, _fact("likes", "momo"))
    async with user_session(sessions, user) as db:
        sealer = Sealer(db, keyring, user)
        moved = FactContent(subject="me", predicate="lives in", value="Butwal")
        await db.execute(
            update(Fact).where(Fact.id == home)
            .values(content=await sealer.seal("facts", home, moved))
        )  # fmt: skip
        await resolve_entity(sealer, db, "Sita", "person", ("Situ",))
    assert await _cold(sessions, keyring, user, "what do I like") == ["momo"]
    assert await _cold(sessions, keyring, user, "where do I live") == ["Butwal"]
    assert await _cold(sessions, keyring, user, "Situ ko birthday kahile ho") == ["12 October"]
    async with user_session(sessions, user) as db:
        memory = await snapshot(db, keyring, user, MemoryCache())
    assert memory is not None and memory.live == 4 and "situ" in memory.columns.postings
    # A fact that stopped being searched leaves the answer, though the segment still has it.
    async with user_session(sessions, user) as db:
        await db.execute(update(Fact).where(Fact.id == home).values(status="superseded"))
    assert await _cold(sessions, keyring, user, "where do I live") == []
    stale = await _segment(sessions, user)
    assert stale is not None and stale.id == stored.id  # a few changes do not rewrite it


async def test_a_new_segment_is_sealed_once_enough_has_changed(
    sessions: Sessions, keyring: Keyring, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(retrieval, "REBASE_AT", 2)
    user = await create_account(sessions, keyring)
    await _remember(sessions, keyring, user, _fact("works at", "Himal Bank"))
    assert await _store(sessions, keyring, user) is True
    await _remember(sessions, keyring, user, _fact("likes", "momo"))
    assert await _store(sessions, keyring, user) is False
    await _remember(sessions, keyring, user, _fact("lives in", "Dharan"))
    assert await _store(sessions, keyring, user) is True
    stored = await _segment(sessions, user)
    assert stored is not None
    assert (stored.version, stored.facts) == (await _version(sessions, user), 3)


async def test_a_segment_tokenized_by_other_code_is_rebuilt_not_read(
    sessions: Sessions, keyring: Keyring, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = await create_account(sessions, keyring)
    await _remember(sessions, keyring, user, _fact("works at", "Himal Bank"))
    assert await _store(sessions, keyring, user) is True
    monkeypatch.setattr(retrieval, "FORMAT", "other code")
    read: list[str] = []

    async def counted(*args: Any, **kwargs: Any) -> list[StoredFact]:
        read.append("every fact")
        return await load_facts(*args, **kwargs)

    monkeypatch.setattr(retrieval, "load_facts", counted)
    assert await _cold(sessions, keyring, user, "where do I work") == ["Himal Bank"]
    assert read == ["every fact"]
    assert await _store(sessions, keyring, user) is True  # sealed again by this code
    stored = await _segment(sessions, user)
    assert stored is not None and stored.format == "other code"


async def test_what_a_person_deletes_does_not_stay_in_a_segment(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    await _remember(sessions, keyring, user, _fact("works at", "Himal Bank"))
    secret = await _remember(sessions, keyring, user, _fact("likes", "momo"))
    assert await _store(sessions, keyring, user) is True
    before = await _segment(sessions, user)
    assert before is not None
    kept = {c.name: getattr(before, c.name) for c in IndexSegment.__table__.columns}
    async with user_session(sessions, user) as db:
        await forget(db, user, secret)
    assert await _segment(sessions, user) is None  # dropped with the fact
    assert await _cold(sessions, keyring, user, "what do I like") == []
    # Should a segment that still holds the fact ever be stored again, it is not believed:
    # the count of live facts no longer matches it.
    async with user_session(sessions, user) as db:
        db.add(IndexSegment(**kept))
    assert await _cold(sessions, keyring, user, "what do I like") == []
    assert await _cold(sessions, keyring, user, "where do I work") == ["Himal Bank"]
    # Deleting a person drops it too.
    async with user_session(sessions, user) as db:
        await db.execute(delete(IndexSegment).where(IndexSegment.user_id == user))
    await _remember(sessions, keyring, user, _fact("birthday", "12 October", subject="Sita"))
    assert await _store(sessions, keyring, user) is True
    async with user_session(sessions, user) as db:
        await db.execute(text("DELETE FROM entities"))
    assert await _segment(sessions, user) is None


async def test_a_segment_under_a_key_version_that_is_gone_is_not_read(
    sessions: Sessions, keyring: Keyring
) -> None:
    """A rotation destroys the newer key version after sealing the facts again under the
    one that stays (here: the facts never left version 1); the segment was left behind."""
    user = await create_account(sessions, keyring)
    await _remember(sessions, keyring, user, _fact("works at", "Himal Bank"))
    async with user_session(sessions, user) as db:
        await keyring.create(db, user, version=2)
    assert await _store(sessions, keyring, user) is True  # sealed under version 2
    async with user_session(sessions, user) as db:
        await db.execute(delete(UserKey).where(UserKey.user_id == user, UserKey.version == 2))
    assert await _cold(sessions, keyring, user, "where do I work") == ["Himal Bank"]


def _snap(version: int) -> Snapshot:
    return Snapshot(version, Columns(), {})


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


def test_an_idle_users_facts_go_when_anyone_is_read() -> None:
    """A deleted account is never read again: its decrypted facts went only when a put came
    or that same user was read, and a process serving others held them on."""
    clock = [0.0]
    cache = MemoryCache(max_users=5, idle_s=60, clock=lambda: clock[0])
    gone, other = uuid7(), uuid7()
    cache.put(gone, _snap(1))
    cache.put(other, _snap(1))
    clock[0] = 50
    assert cache.get(other, 1) is not None
    clock[0] = 70
    assert cache.get(other, 1) is not None and len(cache) == 1


def test_the_cache_holds_no_more_than_its_bytes_and_keeps_the_newest() -> None:
    # Hardening backlog B10: 256 users of 20,000 facts were about 3.9 GiB in a 1 GiB task.
    def sized(facts: int) -> Snapshot:
        columns = Columns()
        for i in range(facts):
            columns.ids.append(str(i))
            columns.pending.append(False)
            columns.contents.append(["me", "likes", "momo"])
        return Snapshot(1, columns, {})

    one = sized(100)
    assert one.size >= 100 * retrieval.BYTES_A_FACT
    cache = MemoryCache(max_users=10, max_bytes=int(one.size * 2.5))
    a, b, c, d = uuid7(), uuid7(), uuid7(), uuid7()
    cache.put(a, sized(100))
    cache.put(b, sized(100))
    assert len(cache) == 2 and cache.bytes == 2 * one.size
    cache.put(c, sized(100))  # over the bytes: the least recently used goes
    assert cache.get(a, 1) is None and len(cache) == 2
    cache.put(c, sized(100))  # put again: counted once
    assert cache.bytes == 2 * one.size
    cache.put(d, sized(1000))  # bigger than everything allowed: kept alone
    assert len(cache) == 1 and cache.get(d, 1) is not None
    cache.drop(d)
    assert cache.bytes == 0


def test_a_segment_format_follows_what_the_code_builds_not_its_source(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Hardening backlog B9: a hash of four modules' source made every edit, a comment
    # included, start every user cold. The fingerprint moves only when what a segment holds
    # would: here the tokenizer.
    assert retrieval._format() == retrieval.FORMAT  # pyright: ignore[reportPrivateUsage]

    def by_spaces(words: str) -> frozenset[str]:
        return frozenset(words.split())

    monkeypatch.setattr(retrieval, "indexed_tokens", by_spaces)
    assert retrieval._format() != retrieval.FORMAT  # pyright: ignore[reportPrivateUsage]
    monkeypatch.undo()
    monkeypatch.setattr(retrieval, "LAYOUT", retrieval.LAYOUT + 1)
    assert retrieval._format() != retrieval.FORMAT  # pyright: ignore[reportPrivateUsage]


def test_a_segment_format_is_the_same_in_every_process() -> None:
    # Sets iterate in a different order in each process (string hashing is seeded).
    import subprocess
    import sys

    seen = {
        subprocess.run(
            [
                sys.executable,
                "-c",
                "from pa_sakha_core.memory import retrieve; print(retrieve.FORMAT)",
            ],
            env={"PYTHONHASHSEED": str(seed), "PATH": ""},
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        for seed in (1, 2, 3)
    }
    assert seen == {retrieval.FORMAT}
