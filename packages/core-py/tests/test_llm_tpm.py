"""No request is sent to a key that has no room for it in its minute (report 45, I2): Groq's
free tier takes 8,000 tokens a minute, and in Maya's six weeks requests that could not fit were
sent anyway, refused with a 413 or a 429, and cost a round trip each."""

import time

import pytest
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    UserPromptPart,
)
from pydantic_ai.models import ModelRequestParameters
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.tools import ToolDefinition
from pydantic_ai.usage import RequestUsage

from pa_sakha_core.llm.keys import (
    ANSWER_TOKENS,
    CHARS_PER_TOKEN,
    KeyPool,
    RotatingModel,
    estimate,
)

PARAMS = ModelRequestParameters()


def asked(chars: int) -> list[ModelMessage]:
    return [ModelRequest(parts=[UserPromptPart("x" * chars)])]


def model(name: str, calls: list[str], used: int = 1000) -> FunctionModel:
    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages, info
        calls.append(name)
        return ModelResponse(
            parts=[TextPart("ok")], usage=RequestUsage(input_tokens=used - 10, output_tokens=10)
        )

    return FunctionModel(respond, model_name="qwen")


def test_a_request_is_counted_by_its_words_tools_and_answer() -> None:
    tool = ToolDefinition(name="add_item", description="Adds a task.", parameters_json_schema={})
    messages: list[ModelMessage] = [
        ModelRequest(parts=[UserPromptPart("y" * 700)], instructions="z" * 350)
    ]
    found = estimate(messages, ModelRequestParameters(function_tools=[tool]))
    chars = 700 + 350 + len("add_item") + len("Adds a task.") + len("{}")
    assert found == int(chars / CHARS_PER_TOKEN) + ANSWER_TOKENS


async def test_a_request_larger_than_a_minute_is_never_sent() -> None:
    calls: list[str] = []
    rotating = RotatingModel([model("k0", calls)], KeyPool(1, tpm=8000), "groq:qwen")
    with pytest.raises(ModelHTTPError) as refused:
        await rotating.request(asked(int(8000 * CHARS_PER_TOKEN)), None, PARAMS)
    assert refused.value.status_code == 413
    assert calls == []


async def test_a_full_key_is_passed_over_and_a_full_minute_fails_over_at_once() -> None:
    clock = [0.0]
    calls: list[str] = []
    pool = KeyPool(2, clock=lambda: clock[0], tpm=8000)
    rotating = RotatingModel([model("k0", calls, 5000), model("k1", calls, 5000)], pool, "q")
    small = asked(3500)  # about 1,500 tokens with the answer's share
    await rotating.request(small, None, PARAMS)  # k0 used 5,000
    await rotating.request(small, None, PARAMS)  # k1 used 5,000
    await rotating.request(small, None, PARAMS)  # k0: 5,000 + 1,500 fits
    assert calls == ["k0", "k1", "k0"]
    # k0 has used 10,000 and k1 5,000 this minute: 3,500 more fits on neither.
    with pytest.raises(ModelHTTPError) as crowded:
        await rotating.request(asked(10_500), None, PARAMS)
    assert crowded.value.status_code == 429
    assert calls == ["k0", "k1", "k0"]  # nothing was sent
    clock[0] = 61.0  # a minute later the window is empty again
    await rotating.request(asked(10_500), None, PARAMS)
    assert len(calls) == 4


async def test_a_request_in_flight_holds_its_room() -> None:
    clock = [0.0]
    pool = KeyPool(1, clock=lambda: clock[0], tpm=8000)
    held = pool.hold(0, 6000)
    assert not pool.room(0, 3000)  # the answer has not come back, its estimate still counts
    pool.used(held, 1000)
    assert pool.room(0, 3000)


def test_how_long_until_a_key_has_room() -> None:
    clock = [0.0]
    pool = KeyPool(1, clock=lambda: clock[0], tpm=8000)
    pool.hold(0, 4000)
    clock[0] = 10.0
    pool.hold(0, 3000)
    clock[0] = 20.0
    assert pool.room_in(1000) == 0.0
    assert pool.room_in(2000) == pytest.approx(40.0)  # once the first goes, at 60 s
    assert pool.room_in(9000) == float("inf")  # larger than a minute: never


async def test_an_eval_waits_for_room_as_it_waits_for_a_resting_key() -> None:
    calls: list[str] = []
    pool = KeyPool(1, wait_s=1.0, tpm=8000)  # the real clock
    pool._sent[0].append([time.monotonic() - 59.8, 7000.0])  # pyright: ignore[reportPrivateUsage]
    rotating = RotatingModel([model("k0", calls)], pool, "q")
    started = time.monotonic()
    await rotating.request(asked(3500), None, PARAMS)
    assert calls == ["k0"]
    assert 0.1 < time.monotonic() - started < 1.0


async def test_an_endpoint_without_a_published_minute_is_not_counted() -> None:
    calls: list[str] = []
    rotating = RotatingModel([model("k0", calls)], KeyPool(1), "gemini")
    await rotating.request(asked(1_000_000), None, PARAMS)
    assert calls == ["k0"]
