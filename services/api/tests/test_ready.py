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
