"""Finished workflow records do not stay for ever (report 19 row 15; DBOS running)."""

import os
from datetime import UTC, datetime, timedelta

import pytest
from dbos import DBOS, SetWorkflowID
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_api import workflows
from pa_sakha_api.app import create_app
from pa_sakha_core.crypto import LocalKeyWrapper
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
        record = f"night-{user}-2026-10-02"  # the id the nightly sweep gives it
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
