"""What of a reply is shown while it is written: nothing before the risk flag, no raw handle."""

import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from pydantic_ai.messages import (
    AgentStreamEvent,
    ModelMessage,
    ModelResponse,
    PartDeltaEvent,
    PartStartEvent,
    ToolCallPart,
    ToolCallPartDelta,
)
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, DeltaToolCalls, FunctionModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.chat import TurnResult, take_turn
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import ModelCall
from pa_sakha_core.db.session import user_session
from pa_sakha_core.llm.provenance import run_holding
from pa_sakha_core.llm.registry import Endpoint, load_registry
from pa_sakha_core.llm.router import Router
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.settings import Settings
from pa_sakha_core.shown import Shown, showable

Sessions = async_sessionmaker[AsyncSession]
KTM = "Asia/Kathmandu"
NOW = datetime(2026, 9, 26, 6, 0, tzinfo=UTC)
READ = {"sender": "billing@ntc.example", "subject": "Invoice 42"}


def same(text: str) -> str:
    return text


def test_text_waits_for_the_risk_flag() -> None:
    assert showable('{"risk": "no', same) == ""
    assert showable('{"risk": "none", "reply": "Start wi', same) == "Start wi"
    assert showable('{"risk": "concern", "reply": "That sounds hard', same) == "That sounds hard"
    assert showable('{"risk": "crisis", "reply": "Sure, here is', same) == ""
    # A model that writes its reply first is shown nothing until the flag has come whole.
    assert showable('{"reply": "Start with the report."', same) == ""
    assert showable('{"reply": "Start with the report.", "risk": "con', same) == ""
    assert showable('{"reply": "Start with the report.", "risk": "none"', same) != ""
    assert showable("not json", same) == "" and showable('["risk"]', same) == ""


def test_a_handle_still_being_written_is_not_shown() -> None:
    def start(reply: str) -> str:
        return showable('{"risk": "none", "reply": "' + reply, lambda text: text.upper())

    assert start("It is from $") == "IT IS FROM "
    assert start("It is from $q1.sen") == "IT IS FROM "
    assert start("It is from $q1.sender") == "IT IS FROM "  # it may yet be `sender_name`
    assert start("It is from $q1.sender.") == "IT IS FROM $Q1.SENDER."
    assert start("It costs $5") == "IT COSTS $5"


class Streamed:
    """A model whose answer to a chat turn arrives in pieces of `size` characters; the
    quarantined reader, which is not streamed, answers whole."""

    def __init__(self, *answers: dict[str, Any], size: int = 7) -> None:
        self.answers, self.size = list(answers), size

    def model(self, endpoint: Endpoint) -> Model:
        def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            del messages
            return ModelResponse([ToolCallPart(info.output_tools[0].name, READ)])

        async def stream(
            messages: list[ModelMessage], info: AgentInfo
        ) -> AsyncIterator[DeltaToolCalls]:
            del messages
            written = json.dumps(self.answers.pop(0))
            yield {0: DeltaToolCall(name=info.output_tools[0].name, tool_call_id="call")}
            for at in range(0, len(written), self.size):
                yield {0: DeltaToolCall(json_args=written[at : at + self.size])}

        return FunctionModel(respond, stream_function=stream, model_name=endpoint.model)


async def _turn(
    sessions: Sessions, keyring: Keyring, model: Streamed, forwarded: str | None = None
) -> tuple[list[str | None], TurnResult, UUID]:
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    runtime = LlmRuntime(Router(load_registry(), settings, model.model), sessions)
    user = await create_account(sessions, keyring)
    said: list[str | None] = []
    result = await take_turn(
        runtime, sessions, keyring, user, "What is this?", KTM,
        forwarded=forwarded, now=NOW, say=said.append,
    )  # fmt: skip
    return said, result, user


async def test_a_reply_is_said_as_it_is_written(sessions: Sessions, keyring: Keyring) -> None:
    reply = "Start with the report, then call Sita."
    said, final, user = await _turn(sessions, keyring, Streamed({"risk": "none", "reply": reply}))
    assert len(said) > 2 and None not in said
    assert "".join(s for s in said if s) == reply == final.reply
    async with user_session(sessions, user) as db:  # a streamed request is metered like any
        assert len(list(await db.scalars(select(ModelCall)))) == 1


async def test_a_ref_in_the_reply_is_never_said(sessions: Sessions, keyring: Keyring) -> None:
    """A model that copies a fact's ref into its prose (`agent.refs.unshown`): the person is
    shown none of it, piece by piece or whole, and nothing shown is taken back."""
    reply = "I have [r1] that your manager is Sita [r1, r2]. Is that right?"
    model = Streamed({"risk": "none", "reply": reply}, size=3)
    said, final, _ = await _turn(sessions, keyring, model)
    assert None not in said and not any("[" in s or "]" in s for s in said if s)
    assert "".join(s for s in said if s) == final.reply
    assert final.reply == "I have that your manager is Sita. Is that right?"


async def test_a_reply_the_model_flags_as_crisis_is_never_said(
    sessions: Sessions, keyring: Keyring
) -> None:
    flagged = Streamed({"risk": "crisis", "reply": "Sure, here is a plan for the story"})
    said, final, _ = await _turn(sessions, keyring, flagged)
    assert said == [] and final.crisis and "1166" in final.reply


async def test_forwarded_content_is_said_as_its_values(
    sessions: Sessions, keyring: Keyring
) -> None:
    model = Streamed({"risk": "none", "reply": "It is from $q1.sender about $q1.subject."}, size=3)
    said, final, _ = await _turn(sessions, keyring, model, forwarded="From NTC: invoice 42")
    text = "".join(s for s in said if s)
    assert text == final.reply == "It is from billing@ntc.example about Invoice 42."
    assert not any("$" in s for s in said if s)


async def test_a_reply_from_a_run_that_read_the_calendar_is_shown_only_whole() -> None:
    """Report 47: a client hands each shown sentence to the server's voice as it comes, and
    that voice may train; a run holding a provider's data shows nothing while it writes."""
    written = json.dumps({"risk": "none", "reply": "You have the dentist at four."})

    async def events() -> AsyncIterator[AgentStreamEvent]:
        yield PartStartEvent(index=0, part=ToolCallPart("final_result", ""))
        for at in range(0, len(written), 5):
            yield PartDeltaEvent(index=0, delta=ToolCallPartDelta(args_delta=written[at : at + 5]))

    for holding, shown in [((), True), (("google",), False)]:
        said: list[str | None] = []
        with run_holding(*holding):
            await Shown(said.append, same).handler(None, events())  # pyright: ignore[reportArgumentType]
        assert bool(said) is shown
