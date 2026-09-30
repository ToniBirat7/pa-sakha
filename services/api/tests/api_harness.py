"""API test client over ASGI with a fake WorkOS; the `api` fixture is registered in conftest."""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path

import httpx2
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from workos_fake import FakeWorkos

from pa_sakha_api.app import create_app
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.documents import LocalBlobStore
from pa_sakha_core.settings import Settings

VERIFIER = "v" * 43


@dataclass
class Api:
    client: httpx2.AsyncClient
    workos: FakeWorkos
    app: FastAPI | None = None

    async def sign_in(self, subject: str, *, platform: str = "android") -> dict[str, str]:
        response = await self.client.post(
            "/v1/auth/native/token",
            json={
                "platform": platform,
                "code": self.workos.issue_code(subject),
                "code_verifier": VERIFIER,
            },
        )
        assert response.status_code == 200, response.text
        return response.json()

    async def adult(self, subject: str) -> dict[str, str]:
        """Signed in and 18+ confirmed; returns the Authorization header."""
        tokens = await self.sign_in(subject)
        headers = {"Authorization": f"Bearer {tokens['access_token']}"}
        response = await self.client.post("/v1/me/adult-confirmation", headers=headers)
        assert response.status_code == 204
        return headers


@pytest.fixture
async def api(
    sessions: async_sessionmaker[AsyncSession], keyring: Keyring, tmp_path: Path
) -> AsyncIterator[Api]:
    workos = FakeWorkos()
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    app = create_app(
        settings, sessions=sessions, keyring=keyring, provider=workos, run_workflows=False,
        blobs=LocalBlobStore(tmp_path),
    )  # fmt: skip
    transport = httpx2.ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        httpx2.AsyncClient(transport=transport, base_url="http://test") as client,
    ):
        yield Api(client, workos, app)
