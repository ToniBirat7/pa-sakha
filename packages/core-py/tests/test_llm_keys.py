import asyncio
import re
import subprocess
import sys
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import httpx2
import pytest
from pydantic import SecretStr
from pydantic_ai import Agent
from pydantic_ai.exceptions import ModelAPIError, ModelHTTPError
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.models import Model, override_allow_model_requests
from pydantic_ai.models.fallback import FallbackModel
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.openai import OpenAIChatModel

from pa_sakha_core.llm import keys, registry, router
from pa_sakha_core.llm.keys import (
    ATTEMPTS,
    DAY,
    ENDPOINT_REST,
    HOUR,
    MINUTE,
    SHARED_REST,
    SILENT_TRIP,
    SLOW_REST,
    SLOW_S,
    WAITED,
    Attempt,
    KeyPool,
    RotatingModel,
    quotas_named,
    rest_for,
    until_gemini_day_turns,
)
from pa_sakha_core.llm.registry import TierConfig, load_registry
from pa_sakha_core.llm.router import (
    MissingApiKeyError,
    Quickest,
    Router,
    Steady,
    TrainingOnlyError,
    api_keys,
    provider_builder,
)
from pa_sakha_core.settings import Settings

FREE = load_registry(Path(registry.__file__).with_name("models.free.toml"))


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {"environment": "test", **overrides}
    return Settings(_env_file=None, **values)  # pyright: ignore[reportCallIssue, reportArgumentType]


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def _key(name: str, log: list[str], fail: int | None = None, body: object = None) -> FunctionModel:
    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages, info
        log.append(name)
        if fail is not None:
            raise ModelHTTPError(fail, "m", body)
        return ModelResponse(parts=[TextPart(name)], model_name="m")

    return FunctionModel(respond, model_name="m")


def _stream(
    name: str, log: list[str], fail: int | None = None, breaks: Exception | None = None
) -> FunctionModel:
    """A key that streams its name in two pieces; `fail` refuses the stream before it opens,
    `breaks` is raised after the first piece."""

    async def respond(messages: list[ModelMessage], info: AgentInfo) -> AsyncIterator[str]:
        del messages, info
        log.append(name)
        if fail is not None:
            raise ModelHTTPError(fail, "m")
        yield name
        if breaks is not None:
            raise breaks
        yield "!"

    return FunctionModel(stream_function=respond, model_name="m")


async def _streamed(model: Model) -> str:
    async with Agent(model).run_stream("hi") as run:
        return await run.get_output()


def test_keys_are_taken_in_turn() -> None:
    pool = KeyPool(3)
    assert [pool.order()[0] for _ in range(4)] == [0, 1, 2, 0]


def test_a_resting_key_is_skipped_until_its_time_passes() -> None:
    clock = Clock()
    pool = KeyPool(3, clock)
    pool.rest(1, MINUTE)
    assert [pool.order() for _ in range(3)] == [[0, 2], [2, 0], [2, 0]]
    clock.now = MINUTE
    assert pool.order() == [0, 1, 2]
    assert pool.order() == [1, 2, 0]


def test_rest_follows_the_error() -> None:
    assert rest_for(ModelHTTPError(429, "m", {"quotaId": "RequestsPerMinute"})) == MINUTE
    per_day = {"details": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}
    # A spent day is spent until midnight Pacific: 12:45 in Kathmandu while it is summer there.
    evening = datetime(2026, 10, 1, 13, 0, tzinfo=UTC)  # 18:45 in Kathmandu, 06:00 Pacific
    assert rest_for(ModelHTTPError(429, "m", per_day), evening) == 18 * 3600.0
    assert until_gemini_day_turns(datetime(2026, 10, 2, 6, 59, tzinfo=UTC)) == 60.0
    assert until_gemini_day_turns(datetime(2026, 12, 1, 7, 0, tzinfo=UTC)) == 3600.0  # winter
    told = ModelHTTPError(429, "m", None, headers={"Retry-After": "7"})
    assert rest_for(told) == 7.0
    told_in_body = {"details": [{"@type": "RetryInfo", "retryDelay": "37s"}]}
    assert rest_for(ModelHTTPError(429, "m", told_in_body)) == 37.0  # Gemini's own advice
    assert rest_for(ModelHTTPError(401, "m")) == DAY  # a dead key
    assert rest_for(ModelHTTPError(402, "m")) == DAY  # its project's prepaid credit ran out
    invalid = {"error": {"status": "INVALID_ARGUMENT", "details": [{"reason": "API_KEY_INVALID"}]}}
    assert rest_for(ModelHTTPError(400, "m", invalid)) == DAY  # deleted or expired, says Gemini
    assert rest_for(ModelHTTPError(400, "m", {"error": "bad request"})) is None  # not the key
    assert rest_for(ModelHTTPError(503, "m")) is None  # the model is busy, not the key


async def test_a_rate_limited_key_hands_the_request_to_the_next() -> None:
    log: list[str] = []
    pool = KeyPool(3)
    model = RotatingModel([_key("a", log, 429), _key("b", log), _key("c", log)], pool)
    assert (await Agent(model).run("hi")).output == "b"
    assert (await Agent(model).run("hi")).output == "b"  # a rests; this one started on b
    assert (await Agent(model).run("hi")).output == "c"
    assert log == ["a", "b", "b", "c"]


async def test_every_attempt_is_noted_with_its_slot_and_status_never_the_key() -> None:
    log: list[str] = []
    model = RotatingModel([_key("a", log, 429), _key("b", log)], KeyPool(2), "groq:m")
    attempts: list[Attempt] = []
    collecting = ATTEMPTS.set(attempts)
    try:
        await Agent(model).run("hi")
    finally:
        ATTEMPTS.reset(collecting)
    assert [(a.endpoint, a.slot, a.status) for a in attempts] == [
        ("groq:m", 0, 429),
        ("groq:m", 1, 200),
    ]
    assert attempts[1].input_tokens > 0 and attempts[1].output_tokens > 0
    await Agent(model).run("hi")  # outside a run nothing is collected, and nothing breaks


async def test_a_busy_model_fails_over_to_the_next_endpoint_not_the_next_key() -> None:
    log: list[str] = []
    busy = RotatingModel([_key("a", log, 503), _key("b", log, 503)], KeyPool(2))
    model = FallbackModel(busy, _key("other endpoint", log))
    assert (await Agent(model).run("hi")).output == "other endpoint"
    assert log == ["a", "other endpoint"]


async def test_a_timeout_fails_over_to_the_next_endpoint() -> None:
    """Some SDKs raise a bare transport error, which a fallback chain would not catch."""
    log: list[str] = []

    def hang(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages, info
        log.append("slow")
        raise httpx2.ReadTimeout("timed out")

    slow = RotatingModel([FunctionModel(hang, model_name="m")], KeyPool(1))
    model = FallbackModel(slow, _key("other endpoint", log))
    assert (await Agent(model).run("hi")).output == "other endpoint"
    assert log == ["slow", "other endpoint"]


async def test_an_endpoint_that_gives_no_answer_twice_rests_and_is_woken_by_a_probe() -> None:
    """Each silent request costs its whole timeout, so the chain passes a silent endpoint
    without asking, and asks once after the rest (report 28 section 3.4)."""
    log: list[str] = []
    up = False

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages, info
        log.append("first")
        if not up:
            raise ModelAPIError("m", "Request timed out.")  # what the OpenAI SDK's timeout becomes
        return ModelResponse(parts=[TextPart("first")], model_name="m")

    clock = Clock()
    pool = KeyPool(1, clock)
    silent = RotatingModel([FunctionModel(respond, model_name="m")], pool, "groq:m")
    chain = FallbackModel(silent, _key("next", log))
    attempts: list[Attempt] = []
    collecting = ATTEMPTS.set(attempts)
    try:
        for _ in range(4):
            assert (await Agent(chain).run("hi")).output == "next"
    finally:
        ATTEMPTS.reset(collecting)
    assert log.count("first") == SILENT_TRIP  # the third and fourth turns did not ask it
    assert [a.status for a in attempts if a.endpoint == "groq:m"] == [0, 0]
    clock.now = ENDPOINT_REST
    assert (await Agent(chain).run("hi")).output == "next"  # the probe, still silent
    assert log.count("first") == SILENT_TRIP + 1 and pool.closed()
    clock.now = 2 * ENDPOINT_REST
    up = True
    assert (await Agent(chain).run("hi")).output == "first"
    assert (await Agent(chain).run("hi")).output == "first" and not pool.closed()


async def test_a_request_the_turns_deadline_cut_after_a_long_wait_counts_as_no_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A stream that trickles never meets the read timeout, so only the turn's deadline ends
    it: such a request was a hang and the endpoint rests as after two timeouts. A request cut
    sooner was cut for its caller's reasons."""

    async def hang(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages, info
        await asyncio.Event().wait()
        raise AssertionError

    for slow_after, rests in ((0.01, True), (60.0, False)):
        monkeypatch.setattr(keys, "CUT_SLOW_S", slow_after)
        pool = KeyPool(1)
        hung = RotatingModel([FunctionModel(hang, model_name="m")], pool, "groq:m")
        attempts: list[Attempt] = []
        collecting = ATTEMPTS.set(attempts)
        try:
            for _ in range(SILENT_TRIP):
                with pytest.raises(TimeoutError):
                    async with asyncio.timeout(0.05):
                        await Agent(hung).run("hi")
        finally:
            ATTEMPTS.reset(collecting)
        assert pool.closed() is rests
        assert len(attempts) == (SILENT_TRIP if rests else 0)


async def test_an_answer_between_two_silences_keeps_the_endpoint_open() -> None:
    log: list[str] = []
    replies = iter([None, 503, None, None])

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages, info
        status = next(replies)
        if status is None:
            raise httpx2.ReadTimeout("timed out")
        raise ModelHTTPError(status, "m")  # busy, but it answered

    pool = KeyPool(1)
    chain = FallbackModel(RotatingModel([FunctionModel(respond, model_name="m")], pool),
                          _key("next", log))  # fmt: skip
    for closed in (False, False, False, True):
        await Agent(chain).run("hi")
        assert pool.closed() is closed


async def test_a_stream_is_opened_on_the_next_key_when_one_is_refused() -> None:
    log: list[str] = []
    pool = KeyPool(2)
    model = RotatingModel([_stream("a", log, 429), _stream("b", log)], pool, "groq:m")
    attempts: list[Attempt] = []
    collecting = ATTEMPTS.set(attempts)
    try:
        assert await _streamed(model) == "b!"
        assert await _streamed(model) == "b!"  # a rests
    finally:
        ATTEMPTS.reset(collecting)
    assert log == ["a", "b", "b"]
    assert [(a.slot, a.status) for a in attempts] == [(0, 429), (1, 200), (1, 200)]
    assert attempts[1].output_tokens > 0
    # A 429 keeps the quota it named, for `ops health` (migration 0070); this one named none.
    assert [a.quota for a in attempts] == ["none named", None, None]


async def test_a_stream_nobody_will_open_goes_to_the_next_endpoint() -> None:
    log: list[str] = []
    busy = RotatingModel([_stream("a", log, 503)], KeyPool(1))
    resting = RotatingModel([_stream("b", log, 429)], KeyPool(1))
    other = RotatingModel([_stream("c", log)], KeyPool(1))
    assert await _streamed(FallbackModel(busy, resting, other)) == "c!"
    assert await _streamed(FallbackModel(busy, resting, other)) == "c!"
    assert log == ["a", "b", "c", "a", "c"]  # the resting key is not asked again


async def test_a_stream_that_breaks_partway_stays_on_its_key_and_counts_as_no_answer() -> None:
    log: list[str] = []
    pool = KeyPool(2)
    lost = httpx2.ReadTimeout("slow")
    model = RotatingModel([_stream("a", log, breaks=lost), _stream("b", log)], pool, "groq:m")
    attempts: list[Attempt] = []
    collecting = ATTEMPTS.set(attempts)
    try:
        with pytest.raises(ModelAPIError):
            await _streamed(model)
    finally:
        ATTEMPTS.reset(collecting)
    assert log == ["a"]  # part of the answer may be on a screen: no second key
    assert [(a.slot, a.status) for a in attempts] == [(0, 0)]
    for _ in range(SILENT_TRIP - 1):
        pool.unanswered()
    assert pool.closed()
    with pytest.raises(ModelHTTPError):  # a resting endpoint opens no stream
        await _streamed(model)
    assert log == ["a"]


async def test_an_eval_waits_out_a_per_minute_limit_instead_of_failing() -> None:
    calls: list[int] = []

    def limited(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages, info
        calls.append(1)
        if len(calls) <= 2:  # both keys hit the per-minute limit, which ends shortly
            raise ModelHTTPError(429, "m", {"retryDelay": "0.05s"})
        return ModelResponse(parts=[TextPart("answered")], model_name="m")

    keys = [FunctionModel(limited, model_name="m"), FunctionModel(limited, model_name="m")]
    waiting = RotatingModel(keys, KeyPool(2, wait_s=1.0))
    assert (await Agent(waiting).run("hi")).output == "answered"
    assert len(calls) == 3
    calls.clear()
    failing_over = RotatingModel(keys, KeyPool(2))  # the app: no wait, the chain moves on
    with pytest.raises(ModelHTTPError):
        await Agent(failing_over).run("hi")


SHARED = {"error": {"code": 429, "message": "Resource has been exhausted (e.g. check quota)."}}


async def test_a_limit_the_keys_share_is_met_three_times_not_once_per_key() -> None:
    """Measured 2026-10-14: after about 120,000 input tokens in a minute every one of 42 free
    Gemini keys answered 429 with no quota named, for about 35 s."""
    log: list[str] = []
    clock = Clock()
    pool = KeyPool(6, clock)
    keys = [_key(name, log, 429, SHARED) for name in "abcdef"]
    model = FallbackModel(RotatingModel(keys, pool), _key("z", log))
    assert (await Agent(model).run("hi")).output == "z"
    assert log == ["a", "b", "c", "z"]
    assert (await Agent(model).run("hi")).output == "z"  # nobody is asked while it lasts
    assert log == ["a", "b", "c", "z", "z"]
    clock.now = SHARED_REST
    assert sorted(pool.order()) == [3, 4, 5]  # the three that were asked rest their minute


async def test_a_limit_that_names_its_quota_is_the_keys_own() -> None:
    log: list[str] = []
    named = {"quotaId": "GenerateRequestsPerMinutePerProjectPerModel", "retryDelay": "20s"}
    keys = [_key(name, log, 429, named) for name in "abcde"] + [_key("f", log)]
    assert (await Agent(RotatingModel(keys, KeyPool(6))).run("hi")).output == "f"
    assert log == ["a", "b", "c", "d", "e", "f"]


async def test_an_eval_waits_out_a_shared_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("pa_sakha_core.llm.keys.SHARED_REST", 0.05)
    calls: list[int] = []

    def limited(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages, info
        calls.append(1)
        if len(calls) <= 3:
            raise ModelHTTPError(429, "m", SHARED)
        return ModelResponse(parts=[TextPart("answered")], model_name="m")

    keys = [FunctionModel(limited, model_name="m") for _ in range(5)]
    assert (await Agent(RotatingModel(keys, KeyPool(5, wait_s=1.0))).run("hi")).output == "answered"
    assert len(calls) == 4


async def test_an_eval_outwaits_a_shared_limit_of_a_few_minutes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Falling over to Groq's Qwen, whose token limit is a fraction of Gemini's, lost six
    cases of a trial on 2026-10-14: an eval waits out the shared limit instead."""
    monkeypatch.setattr("pa_sakha_core.llm.keys.SHARED_REST", 0.01)
    monkeypatch.setattr("pa_sakha_core.llm.keys.MINUTE", 0.01)  # each refused key's own rest
    calls: list[int] = []

    def limited(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages, info
        calls.append(1)
        if len(calls) <= 3 * 5:  # five rounds of three keys
            raise ModelHTTPError(429, "m", SHARED)
        return ModelResponse(parts=[TextPart("answered")], model_name="m")

    keys = [FunctionModel(limited, model_name="m") for _ in range(3)]
    assert (await Agent(RotatingModel(keys, KeyPool(3, wait_s=1.0))).run("hi")).output == "answered"


async def test_an_eval_paces_its_requests_and_the_pause_is_not_latency() -> None:
    log: list[str] = []
    model = RotatingModel([_key("a", log)], KeyPool(1, pace_s=0.2))
    waited: list[float] = []
    token = WAITED.set(waited)
    try:
        started = time.monotonic()
        for _ in range(3):
            await Agent(model).run("hi")
    finally:
        WAITED.reset(token)
    assert time.monotonic() - started >= 0.4 and len(waited) == 2
    instant = RotatingModel([_key("b", log)], KeyPool(1))  # the app never paces
    started = time.monotonic()
    for _ in range(3):
        await Agent(instant).run("hi")
    assert time.monotonic() - started < 0.2


async def test_a_stream_meets_a_shared_limit_three_times_too() -> None:
    log: list[str] = []
    keys = [_stream(name, log, 429) for name in "abcdef"]
    model = FallbackModel(RotatingModel(keys, KeyPool(6)), _stream("z", log))
    assert await _streamed(model) == "z!"
    assert log == ["a", "b", "c", "z"]


async def test_when_every_key_rests_the_chain_moves_on_without_a_request() -> None:
    log: list[str] = []
    pool = KeyPool(2)
    pool.rest(0, HOUR)
    pool.rest(1, HOUR)
    model = FallbackModel(RotatingModel([_key("a", log), _key("b", log)], pool), _key("z", log))
    assert (await Agent(model).run("hi")).output == "z"
    assert log == ["z"]


def test_keys_come_from_lists_and_single_values_without_repeats() -> None:
    settings = _settings(
        gemini_api_key=SecretStr("g1"),
        gemini_api_keys="g1, g2,,g3 ",
        groq_api_keys="q1",
        deepseek_api_key=SecretStr("d1"),
        deepseek_api_keys="d1, d2 ",
    )
    assert api_keys(settings, "google") == ["g1", "g2", "g3"]
    assert api_keys(settings, "groq") == ["q1"]
    assert api_keys(settings, "mistral") == []
    assert api_keys(settings, "deepseek") == ["d1", "d2"]
    build = provider_builder(settings)
    gemini = build(FREE.endpoints["flash_lite"])
    assert isinstance(gemini, RotatingModel) and len(gemini.models) == 3
    again = build(FREE.endpoints["flash_lite"])
    assert isinstance(again, RotatingModel) and again.pool is gemini.pool  # one per endpoint
    with pytest.raises(MissingApiKeyError, match="PA_SAKHA_MISTRAL_API_KEYS"):
        build(FREE.endpoints["mistral_medium"])


def test_training_endpoints_serve_only_processes_that_allow_them() -> None:
    """Free tiers may train on what they get: real users' words never reach them, except in a
    tier the founder named a decision for (A-92: dumps to Gemini's free keys; A-102: background
    work over memory; A-97: chat,
    plans and decisions)."""
    build = provider_builder(_settings())
    app = Router(FREE, _settings(), build)
    for tier, config in FREE.tiers.items():
        trains = [n for n in app.chain(tier, intimate=False) if FREE.endpoints[n].trains]
        assert not trains or config.allowed_by in ("A-92", "A-97", "A-102"), tier
        assert all(FREE.endpoints[n].provider == "google" for n in trains), tier
    assert app.chain("fast", intimate=False) == [
        "flash_lite", "flash_31_lite", "qwen", "gpt_oss_120b", "paid_flash_lite",
        "cerebras_qwen", "cerebras_gpt_oss", "gemma",
    ]  # fmt: skip
    assert app.chain("agent", intimate=False) == [
        "qwen", "gpt_oss_120b", "paid_flash_lite", "cerebras_gpt_oss"
    ]  # fmt: skip
    allowed = Router(FREE, _settings(allow_training_endpoints=True), build)
    assert allowed.chain("batch", intimate=False)[:2] == ["flash_lite", "gemma"]
    only_training = FREE.model_copy(
        update={"tiers": {**FREE.tiers, "batch": TierConfig(chain=["flash_lite", "gemma"])}}
    )
    with pytest.raises(TrainingOnlyError):
        Router(only_training, _settings(), build).chain("batch", intimate=False)
    staging = _settings(
        environment="staging", allow_training_endpoints=True, auth_mode="workos",
        workos_api_key=SecretStr("k"), workos_client_id="c", cookie_secret=SecretStr("s"),
    )  # fmt: skip
    with pytest.raises(TrainingOnlyError):
        Router(only_training, staging, build).chain("batch", intimate=False)


def test_evals_reach_a_billed_endpoint_only_after_every_free_one() -> None:
    """A-71: the billed Gemini key is the evals' overflow, behind the free endpoints; the app,
    which never uses a training endpoint, keeps its order."""
    build = provider_builder(_settings())
    evals = Router(FREE, _settings(allow_training_endpoints=True), build)
    for tier in FREE.tiers:
        chain = evals.chain(tier, intimate=False)
        billed = [n for n in chain if FREE.endpoints[n].price.input > 0]
        assert chain[len(chain) - len(billed) :] == billed, tier
    decider = evals.chain("decider", intimate=False)
    assert decider.index("flash_lite") < decider.index("paid_flash_lite")
    app = Router(FREE, _settings(), build)
    assert app.chain("decider", intimate=False) == [
        "flash_lite", "flash_31_lite", "qwen", "gpt_oss_20b", "paid_flash_lite", "cerebras_qwen"
    ]  # fmt: skip


def test_intimate_turns_go_where_nothing_is_kept_first_and_on_only_where_decided() -> None:
    build = provider_builder(_settings())
    app = Router(FREE, _settings(), build)
    # A-108: chat's and the readers' hard turns go on to the free Gemini keys after Groq's.
    gemini = ["flash_lite", "flash_31_lite"]
    assert app.chain("fast", intimate=True) == ["qwen", "gpt_oss_120b", *gemini, "gemma"]
    assert app.chain("extract", intimate=True) == ["qwen", "gpt_oss_120b", *gemini]
    # Every other tier keeps a hard turn where nothing is kept.
    assert app.chain("agent", intimate=True) == ["qwen", "gpt_oss_120b"]
    assert app.chain("decider", intimate=True) == ["qwen", "gpt_oss_20b"]
    evals = Router(FREE, _settings(allow_training_endpoints=True), build)
    # Evals route as the app: no other endpoint that trains (DeepSeek) and no billed one.
    assert evals.chain("fast", intimate=True) == ["qwen", "gpt_oss_120b", *gemini, "gemma"]
    assert evals.chain("agent", intimate=True) == ["qwen", "gpt_oss_120b"]


def test_a_provider_without_keys_is_left_out_of_the_chain() -> None:
    settings = _settings(groq_api_keys="g1,g2", gemini_api_keys="k1")  # none for Cerebras
    model = Router(FREE, settings, provider_builder(settings)).model("fast", intimate=False)
    chain = cast(Steady, model).wrapped
    assert isinstance(chain, FallbackModel)
    # Gemini's free keys first (A-97), then Groq; Cerebras and the paid key have no keys here.
    assert [m.model_name for m in chain.models] == [
        FREE.endpoints[n].model
        for n in ("flash_lite", "flash_31_lite", "qwen", "gpt_oss_120b", "gemma")
    ]
    bare = _settings(groq_api_keys=[])
    with pytest.raises(MissingApiKeyError):
        Router(FREE, bare, provider_builder(bare)).model("fast", intimate=False)


def test_the_free_registry_is_marked_honestly() -> None:
    for name, endpoint in FREE.endpoints.items():
        assert endpoint.zdr == (endpoint.provider == "groq"), name  # ZDR on since 2026-09-30
        # A-30: billed, keeps abuse logs 55 days; A-82: prepaid, synthetic evals alone
        paid = endpoint.provider in ("google_paid", "deepseek")
        assert (endpoint.price.input > 0) == paid, name  # every other endpoint is a free tier
        # Free Gemini trains, and so do NVIDIA's trial catalog and DeepSeek; Groq never does;
        # Mistral stopped when the founder opted out.
        assert endpoint.trains == (endpoint.provider in ("google", "nvidia", "deepseek")), name


def test_free_and_paid_gemini_are_told_apart_by_the_chain_that_ran() -> None:
    # Both report "gemini-3.5-flash-lite"; the app's chains drop the free one (it trains).
    assert FREE.endpoint_for_model("gemini-3.5-flash-lite", among=["qwen", "paid_flash_lite"]) == (
        "paid_flash_lite",
        FREE.endpoints["paid_flash_lite"],
    )
    found = FREE.endpoint_for_model("gemini-3.5-flash-lite", among=["flash_lite", "qwen"])
    assert found is not None and found[0] == "flash_lite"


def test_nvidia_serves_evals_only_and_is_in_no_chain() -> None:
    """Its trial terms allow evaluation alone (A-49, report 27)."""
    names = [n for n, e in FREE.endpoints.items() if e.provider == "nvidia"]
    assert names and all(FREE.endpoints[n].trains for n in names)
    for tier, config in FREE.tiers.items():
        assert not set(names) & set(config.chain + config.trial), tier
    settings = _settings(nvidia_api_keys="n1", allow_training_endpoints=True)
    assert api_keys(settings, "nvidia") == ["n1"]
    built = provider_builder(settings)(FREE.endpoints["nvidia_gpt_oss_20b"])
    assert isinstance(built, RotatingModel) and built.endpoint == "nvidia:openai/gpt-oss-20b"
    with pytest.raises(MissingApiKeyError, match="PA_SAKHA_NVIDIA_API_KEYS"):
        provider_builder(_settings())(FREE.endpoints["nvidia_gpt_oss_20b"])
    # Even at the head of a chain it never reaches the app, which drops what trains.
    led = FREE.model_copy(
        update={"tiers": {**FREE.tiers, "fast": TierConfig(chain=["nvidia_gpt_oss_20b", "qwen"])}}
    )
    app = Router(led, _settings(nvidia_api_keys="n1"), provider_builder(_settings()))
    assert app.chain("fast", intimate=False) == ["qwen"]


def test_deepseek_is_the_last_route_for_evals_and_never_the_apps() -> None:
    """Prepaid credit as overflow for synthetic evals alone (A-82)."""
    keyed = {"groq_api_keys": "k1", "deepseek_api_keys": "d1"}
    evals = _settings(**keyed, allow_training_endpoints=True)
    for tier in ("decider", "fast", "agent", "deep", "batch"):
        assert FREE.tiers[tier].chain[-1] == "deepseek_flash", tier
        app = Router(FREE, _settings(**keyed), provider_builder(_settings(**keyed)))
        assert "deepseek_flash" not in app.chain(tier, intimate=False), tier
        ours = Router(FREE, evals, provider_builder(evals))
        assert ours.chain(tier, intimate=False)[-1] == "deepseek_flash", tier
    built = provider_builder(evals)(FREE.endpoints["deepseek_flash"])
    assert isinstance(built, RotatingModel)
    # Thinking refuses the forced tool call a typed answer is asked with.
    assert (built.models[0].settings or {}).get("extra_body") == {"thinking": {"type": "disabled"}}
    assert (built.models[0].settings or {}).get("timeout") == 60


async def _provider(answer: bytes | None, seen: list[bytes]) -> asyncio.Server:
    """A stand-in provider on a local port: it notes each request, then answers with `answer`
    or, given None, says nothing until the caller gives up."""

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        head = await reader.readuntil(b"\r\n\r\n")
        size = re.search(rb"content-length: (\d+)", head.lower())
        assert size is not None
        seen.append(await reader.readexactly(int(size[1])))
        if answer is None:
            await reader.read()  # until the caller hangs up
        else:
            writer.write(answer)
            await writer.drain()
        writer.close()

    return await asyncio.start_server(handle, "127.0.0.1", 0)


def _served(server: asyncio.Server, monkeypatch: pytest.MonkeyPatch, timeout_s: int = 1) -> Model:
    port = server.sockets[0].getsockname()[1]
    monkeypatch.setitem(router.BASE_URLS, "groq", f"http://127.0.0.1:{port}/v1")
    endpoint = FREE.endpoints["qwen"].model_copy(update={"timeout_s": timeout_s})
    return provider_builder(_settings(groq_api_keys="k1"))(endpoint)


async def test_an_endpoint_that_hangs_is_asked_once_then_the_chain_moves_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The provider's SDK retried twice by itself: a 60 second timeout cost three minutes, the
    whole of a turn's deadline, before the next endpoint was tried (report 28 section 3)."""
    seen: list[bytes] = []
    log: list[str] = []
    async with await _provider(None, seen) as server:
        chain = FallbackModel(_served(server, monkeypatch), _key("next", log))
        started = time.monotonic()
        with override_allow_model_requests(True):
            result = await Agent(chain).run("hello")
    assert result.output == "next"
    assert len(seen) == 1
    assert time.monotonic() - started < 2.5


async def test_a_rate_limited_key_rests_after_one_request(monkeypatch: pytest.MonkeyPatch) -> None:
    busy = (
        b"HTTP/1.1 429 Too Many Requests\r\ncontent-length: 2\r\nretry-after: 7\r\n"
        b"connection: close\r\n\r\n{}"
    )
    seen: list[bytes] = []
    async with await _provider(busy, seen) as server:
        model = _served(server, monkeypatch)
        assert isinstance(model, RotatingModel)
        with pytest.raises(ModelHTTPError), override_allow_model_requests(True):
            await Agent(model).run("hello")
    assert len(seen) == 1  # the SDK did not ask again before the pool rested the key
    assert 6 < model.pool.ready_in() <= 7


def test_what_is_costly_is_made_once_for_the_process() -> None:
    """A turn used to build an SDK client and an HTTP client per key per endpoint, so no
    connection outlived its turn (report 28 section 3)."""
    build = provider_builder(_settings(groq_api_keys="k1,k2"))
    qwen, again, other = (build(FREE.endpoints[n]) for n in ("qwen", "qwen", "gpt_oss_120b"))
    assert isinstance(qwen, RotatingModel) and isinstance(again, RotatingModel)
    assert isinstance(other, RotatingModel)
    first, second = (cast(OpenAIChatModel, m).client for m in qwen.models)
    assert first is not second and first.max_retries == 0
    assert cast(OpenAIChatModel, again.models[0]).client is first
    assert cast(OpenAIChatModel, other.models[0]).client is first  # one client per key


def test_a_process_carries_only_the_sdks_of_providers_it_builds() -> None:
    """Anthropic's SDK alone is about 55 MB and 0.6 s of import (report 28 section 2)."""
    code = (
        "import sys, pa_sakha_core.llm.router;"
        "print(sorted({'anthropic', 'google.genai', 'typesafe_sdk'} & set(sys.modules)))"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "[]"


def test_every_endpoint_names_the_time_it_may_take() -> None:
    """Without one a request may hang for ten minutes, past a chat turn's whole deadline."""
    for registry_ in (FREE, load_registry()):
        for name, endpoint in registry_.endpoints.items():
            assert endpoint.timeout_s and endpoint.timeout_s <= 180, name


def test_an_endpoint_that_answers_slowly_goes_behind_the_others_for_a_while() -> None:
    """3.5 Flash-Lite took 18 to 21 s at the median on the evening of 2026-11-04, where 3.1
    Flash-Lite took 1.4 s (report 50): three slow answers in a row send an endpoint back."""
    clock = Clock()
    pool = KeyPool(1, clock)
    pool.took(SLOW_S + 10, 40)
    pool.took(1.5, 40)
    pool.took(SLOW_S + 12, 40)
    assert pool.slow()  # the median of three is slow
    clock.now = SLOW_REST
    assert not pool.slow()  # it goes first again after its rest
    pool.took(SLOW_S + 5, 30)
    assert pool.slow()  # and one more slow answer sends it straight back
    clock.now = 2 * SLOW_REST
    pool.took(2.0, 30)  # a quick one ends the probation
    pool.took(SLOW_S + 5, 30)
    assert not pool.slow()
    long = KeyPool(1, clock)
    for _ in range(3):
        long.took(SLOW_S + 2, 2000)  # a long reply takes its time: not slow
    assert not long.slow()
    evals = KeyPool(1, clock, wait_s=60)
    for _ in range(3):
        evals.took(SLOW_S + 20, 10)
    assert not evals.slow()  # a trial keeps to the chain it tests


async def test_a_chain_asks_a_slow_endpoint_last() -> None:
    log: list[str] = []

    def both(name: str) -> FunctionModel:
        def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            del messages, info
            log.append(name)
            return ModelResponse(parts=[TextPart(name)], model_name="m")

        async def stream(messages: list[ModelMessage], info: AgentInfo) -> AsyncIterator[str]:
            del messages, info
            log.append(name)
            yield name

        return FunctionModel(respond, stream_function=stream, model_name="m")

    first = KeyPool(1)
    chain = Quickest(
        RotatingModel([both("first")], first), RotatingModel([both("second")], KeyPool(1))
    )
    assert (await Agent(chain).run("hi")).output == "first"
    for _ in range(3):
        first.took(SLOW_S + 10, 10)
    assert (await Agent(chain).run("hi")).output == "second"
    async with Agent(chain).run_stream("hi") as run:
        assert await run.get_output() == "second"
    assert log == ["first", "second", "second"]


def test_a_429_names_its_quota_for_the_log_and_nothing_else() -> None:
    """The log line of a refused key says which limit refused, so a busy minute is told from
    a spent day (the founder's live test, 2026-11-07, showed only the status)."""
    body = {
        "error": {
            "message": "words the person said must never reach the log",
            "details": [
                {
                    "violations": [
                        {"quotaId": "GenerateRequestsPerMinutePerProjectPerModel-FreeTier"}
                    ]
                },
                {
                    "violations": [
                        {"quotaId": "GenerateRequestsPerMinutePerProjectPerModel-FreeTier"}
                    ]
                },
            ],
        }
    }
    named = quotas_named(ModelHTTPError(429, "m", body))
    assert named == "GenerateRequestsPerMinutePerProjectPerModel-FreeTier"
    assert quotas_named(ModelHTTPError(429, "m", "slow down")) == "none named"
