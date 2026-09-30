"""A chat message held while every model is busy gets its answer later (DBOS running)."""

import asyncio
import os
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass

import httpx2
import pytest
from api_harness import Api
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from workos_fake import FakeWorkos

from pa_sakha_api import workflows
from pa_sakha_api.app import create_app
from pa_sakha_core.crypto import LocalKeyWrapper
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.llm.registry import Endpoint, load_registry
from pa_sakha_core.llm.router import Router
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.settings import Settings

KTM = "Asia/Kathmandu"
Sessions = async_sessionmaker[AsyncSession]


@dataclass
class Busy:
    """Every model answers 429 until `free` is set."""

    free: bool = False

    def model(self, endpoint: Endpoint) -> Model:
        def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            del messages
            if not self.free:
                raise ModelHTTPError(429, endpoint.model, "every key is resting")
            reply = {"reply": "Start with the report."}
            return ModelResponse([ToolCallPart(info.output_tools[0].name, reply)])

        return FunctionModel(respond, model_name=endpoint.model)


@pytest.fixture(scope="module")
async def later(database_url: str, sessions: Sessions) -> AsyncIterator[tuple[Api, Busy]]:
    saved = workflows.LATE_EVERY
    workflows.LATE_EVERY = 0.2
    busy = Busy()
    settings = Settings(_env_file=None, environment="test", database_url=database_url)  # pyright: ignore[reportCallIssue]
    runtime = LlmRuntime(Router(load_registry(), settings, busy.model), sessions)
    keyring = Keyring(LocalKeyWrapper(os.urandom(32)))
    workos = FakeWorkos()
    app = create_app(settings, sessions=sessions, keyring=keyring, provider=workos,
                     runtime=runtime)  # fmt: skip
    transport = httpx2.ASGITransport(app=app)
    try:
        async with (
            app.router.lifespan_context(app),
            httpx2.AsyncClient(transport=transport, base_url="http://test") as client,
        ):
            yield Api(client, workos, app), busy
    finally:
        workflows.LATE_EVERY = saved


async def test_a_busy_turn_is_answered_when_a_model_is_free(later: tuple[Api, Busy]) -> None:
    api, busy = later
    headers = await api.adult("user_kept_waiting")
    turn = await api.client.post(
        "/v1/chat", headers=headers, json={"text": "Plan my morning", "timezone": KTM}
    )
    assert turn.json()["held"]
    busy.free = True
    deadline = time.monotonic() + 20
    messages: list[dict[str, str]] = []
    while time.monotonic() < deadline:
        messages = (await api.client.get("/v1/chat", headers=headers)).json()
        if any(m["kind"] == "chat:late" for m in messages):
            break
        await asyncio.sleep(0.2)
    assert [m["kind"] for m in messages] == ["chat", "held", "chat:late"]
    assert messages[-1]["text"] == "Start with the report."
