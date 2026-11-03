"""What the capture workflow does after sorting, so the next turn does not pay for it."""

from uuid import uuid7

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_api import workflows
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import IndexSegment, Page
from pa_sakha_core.db.session import user_session
from pa_sakha_core.memory import embed
from pa_sakha_core.memory.gate import SELF, Candidate, FactContent
from pa_sakha_core.memory.retrieve import SEGMENTS, Columns
from pa_sakha_core.memory.store import Sealer, remember

Sessions = async_sessionmaker[AsyncSession]


async def test_the_index_and_the_pages_are_built_after_a_capture_not_by_the_next_turn(
    sessions: Sessions, keyring: Keyring, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = await create_account(sessions, keyring)
    fact = Candidate(
        kind="biographical",
        content=FactContent(subject=SELF, predicate="lives in", value="Lalitpur"),
        trust="user_direct",
        confidence=0.95,
        evidence_event_ids=(uuid7(),),
    )
    async with user_session(sessions, user) as db:
        await remember(db, keyring, user, fact, actor="user")
        assert await db.scalar(select(Page.id).where(Page.user_id == user)) is None
    deps = workflows.Deps(None, sessions, keyring, provider=None)  # pyright: ignore[reportArgumentType]
    monkeypatch.setattr(workflows, "_deps", deps)
    await workflows.warm_memory(str(user))
    async with user_session(sessions, user) as db:
        assert await db.get(IndexSegment, user) is not None
        kinds = set(await db.scalars(select(Page.kind).where(Page.user_id == user)))
    assert "core" in kinds  # compiled here (report 29, G7)


async def test_the_facts_are_embedded_and_sealed_after_a_capture_when_a_model_is_there(
    sessions: Sessions, keyring: Keyring, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = await create_account(sessions, keyring)
    fact = Candidate(
        kind="routine",
        content=FactContent(subject=SELF, predicate="morning routine", value="walks at 6"),
        trust="user_direct",
        confidence=0.95,
        evidence_event_ids=(uuid7(),),
    )
    async with user_session(sessions, user) as db:
        await remember(db, keyring, user, fact, actor="user")
    deps = workflows.Deps(None, sessions, keyring, provider=None)  # pyright: ignore[reportArgumentType]
    monkeypatch.setattr(workflows, "_deps", deps)
    fake = embed.FakeEmbedder()
    before = embed.use(fake)
    try:
        await workflows.warm_memory(str(user))
    finally:
        embed.use(before)
    async with user_session(sessions, user) as db:
        row = await db.get(IndexSegment, user)
        assert row is not None
        columns = await Sealer(db, keyring, user).open(Columns, SEGMENTS, row.id, row.content)
    assert columns.embedded_by == embed.made_by(fake)
    assert columns.vector(0) != embed.ZERO


async def test_filing_is_not_queued_for_an_account_deleted_during_its_wait(
    sessions: Sessions, keyring: Keyring, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = await create_account(sessions, keyring)
    deps = workflows.Deps(None, sessions, keyring, provider=None)  # pyright: ignore[reportArgumentType]
    monkeypatch.setattr(workflows, "_deps", deps)
    assert await workflows.still_here(str(user))
    assert not await workflows.still_here(str(uuid7()))
    assert await workflows.quiet_left(str(user)) == 0  # nothing said yet


async def test_a_quiet_minute_that_cannot_be_read_lets_filing_go_ahead(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Broken:
        def __call__(self) -> None:
            raise TimeoutError

    deps = workflows.Deps(None, Broken(), None, provider=None)  # pyright: ignore[reportArgumentType]
    monkeypatch.setattr(workflows, "_deps", deps)
    assert await workflows.quiet_left(str(uuid7())) == 0
