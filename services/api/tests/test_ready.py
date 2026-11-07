import asyncio
import os

import httpx2
import pytest
from api_harness import CONSENT, Api
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from workos_fake import FakeWorkos

from pa_sakha_api import alive
from pa_sakha_api.alive import Alive
from pa_sakha_api.app import create_app
from pa_sakha_api.auth import PROVIDER
from pa_sakha_core.crypto import LocalKeyWrapper
from pa_sakha_core.db.accounts import find_identity
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.session import create_app_engine, create_sessionmaker
from pa_sakha_core.settings import Settings

Sessions = async_sessionmaker[AsyncSession]


async def test_ready_when_the_database_answers(api: Api) -> None:
    response = await api.client.get("/ready")
    assert response.status_code == 200 and response.json()["status"] == "ok"


async def test_not_ready_without_a_database_but_still_alive() -> None:
    settings = Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        environment="test",
        database_url="postgresql+psycopg://nobody:nothing@127.0.0.1:1/none",
    )
    engine = create_app_engine(settings)
    app = create_app(
        settings,
        sessions=create_sessionmaker(engine),
        keyring=Keyring(LocalKeyWrapper(os.urandom(32))),
        provider=FakeWorkos(),
        run_workflows=False,
    )
    transport = httpx2.ASGITransport(app=app)
    try:
        async with (
            app.router.lifespan_context(app),
            httpx2.AsyncClient(transport=transport, base_url="http://test") as client,
        ):
            assert (await client.get("/ready")).status_code == 503
            assert (await client.get("/health")).status_code == 200
    finally:
        await engine.dispose()


async def test_a_request_is_turned_away_while_every_connection_is_taken(database_url: str) -> None:
    settings = Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        environment="test",
        database_url=database_url,
        database_pool_size=1,
        database_pool_overflow=0,
        database_busy_wait_s=0.3,
    )
    engine = create_app_engine(settings)
    app = create_app(
        settings,
        sessions=create_sessionmaker(engine),
        keyring=Keyring(LocalKeyWrapper(os.urandom(32))),
        provider=FakeWorkos(),
        run_workflows=False,
    )
    transport = httpx2.ASGITransport(app=app)
    try:
        async with (
            app.router.lifespan_context(app),
            httpx2.AsyncClient(transport=transport, base_url="http://test") as client,
        ):
            assert (await client.get("/ready")).status_code == 200
            taken = await engine.connect()
            started = asyncio.get_running_loop().time()
            turned_away = await client.get("/v1/me")
            assert turned_away.status_code == 503
            assert turned_away.headers["retry-after"] == "5"
            assert asyncio.get_running_loop().time() - started < 2  # not the pool's 30 s
            assert (await client.get("/health")).status_code == 200
            # Busy is not broken: the balancer must not take a task out for a burst.
            started = asyncio.get_running_loop().time()
            assert (await client.get("/ready")).status_code == 200
            assert asyncio.get_running_loop().time() - started < 0.3  # not the busy wait
            # One that comes free within the wait lets the request in.
            waiting = asyncio.create_task(client.get("/v1/me"))
            await asyncio.sleep(0.1)
            await taken.close()
            assert (await waiting).status_code == 401
    finally:
        await engine.dispose()


async def test_a_request_waiting_on_a_lock_is_told_to_come_back(
    database_url: str, owner_engine: AsyncEngine
) -> None:
    """Without a deadline of ours, a request that waits on a row someone else holds keeps its
    connection for as long as the other takes (report 29, D1)."""
    settings = Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        environment="test",
        database_url=database_url,
        database_lock_timeout_s=0.3,
    )
    engine = create_app_engine(settings)
    sessions = create_sessionmaker(engine)
    app = create_app(
        settings,
        sessions=sessions,
        keyring=Keyring(LocalKeyWrapper(os.urandom(32))),
        provider=FakeWorkos(),
        run_workflows=False,
    )
    transport = httpx2.ASGITransport(app=app)
    try:
        async with (
            app.router.lifespan_context(app),
            httpx2.AsyncClient(transport=transport, base_url="http://test") as client,
        ):
            api = Api(client, app.state.provider)
            headers = await api.adult("user_behind_a_lock")
            user = await find_identity(sessions, PROVIDER, "user_behind_a_lock")
            async with owner_engine.connect() as holder:
                await holder.execute(
                    text("SELECT 1 FROM users WHERE id = :u FOR UPDATE"), {"u": user}
                )
                started = asyncio.get_running_loop().time()
                waited = await client.delete("/v1/me", headers=headers)
                assert waited.status_code == 503 and waited.headers["retry-after"] == "5"
                assert asyncio.get_running_loop().time() - started < 3
                await holder.rollback()
            # Nothing was half done: the account is whole.
            assert (await client.get("/v1/me", headers=headers)).status_code == 200
    finally:
        await engine.dispose()


async def test_the_app_role_connects_with_deadlines(sessions: Sessions) -> None:
    async with sessions() as db:
        shown = [
            await db.scalar(text(f"SHOW {name}"))
            for name in ("lock_timeout", "statement_timeout", "idle_in_transaction_session_timeout")
        ]
    assert shown == ["5s", "30s", "2min"]


async def test_a_request_whose_connection_was_lost_is_told_to_come_back(
    database_url: str, owner_engine: AsyncEngine
) -> None:
    """The database restarts or fails over under a request: it answered 500, where nothing
    of its transaction was kept and the next request gets a new connection (report 28
    section 12.7)."""
    settings = Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        environment="test",
        database_url=database_url,
    )
    engine = create_app_engine(settings)
    sessions = create_sessionmaker(engine)
    app = create_app(
        settings,
        sessions=sessions,
        keyring=Keyring(LocalKeyWrapper(os.urandom(32))),
        provider=FakeWorkos(),
        run_workflows=False,
    )
    transport = httpx2.ASGITransport(app=app)
    waiting = text(
        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
        "WHERE datname = current_database() AND wait_event_type = 'Lock'"
    )
    try:
        async with (
            app.router.lifespan_context(app),
            httpx2.AsyncClient(transport=transport, base_url="http://test") as client,
        ):
            api = Api(client, app.state.provider)
            headers = await api.adult("user_on_a_lost_connection")
            user = await find_identity(sessions, PROVIDER, "user_on_a_lost_connection")
            async with owner_engine.connect() as holder:
                await holder.execute(
                    text("SELECT 1 FROM users WHERE id = :u FOR UPDATE"), {"u": user}
                )
                cut_off = asyncio.create_task(
                    client.post("/v1/me/adult-confirmation", headers=headers, json=CONSENT)
                )
                for _ in range(50):  # until the request waits on the row, then end it there
                    await asyncio.sleep(0.1)
                    async with owner_engine.connect() as other:
                        if (await other.execute(waiting)).all():
                            break
                answered = await cut_off
                assert answered.status_code == 503 and answered.headers["retry-after"] == "5"
                await holder.rollback()
            assert (await client.get("/v1/me", headers=headers)).status_code == 200
    finally:
        await engine.dispose()


async def test_a_process_whose_lock_watcher_cannot_look_stops_being_ready(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The lock is what keeps another process from taking up this one's work: a process that
    has not managed to look (and take its lock again) for `LATE` is not ready, so the balancer
    takes it out, and one that has stopped watching is not ready either."""
    monkeypatch.setattr(alive, "EVERY", 0.01)
    monkeypatch.setattr(alive, "LATE", 0.2)
    gone = Alive("postgresql+psycopg://nobody:nothing@127.0.0.1:1/none")
    assert not gone.well()  # not watching yet
    gone.watch()
    assert gone.well()  # given its first look
    await asyncio.sleep(0.3)  # every look failed
    assert not gone.well()
    await gone.close()
    assert not gone.well()
