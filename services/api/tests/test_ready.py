import asyncio
import os

import httpx2
from api_harness import Api
from workos_fake import FakeWorkos

from pa_sakha_api.app import create_app
from pa_sakha_core.crypto import LocalKeyWrapper
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.session import create_app_engine, create_sessionmaker
from pa_sakha_core.settings import Settings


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
            # One that comes free within the wait lets the request in.
            waiting = asyncio.create_task(client.get("/v1/me"))
            await asyncio.sleep(0.1)
            await taken.close()
            assert (await waiting).status_code == 401
    finally:
        await engine.dispose()
