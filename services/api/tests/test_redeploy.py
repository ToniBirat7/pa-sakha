"""A deploy must not strand what was in flight (ADR 0030): a workflow started by one version
of the code is finished by the next, even when the workflow code itself changed."""

import asyncio
import os
from dataclasses import dataclass, field

import httpx2
import pytest
from api_harness import Api
from dbos._dbos import DBOSRegistry
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from test_account_deletion import FlakyWorkos, _until  # pyright: ignore[reportPrivateUsage]
from workos import WorkOSError

from pa_sakha_api import workflows
from pa_sakha_api.alive import Alive
from pa_sakha_api.app import create_app
from pa_sakha_core.crypto import LocalKeyWrapper
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.settings import Settings

Sessions = async_sessionmaker[AsyncSession]


async def test_a_deletion_in_flight_is_finished_by_the_next_version_of_the_code(
    database_url: str, sessions: Sessions, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(workflows, "WORKOS_FIRST_RETRY", 0.1)
    monkeypatch.setattr(workflows, "WORKOS_MAX_RETRY", 0.2)
    workos = FlakyWorkos(failures=10_000)  # WorkOS is down for the whole first deploy
    settings = Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        environment="test",
        database_url=database_url,
    )
    keyring = Keyring(LocalKeyWrapper(os.urandom(32)))

    app = create_app(settings, sessions=sessions, keyring=keyring, provider=workos)
    async with (
        app.router.lifespan_context(app),
        httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://test") as c,
    ):
        headers = await Api(c, workos, app).adult("user_mid_deploy")
        assert (await c.delete("/v1/me", headers=headers)).status_code == 204
        await _until(lambda: workos.attempts > 0)  # the workflow has started and is retrying
    assert "user_mid_deploy" not in workos.deleted
    # A real deploy kills the process. Here the old process's task lives on in this one until
    # its next step finds DBOS gone, so wait until it has stopped trying.
    for _ in range(20):
        seen = workos.attempts
        await asyncio.sleep(0.6)
        if seen == workos.attempts:
            break

    # The next deploy: WorkOS is back, and the workflow code is not what it was. DBOS would
    # name the version after a hash of that code, and recover only its own version's work.
    workos.failures = 0

    def edited(self: DBOSRegistry, app_name: str) -> str:
        return "edited-code"

    monkeypatch.setattr(DBOSRegistry, "compute_app_version", edited)
    app = create_app(settings, sessions=sessions, keyring=keyring, provider=workos)
    async with app.router.lifespan_context(app):
        await _until(lambda: "user_mid_deploy" in workos.deleted)


@dataclass
class StuckWorkos(FlakyWorkos):
    """WorkOS that does not answer until it is let go: the workflow that asks it stays in
    its first step. A workflow that goes from step to step writes its own executor id back
    on its record each time, which would undo what the test below writes there."""

    let_go: asyncio.Event = field(default_factory=asyncio.Event)

    async def delete_user(self, subject: str) -> None:
        self.attempts += 1
        await self.let_go.wait()
        raise WorkOSError("service unavailable")


async def test_a_process_that_starts_leaves_the_work_of_a_live_one_alone(
    database_url: str, sessions: Sessions
) -> None:
    # A deploy that overlaps, or a second task: with the executor id every DBOS process has
    # by default, the one that starts took the first one's running workflows as left behind
    # and ran each again beside it (report 28 section 12.6).
    workos = StuckWorkos()
    settings = Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        environment="test",
        database_url=database_url,
    )
    keyring = Keyring(LocalKeyWrapper(os.urandom(32)))
    app = create_app(settings, sessions=sessions, keyring=keyring, provider=workos)
    beside, gone = Alive(database_url), Alive(database_url)
    owners = create_async_engine(database_url)
    try:
        async with (
            app.router.lifespan_context(app),
            httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://t") as c,
        ):
            headers = await Api(c, workos, app).adult("user_two_processes")
            assert (await c.delete("/v1/me", headers=headers)).status_code == 204
            await _until(lambda: workos.attempts > 0)  # running, under the app's own id
            assert await beside.take_over() == 0

            # The same workflow under the id of a process that is not there is taken up.
            async with owners.begin() as owner:
                await owner.execute(
                    text("UPDATE dbos.workflow_status SET executor_id = :gone "
                         "WHERE status = 'PENDING' AND name LIKE '%forget_in_workos'"),
                    {"gone": gone.executor_id},
                )  # fmt: skip
            # Its own lock lost, as when the database fails over: the others lost theirs
            # at the same moment and have them again only at their next look, so this look
            # takes nothing, and the one after it does.
            holding = await (await beside.hold()).scalar(select(func.pg_backend_pid()))
            async with owners.begin() as owner:
                await owner.execute(select(func.pg_terminate_backend(holding)))
            assert await beside.take_over() == 0
            assert await beside.take_over() == 1
            workos.let_go.set()  # the step ends, so nothing is left waiting when DBOS stops
            await asyncio.sleep(0.3)
    finally:
        await beside.close()
        await gone.close()
        await owners.dispose()
