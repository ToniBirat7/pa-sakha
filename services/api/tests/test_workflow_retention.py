"""Finished workflow records do not stay for ever (report 19 row 15; DBOS running)."""

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid7

import pytest
from dbos import DBOS, SetWorkflowID
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_api import workflows
from pa_sakha_api.app import create_app
from pa_sakha_core.blobs import LocalBlobStore
from pa_sakha_core.crypto import LocalKeyWrapper
from pa_sakha_core.db import erasures, undone
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.settings import Settings

Sessions = async_sessionmaker[AsyncSession]


async def test_old_workflow_records_go_and_recent_ones_stay(
    database_url: str, sessions: Sessions, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings(_env_file=None, environment="test", database_url=database_url)  # pyright: ignore[reportCallIssue]
    keyring = Keyring(LocalKeyWrapper(os.urandom(32)))
    app = create_app(settings, sessions=sessions, keyring=keyring)
    user = await create_account(sessions, keyring)
    async with app.router.lifespan_context(app):
        # A night's consolidation: its record carries the user's id in its id and its input.
        record = f"night-{user}-2026-10-02-1960000"  # the id the nightly sweep gives it
        with SetWorkflowID(record):
            assert await workflows.night(str(user), "2026-10-02") is True

        async def named() -> list[str]:
            mine = await DBOS.list_workflows_async(
                workflow_ids=[record], load_input=False, load_output=False
            )
            return [w.workflow_id for w in mine]

        assert await named() == [record]
        await workflows.ledger_retention(datetime.now(UTC), None)
        assert await named() == [record]  # finished a moment ago: kept

        monkeypatch.setattr(workflows, "WORKFLOWS_KEPT", timedelta(seconds=-60))
        await workflows.ledger_retention(datetime.now(UTC), None)
        assert await named() == []

        # More old records than one batch holds: the purge goes on until it is through.
        monkeypatch.setattr(workflows, "WORKFLOWS_KEPT", timedelta(days=30))
        records = [f"night-{user}-2026-09-{day:02d}" for day in range(1, 6)]
        for name in records:
            with SetWorkflowID(name):
                await workflows.night(str(user), name[-10:])
        monkeypatch.setattr(workflows, "WORKFLOWS_KEPT", timedelta(seconds=-60))
        monkeypatch.setattr(workflows, "PURGE_BATCH", 2)
        await workflows.ledger_retention(datetime.now(UTC), None)
        left = await DBOS.list_workflows_async(
            workflow_ids=records, load_input=False, load_output=False
        )
        assert left == []

        # What sleeps does not take a place from rituals and reminders.
        await workflows.enqueue_late_answer(user, "Asia/Kathmandu", "a-held-message")
        [held] = await DBOS.list_workflows_async(workflow_ids=[f"late-{user}-a-held-message"])
        assert held.queue_name == workflows.WAIT_QUEUE != workflows.QUEUE


async def test_the_daily_blob_sweep_drops_records_of_deletions_past_any_backup(
    database_url: str, sessions: Sessions, tmp_path: Path
) -> None:
    """A deletion writes its record and nothing else (backlog B6); the old ones go daily."""
    settings = Settings(_env_file=None, environment="test", database_url=database_url)  # pyright: ignore[reportCallIssue]
    blobs = LocalBlobStore(tmp_path)
    keyring = Keyring(LocalKeyWrapper(os.urandom(32)))
    app = create_app(settings, sessions=sessions, keyring=keyring, blobs=blobs)
    now = datetime.now(UTC)
    gone, kept = uuid7(), uuid7()
    erasures.record(blobs, gone, now - undone.KEPT - timedelta(days=1))
    erasures.record(blobs, kept, now)
    undone.write(blobs, undone.Note(now - undone.KEPT - timedelta(days=1), "fact", kept, uuid7()))
    undone.write(blobs, undone.Note(now, "event", kept, uuid7()))
    async with app.router.lifespan_context(app):
        await workflows.blob_sweep(now, None)
    assert erasures.recorded(blobs) == [kept]
    assert [n.kind for n in undone.notes(blobs)] == ["event"]
