"""The nightly consolidation files the facts no capture's filing reached (DBOS running)."""

import os

from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_api import workflows
from pa_sakha_api.app import create_app
from pa_sakha_core.crypto import LocalKeyWrapper
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.session import user_session
from pa_sakha_core.llm.registry import Endpoint, load_registry
from pa_sakha_core.llm.router import Router
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.memory.gate import Candidate, FactContent
from pa_sakha_core.memory.store import Sealer, load_facts, remember
from pa_sakha_core.settings import Settings

Sessions = async_sessionmaker[AsyncSession]


async def test_a_night_files_what_was_left_unfiled_and_only_once(
    database_url: str, sessions: Sessions
) -> None:
    calls = 0

    def model(endpoint: Endpoint) -> Model:
        def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            nonlocal calls
            del messages
            calls += 1
            filed = {"facts": [{"n": 1, "about": "employer", "area": "work"}]}
            return ModelResponse([ToolCallPart(info.output_tools[0].name, filed)])

        return FunctionModel(respond, model_name=endpoint.model)

    settings = Settings(_env_file=None, environment="test", database_url=database_url)  # pyright: ignore[reportCallIssue]
    runtime = LlmRuntime(Router(load_registry(), settings, model), sessions)
    keyring = Keyring(LocalKeyWrapper(os.urandom(32)))
    app = create_app(settings, sessions=sessions, keyring=keyring, runtime=runtime)
    user = await create_account(sessions, keyring)
    async with user_session(sessions, user) as db:
        content = FactContent(subject="me", predicate="works at", value="Nepa Wholesale")
        candidate = Candidate(
            kind="biographical", content=content, trust="user_direct", confidence=1.0
        )
        await remember(db, keyring, user, candidate, actor="user")

    async with app.router.lifespan_context(app):
        assert await workflows.night(str(user), "2026-10-02") is True
        async with user_session(sessions, user) as db:
            (fact,) = await load_facts(Sealer(db, keyring, user), db)
        assert fact.content.domain == "work" and calls == 1
        # The same night again is not run, so nothing is asked of a model either.
        assert await workflows.night(str(user), "2026-10-02") is False
        assert calls == 1
