"""A question about before a change is shown what a fact replaced (report 45, I15): retrieval
searches current values, so "Where did I work before?" found only the current employer and the
model had to search again for the old one."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    ToolCallPart,
    UserPromptPart,
)
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.chat import take_turn
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.session import user_session
from pa_sakha_core.llm.registry import Endpoint, load_registry
from pa_sakha_core.llm.router import Router
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.memory.gate import SELF, Candidate, FactContent
from pa_sakha_core.memory.store import asks_earlier, remember
from pa_sakha_core.settings import Settings

Sessions = async_sessionmaker[AsyncSession]
NOW = datetime(2026, 11, 3, 3, 0, tzinfo=UTC)
KTM = "Asia/Kathmandu"


def test_words_that_ask_about_before() -> None:
    for asked in (
        "Where did I work before?",
        "What was my previous address?",
        "I used to live somewhere else, where?",
        "Pahile kaha kaam garthe?",
        "पहिले कहाँ बस्थेँ?",
        "Mero purano ghar kaha thiyo?",
    ):
        assert asks_earlier(asked), asked
    for now in ("Where do I work?", "Bholi ke garne?", "When is the pharmacy shift?"):
        assert not asks_earlier(now), now


async def _moved(sessions: Sessions, keyring: Keyring) -> UUID:
    user = await create_account(sessions, keyring)
    for value, days in (("Himal Bank", 150), ("Everest Insurance", 40)):
        content = FactContent(subject=SELF, predicate="works at", value=value)
        candidate = Candidate(
            kind="biographical", content=content, trust="user_direct", confidence=1.0
        )
        async with user_session(sessions, user) as db:
            outcome = await remember(
                db, keyring, user, candidate, actor="user", now=NOW - timedelta(days=days)
            )
        assert outcome.fact_id
    return user


async def test_a_question_about_before_is_shown_the_value_that_was_replaced(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await _moved(sessions, keyring)
    prompts: list[str] = []

    def model(endpoint: Endpoint) -> Model:
        def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            if info.function_tools:
                prompts.append(
                    "\n".join(
                        str(p.content)
                        for m in messages
                        if isinstance(m, ModelRequest)
                        for p in m.parts
                        if isinstance(p, UserPromptPart)
                    )
                )
            parts = [ToolCallPart(info.output_tools[0].name, {"reply": "Himal Bank."})]
            return ModelResponse(parts=parts, model_name=endpoint.model)

        return FunctionModel(respond, model_name=endpoint.model)

    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    runtime = LlmRuntime(Router(load_registry(), settings, model), sessions)
    await take_turn(runtime, sessions, keyring, user, "Where did I work before?", KTM, now=NOW)
    assert (
        "works at Everest Insurance (earlier: works at Himal Bank until 2026-09-24)"
        in (prompts[-1])
    )
    later = NOW + timedelta(hours=5)
    await take_turn(runtime, sessions, keyring, user, "Where do I work?", KTM, now=later)
    assert "works at Everest Insurance" in prompts[-1]
    assert "Himal Bank" not in prompts[-1].split("What you know:")[1]  # the prompt stays as it was
