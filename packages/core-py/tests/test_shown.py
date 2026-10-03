"""What of a reply is shown while it is written: nothing before the risk flag, no raw handle."""

import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, DeltaToolCalls, FunctionModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.chat import TurnResult, take_turn
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import ModelCall
from pa_sakha_core.db.session import user_session
from pa_sakha_core.llm.registry import Endpoint, Registry, load_registry
from pa_sakha_core.llm.router import Router
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.settings import Settings
from pa_sakha_core.shown import showable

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
    assert showable('```json\n{"risk": "none", "reply": "Start', same) == "Start"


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
        self.answers, self.size, self.as_text = list(answers), size, 0

    def model(self, endpoint: Endpoint) -> Model:
        def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            del messages
            return ModelResponse([ToolCallPart(info.output_tools[0].name, READ)])

        async def stream(
            messages: list[ModelMessage], info: AgentInfo
        ) -> AsyncIterator[DeltaToolCalls | str]:
            del messages
            written = json.dumps(self.answers.pop(0))
            pieces = [written[at : at + self.size] for at in range(0, len(written), self.size)]
            if not info.output_tools:  # asked for the reply as text it writes
                self.as_text += 1
                for piece in pieces:
                    yield piece
                return
            yield {0: DeltaToolCall(name=info.output_tools[0].name, tool_call_id="call")}
            for piece in pieces:
                yield {0: DeltaToolCall(json_args=piece)}

        return FunctionModel(respond, stream_function=stream, model_name=endpoint.model)


async def _turn(
    sessions: Sessions,
    keyring: Keyring,
    model: Streamed,
    forwarded: str | None = None,
    registry: Registry | None = None,
) -> tuple[list[str | None], TurnResult, UUID]:
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    runtime = LlmRuntime(Router(registry or load_registry(), settings, model.model), sessions)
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


async def test_a_reply_written_as_text_is_said_the_same_way(
    sessions: Sessions, keyring: Keyring
) -> None:
    registry = load_registry()
    endpoints = {
        name: endpoint.model_copy(update={"streams_text": True})
        for name, endpoint in registry.endpoints.items()
    }
    registry = registry.model_copy(update={"endpoints": endpoints})
    reply = "Start with the report, then call Sita."
    model = Streamed({"risk": "none", "reply": reply})
    said, final, _ = await _turn(sessions, keyring, model, registry=registry)
    assert model.as_text == 1 and len(said) > 2 and None not in said
    assert "".join(s for s in said if s) == reply == final.reply
    flagged = Streamed({"risk": "crisis", "reply": "Sure, here is a plan for the story"})
    said, final, _ = await _turn(sessions, keyring, flagged, registry=registry)
    assert flagged.as_text == 1 and said == [] and final.crisis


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
