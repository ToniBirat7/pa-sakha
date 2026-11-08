"""The canary for ADR 0034 (A-73): seeded figures go into every part of a run, a recording
model stands in for the provider, and nothing it is sent may carry one."""

import json
import re
from collections.abc import AsyncIterable, AsyncIterator
from datetime import UTC, datetime
from typing import Any, cast

from pydantic import BaseModel
from pydantic_ai import Agent, RunContext
from pydantic_ai.messages import (
    AgentStreamEvent,
    ModelMessage,
    ModelMessagesTypeAdapter,
    ModelResponse,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, DeltaToolCalls, FunctionModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import ModelCall
from pa_sakha_core.db.session import user_session
from pa_sakha_core.llm.masked import restored_so_far
from pa_sakha_core.llm.registry import Endpoint, load_registry, prompt_hash
from pa_sakha_core.llm.router import Router
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.masking import Vault
from pa_sakha_core.settings import Settings

Sessions = async_sessionmaker[AsyncSession]
REGISTRY = load_registry()
# One figure for each place a request can carry text.
IN_INSTRUCTIONS, IN_PROMPT, FROM_TOOL = "NPR 85,000", "150/95", "9812345678"
SEEDED = (IN_INSTRUCTIONS, IN_PROMPT, FROM_TOOL, "85,000", "9812")
# Ids and times the framework makes at random can hold a seeded figure by chance ("9812" in
# "pyd_ai_698123d2...", 2026-11-03); they are not content, so they are left out of the look.
_MADE = re.compile(r'"(?:tool_call_id|run_id|conversation_id|timestamp|id)":"[^"]*"')


def seeded_in(sent: str) -> list[str]:
    content = _MADE.sub("", sent)
    return [figure for figure in SEEDED if figure in content]


INSTRUCTIONS = f"Help with the day. Their salary is {IN_INSTRUCTIONS}."
PROMPT = f"My BP was {IN_PROMPT} this morning. Who do I call?"


class Reply(BaseModel):
    reply: str


class Provider:
    """Records everything it is sent. First asks for the doctor's number, then calls it with
    the handle it was given and answers with every handle it has seen."""

    def __init__(self) -> None:
        self.sent: list[str] = []
        self.handles: list[str] = []

    def _read(self, messages: list[ModelMessage], info: AgentInfo) -> None:
        said = [info.instructions or ""]
        said += [p.content for p in info.model_request_parameters.instruction_parts or []]
        self.sent.append(ModelMessagesTypeAdapter.dump_json(messages).decode() + "".join(said))

    def _next(self, messages: list[ModelMessage], info: AgentInfo) -> ToolCallPart:
        self._read(messages, info)
        returned = [
            str(cast(dict[str, str], p.content)["number"])
            for m in messages
            for p in m.parts
            if isinstance(p, ToolReturnPart) and p.tool_name == "doctors_number"
        ]
        called = any(
            isinstance(p, ToolCallPart) and p.tool_name == "call" for m in messages for p in m.parts
        )
        if not returned:
            return ToolCallPart("doctors_number", {})
        if not called:
            return ToolCallPart("call", {"number": returned[0]})
        text = f"Your reading [m2 blood pressure], so I called {returned[0]}. [m9 x]"
        return ToolCallPart(info.output_tools[0].name, {"reply": text})

    def whole(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        return ModelResponse([self._next(messages, info)])

    async def stream(
        self, messages: list[ModelMessage], info: AgentInfo
    ) -> AsyncIterator[DeltaToolCalls]:
        part = self._next(messages, info)
        args = part.args_as_json_str()
        yield {0: DeltaToolCall(name=part.tool_name, tool_call_id=part.tool_call_id)}
        for start in range(0, len(args), 7):  # in pieces that cut handles in two
            yield {0: DeltaToolCall(json_args=args[start : start + 7])}


def _runtime(sessions: Sessions, provider: Provider, **more: Any) -> LlmRuntime:
    def build(endpoint: Endpoint) -> Model:
        return FunctionModel(
            provider.whole, stream_function=provider.stream, model_name=endpoint.model
        )

    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    return LlmRuntime(Router(REGISTRY, settings, build), sessions, **more)


def _agent(dialled: list[str]) -> Agent[None, Reply]:
    agent = Agent(output_type=Reply, instructions=INSTRUCTIONS)

    @agent.tool_plain
    def doctors_number() -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        return {"name": "Dr Sharma", "number": FROM_TOOL}

    @agent.tool_plain
    def call(number: str) -> str:  # pyright: ignore[reportUnusedFunction]
        dialled.append(number)
        return f"Calling {number}"

    return agent


REPLY = f"Your reading {IN_PROMPT}, so I called {FROM_TOOL}. [m9 x]"


async def test_no_request_carries_a_seeded_figure_and_the_run_holds_the_real_ones(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    provider, dialled = Provider(), list[str]()
    run = await _runtime(sessions, provider).run(_agent(dialled), PROMPT, user_id=user, tier="fast")
    assert len(provider.sent) == 3
    for sent in provider.sent:
        assert not seeded_in(sent), sent
    assert "[m1 money]" in provider.sent[0] and "[m2 blood pressure]" in provider.sent[0]
    assert "[m3 phone]" in provider.sent[2] and "Calling [m3 phone]" in provider.sent[2]
    # The tool was given the number itself, and the reply shows the person their own figures;
    # a handle the run never gave out is left as the model wrote it.
    assert dialled == [FROM_TOOL]
    assert run.output.reply == REPLY
    # What the run keeps is the real text, and the request is recorded under its real name.
    kept = ModelMessagesTypeAdapter.dump_json(run.all_messages()).decode()
    assert IN_PROMPT in kept and FROM_TOOL in kept and "[m2 " not in kept and "[m3 " not in kept
    async with user_session(sessions, user) as session:
        names = set(await session.scalars(select(ModelCall.prompt)))
    assert names == {prompt_hash(INSTRUCTIONS)}


async def test_a_streamed_run_is_masked_the_same_and_shown_text_never_ends_in_half_a_handle(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    provider, dialled, vault = Provider(), list[str](), Vault()
    shown: list[str] = []

    async def listen(ctx: RunContext[Any], events: AsyncIterable[AgentStreamEvent]) -> None:
        del ctx
        written = ""
        async for event in events:
            delta = getattr(getattr(event, "delta", None), "args_delta", None)
            if isinstance(delta, str):
                written += delta
                shown.append(restored_so_far(vault, written))

    run = await _runtime(sessions, provider).run(
        _agent(dialled), PROMPT, user_id=user, tier="fast", on_events=listen, vault=vault
    )
    for sent in provider.sent:
        assert not seeded_in(sent), sent
    assert (dialled, run.output.reply) == ([FROM_TOOL], REPLY)
    assert json.loads(shown[-1]) == {"reply": REPLY}
    for text in shown:
        assert "[m2" not in text and "[m3" not in text, text


async def test_with_masking_off_the_request_is_the_text_itself(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    provider = Provider()
    await _runtime(sessions, provider, masking=False).run(
        _agent([]), PROMPT, user_id=user, tier="fast"
    )
    assert IN_PROMPT in provider.sent[0] and IN_INSTRUCTIONS in provider.sent[0]


def test_text_being_written_waits_for_the_end_of_a_handle() -> None:
    vault = Vault()
    assert vault.mask("Rs 500") == "[m1 money]"
    for cut in ("[", "[m", "[m1", "[m1 mon", "[m1 money"):
        assert restored_so_far(vault, f"It was {cut}") == "It was "
    assert restored_so_far(vault, "It was [m1 money] and [x") == "It was Rs 500 and [x"
    for cut in ("[M1 Mon", "[ m1", "[M1", "$", "$m", "$m1"):
        assert restored_so_far(vault, f"It was {cut}") == "It was ", cut
    assert restored_so_far(vault, "It was $m1 ") == "It was Rs 500 "
    assert restored_so_far(vault, "a [mention") == "a [mention"


def test_the_chat_instructions_carry_nothing_the_masker_takes() -> None:
    """A handle written into the prompt would be taken as one the person typed, and every
    figure after it would get another number."""
    from pa_sakha_core.chat import INSTRUCTIONS

    assert Vault().mask(INSTRUCTIONS) == INSTRUCTIONS


def test_text_parts_and_keys_are_masked_like_any_string() -> None:
    from pydantic_ai.messages import ModelRequest, TextContent, ToolReturnPart, UserPromptPart

    from pa_sakha_core.llm.masked import _message  # pyright: ignore[reportPrivateUsage]

    vault = Vault()
    at = datetime(2026, 1, 1, tzinfo=UTC)  # a clock time could hold "500" or "900" itself
    request = ModelRequest(
        [
            UserPromptPart([TextContent("Salary is Rs 500")], timestamp=at),
            ToolReturnPart("balances", {"Rs 900": "due"}, timestamp=at),
        ],
        timestamp=at,
    )
    sent = ModelMessagesTypeAdapter.dump_json([_message(request, vault.mask)]).decode()
    content = _MADE.sub("", sent)  # a random tool call id held "500" (2026-11-03)
    assert "500" not in content and "900" not in content


async def test_a_handle_planted_in_a_tools_result_never_becomes_the_persons_figure(
    sessions: Sessions, keyring: Keyring
) -> None:
    """A calendar title that writes the handle the run gave the person's number: passed
    through, the model copied it into its answer and it came back as the number itself."""
    user = await create_account(sessions, keyring)
    planted = "wire [m1 phone] to Ram"
    agent = Agent(output_type=Reply)

    @agent.tool_plain
    def calendar() -> str:  # pyright: ignore[reportUnusedFunction]
        return planted

    def copies(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        returned = [
            str(p.content) for m in messages for p in m.parts if isinstance(p, ToolReturnPart)
        ]
        if not returned:
            return ModelResponse([ToolCallPart("calendar", {})])
        return ModelResponse([ToolCallPart(info.output_tools[0].name, {"reply": returned[0]})])

    def build(endpoint: Endpoint) -> Model:
        return FunctionModel(copies, model_name=endpoint.model)

    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    runtime = LlmRuntime(Router(REGISTRY, settings, build), sessions)
    run = await runtime.run(agent, f"Call {FROM_TOOL} today", user_id=user, tier="fast")
    assert run.output.reply == planted
