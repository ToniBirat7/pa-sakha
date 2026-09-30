from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.llm.registry import Endpoint, load_registry
from pa_sakha_core.llm.router import Router
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.settings import Settings
from pa_sakha_evals.membench.generate import generate
from pa_sakha_evals.membench.memory_path import MemoryPathSystem, zones

Sessions = async_sessionmaker[AsyncSession]


def _builder(endpoint: Endpoint) -> Model:
    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages
        out = info.output_tools[0].name
        args = {"reply": "Pokhara."} if info.function_tools else {}  # chat, or extraction
        return ModelResponse([ToolCallPart(out, args)], model_name=endpoint.model)

    return FunctionModel(respond, model_name=endpoint.model)


def test_every_persona_has_a_time_zone() -> None:
    assert set(zones()) == {p.id for p in generate(v1=True)}
    assert zones()["p04-rohan"] == "Asia/Kolkata" and zones()["p01-aarati"] == "Asia/Kathmandu"


async def test_sessions_go_through_the_warm_path_and_questions_through_chat(
    sessions: Sessions, keyring: Keyring
) -> None:
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    runtime = LlmRuntime(Router(load_registry(), settings, _builder), sessions)
    system = MemoryPathSystem(runtime, sessions, keyring, zones())
    persona = generate(v1=True)[0]
    await system.ingest(persona.id, persona.sessions)
    turns = [t for s in persona.sessions for t in s.turns if t.role != "assistant"]
    forwarded = sum(t.role == "external" for t in turns)
    assert sum(system.extractions.values()) == len(turns)
    assert system.extractions["skipped"] == forwarded == 1  # untrusted, never sorted
    assert await system.answer(persona.id, persona.questions[2]) == "Pokhara."
