"""The task context record (report 57 section 3.3, step 3.2): versioned writes, the status
that only moves forward, and a drop noted for a restore."""

from pathlib import Path

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db import undone
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.erasures import replay_items
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import TaskContext
from pa_sakha_core.db.session import user_session
from pa_sakha_core.documents import LocalBlobStore
from pa_sakha_core.task_contexts import (
    Assumption,
    PlannedQuestion,
    StaleContextError,
    TaskContextContent,
    drop_context,
    open_context,
    open_contexts,
    read_context,
    write_context,
)

Sessions = async_sessionmaker[AsyncSession]

PLAN = TaskContextContent(
    goal="Trek to Kalapatthar in November",
    assumptions=[Assumption(text="Leaves from Kathmandu")],
    questions=[
        PlannedQuestion(text="Which week?", options=["First", "Second"], rank=1),
        PlannedQuestion(text="Alone or with Gita?", options=["Alone", "With Gita"], rank=2),
    ],
)


async def test_a_write_carries_the_version_it_read_and_a_stale_one_is_refused(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    async with user_session(sessions, user) as db:
        opened = await open_context(db, keyring, user, PLAN)
        assert (opened.status, opened.version, opened.tainted) == ("drafting", 1, False)
        got = await read_context(db, keyring, user, opened.id)
        assert got is not None and got.content == PLAN
    asked = PLAN.model_copy(deep=True)
    asked.questions[0].status = "asked"
    async with user_session(sessions, user) as db:
        moved = await write_context(db, keyring, user, opened.id, 1, asked, status="asking")
        assert (moved.status, moved.version) == ("asking", 2)
        assert moved.content.questions[0].status == "asked"
    async with user_session(sessions, user) as db:  # a run that read version 1 is refused
        with pytest.raises(StaleContextError):
            await write_context(db, keyring, user, opened.id, 1, PLAN)
        with pytest.raises(StaleContextError):  # and a status never goes back
            await write_context(db, keyring, user, opened.id, 2, asked, status="drafting")
        again = await read_context(db, keyring, user, opened.id)
        assert again is not None and (again.status, again.version) == ("asking", 2)
        assert [c.id for c in await open_contexts(db, keyring, user)] == [opened.id]


async def test_a_dropped_record_is_noted_and_dropped_again_after_a_restore(
    sessions: Sessions, keyring: Keyring, tmp_path: Path
) -> None:
    blobs = LocalBlobStore(tmp_path)
    before = undone.keep_in(blobs)
    try:
        user = await create_account(sessions, keyring)
        async with user_session(sessions, user) as db:
            opened = await open_context(db, keyring, user, PLAN)
            assert await drop_context(db, user, opened.id)
            assert not await drop_context(db, user, opened.id)
        assert [(n.kind, n.row_id) for n in undone.notes(blobs)] == [("task_context", opened.id)]
        async with user_session(sessions, user) as db:
            assert await open_contexts(db, keyring, user) == []
            # The backup held it open: a replay drops it again, once.
            await db.execute(
                update(TaskContext).where(TaskContext.id == opened.id).values(status="ready")
            )
        assert await replay_items(sessions, blobs) == (1, 1)
        assert await replay_items(sessions, blobs) == (1, 0)
        async with user_session(sessions, user) as db:
            assert await db.scalar(select(TaskContext.status)) == "dropped"
    finally:
        undone.keep_in(before)


async def test_a_write_that_read_before_a_drop_does_not_bring_it_back(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    async with user_session(sessions, user) as db:
        opened = await open_context(db, keyring, user, PLAN)
    async with user_session(sessions, user) as db:
        assert await drop_context(db, user, opened.id)
    async with user_session(sessions, user) as db:  # a planner that read version 1 before
        with pytest.raises(StaleContextError):
            await write_context(db, keyring, user, opened.id, 1, PLAN, status="ready")
        again = await read_context(db, keyring, user, opened.id)
        assert again is not None and again.status == "dropped"
