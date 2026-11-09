import asyncio
import json
from collections.abc import AsyncIterable, AsyncIterator, Callable
from decimal import Decimal
from pathlib import Path
from typing import Any, ClassVar, cast

import pytest
from pydantic import BaseModel, SecretStr
from pydantic_ai import Agent, RunContext
from pydantic_ai.exceptions import ModelHTTPError, UsageLimitExceeded
from pydantic_ai.messages import (
    AgentStreamEvent,
    ModelMessage,
    ModelResponse,
    PartStartEvent,
    TextPart,
    ToolCallPart,
    UserPromptPart,
)
from pydantic_ai.models import Model
from pydantic_ai.models.fallback import FallbackModel
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, DeltaToolCalls, FunctionModel
from pydantic_ai.models.test import TestModel
from pydantic_ai.usage import RequestUsage
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import ModelCall
from pa_sakha_core.db.session import user_session
from pa_sakha_core.llm import registry
from pa_sakha_core.llm.decisions import TURN_ROUTE_DEFAULT, TurnRoute
from pa_sakha_core.llm.keys import ATTEMPTS, Attempt, KeyPool, RotatingModel
from pa_sakha_core.llm.registry import Endpoint, load_registry, prompt_hash
from pa_sakha_core.llm.router import (
    MissingApiKeyError,
    NoZdrRouteError,
    Router,
    Steady,
    provider_builder,
)
from pa_sakha_core.llm.runtime import (
    BudgetExceededError,
    LlmRuntime,
    MeteredCall,
    record_calls,
    spent_today,
)
from pa_sakha_core.settings import Settings

Sessions = async_sessionmaker[AsyncSession]
REGISTRY = load_registry()


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {"environment": "test", **overrides}
    return Settings(_env_file=None, **values)  # pyright: ignore[reportCallIssue, reportArgumentType]


def _builder(overrides: dict[str, Model] | None = None) -> Callable[[Endpoint], Model]:
    """TestModel per endpoint unless a test overrides it; never touches the network."""
    overrides = overrides or {}

    def build(endpoint: Endpoint) -> Model:
        return overrides.get(endpoint.model) or TestModel(model_name=endpoint.model)

    return build


def _runtime(sessions: Sessions, build: Callable[[Endpoint], Model] | None = None) -> LlmRuntime:
    return LlmRuntime(Router(REGISTRY, _settings(), build or _builder()), sessions)


async def _ledger(sessions: Sessions, user_id: object) -> list[ModelCall]:
    async with user_session(sessions, user_id) as session:  # pyright: ignore[reportArgumentType]
        return list(await session.scalars(select(ModelCall).order_by(ModelCall.at)))


def test_tiers_build_fallback_chains_in_registry_order() -> None:
    router = Router(REGISTRY, _settings(), _builder())
    assert router.chain("agent", intimate=False) == ["sonnet5", "gpt6_sol"]
    chain = cast(Steady, router.model("fast", intimate=False)).wrapped
    assert isinstance(chain, FallbackModel)


def test_gemini_free_keys_serve_only_the_tiers_a_decision_names() -> None:
    free = load_registry(Path(registry.__file__).with_name("models.free.toml"))
    app = Router(free, _settings(), _builder())
    # Dumps and captures (A-92), chat, plans and decisions (A-97) go to Gemini's free keys
    # first; other tiers still drop every endpoint that trains, and an intimate turn still
    # goes only where nothing is kept.
    for tier in ("extract", "fast", "decider"):
        assert app.chain(tier, intimate=False)[:2] == ["flash_lite", "flash_31_lite"], tier
    assert not [n for n in app.chain("agent", intimate=False) if free.endpoints[n].trains]
    # Background work over memory (A-102): the stronger Flash models first, and still only
    # where nothing is kept for an intimate piece of it.
    assert app.chain("deep", intimate=False)[:4] == [
        "gemini_36_flash", "gemini_3_flash", "gemini_flash", "flash_lite"
    ]  # fmt: skip
    assert all(free.endpoints[n].zdr for n in app.chain("deep", intimate=True))
    # A hard turn of chat or the readers goes where nothing is kept first, then (A-108) to
    # the free Gemini keys; Google's are the only endpoints that train it ever reaches.
    for tier in ("extract", "fast"):
        hard = app.chain(tier, intimate=True)
        assert hard[:2] == ["qwen", "gpt_oss_120b"], tier
        assert all(free.endpoints[n].provider == "google" for n in hard[2:]), tier
    assert not [n for n in app.chain("decider", intimate=True) if not free.endpoints[n].zdr]


def test_a_decision_lets_in_no_endpoint_that_trains_but_gemini() -> None:
    free = load_registry(Path(registry.__file__).with_name("models.free.toml"))
    app = Router(free, _settings(), _builder())
    assert free.endpoints["deepseek_flash"].trains
    assert "deepseek_flash" in free.tiers["fast"].chain  # the evals' overflow (A-82)
    for tier, config in free.tiers.items():
        if config.allowed_by is not None:
            kept = app.chain(tier, intimate=False)
            assert all(
                not free.endpoints[n].trains or free.endpoints[n].provider == "google" for n in kept
            ), tier


class Reply(BaseModel):
    reply: str


class SentAsAnEvent(Exception):
    """What a provider's SDK raises for an error that arrives as an event of the stream."""

    body: ClassVar[dict[str, object]] = {"code": "tool_use_failed", "status_code": 400}


async def test_a_stream_that_breaks_after_it_opened_is_answered_by_the_chain() -> None:
    first, second = (REGISTRY.endpoints[name].model for name in REGISTRY.tiers["fast"].chain[:2])
    asked: list[tuple[str, str]] = []

    def one(endpoint: Endpoint) -> Model:
        def whole(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            del messages
            asked.append((endpoint.model, "whole"))
            if endpoint.model == first:  # asked whole, the provider says so with a status
                raise ModelHTTPError(400, first, "tool_use_failed")
            said = {"reply": f"from {endpoint.model}"}
            return ModelResponse([ToolCallPart(info.output_tools[0].name, said)])

        async def stream(
            messages: list[ModelMessage], info: AgentInfo
        ) -> AsyncIterator[DeltaToolCalls]:
            del messages
            asked.append((endpoint.model, "stream"))
            yield {0: DeltaToolCall(name=info.output_tools[0].name, tool_call_id="call")}
            yield {0: DeltaToolCall(json_args='{"reply": "from the fi')}
            raise SentAsAnEvent("Tool choice is required, but model did not call a tool")

        return FunctionModel(whole, stream_function=stream, model_name=endpoint.model)

    def build(endpoint: Endpoint) -> Model:
        return RotatingModel([one(endpoint)], KeyPool(1), endpoint.model)

    written: list[str] = []

    async def listen(ctx: RunContext[Any], events: AsyncIterable[AgentStreamEvent]) -> None:
        del ctx
        async for event in events:
            if isinstance(event, PartStartEvent) and isinstance(event.part, ToolCallPart):
                written.append(event.part.args_as_json_str())

    model = Router(REGISTRY, _settings(), build).model("fast", intimate=False)
    attempts: list[Attempt] = []
    collecting = ATTEMPTS.set(attempts)
    try:
        run = await Agent(output_type=Reply).run("hi", model=model, event_stream_handler=listen)
    finally:
        ATTEMPTS.reset(collecting)
    assert run.output.reply == f"from {second}"
    assert asked == [(first, "stream"), (first, "whole"), (second, "whole")]
    # The listener gets the new answer whole, from its start, after what the broken one sent.
    assert json.loads(written[-1]) == {"reply": f"from {second}"}
    # The broken stream is on record as the error it was, not as an answer.
    assert [(a.endpoint, a.status) for a in attempts] == [(first, 400), (second, 200), (first, 400)]


def test_intimate_turns_fail_closed_without_a_zdr_endpoint() -> None:
    router = Router(REGISTRY, _settings(), _builder())
    with pytest.raises(NoZdrRouteError):
        router.chain("agent", intimate=True)


def test_non_zdr_escape_hatch_only_works_in_local_and_test() -> None:
    allowed = Router(REGISTRY, _settings(allow_non_zdr_intimate=True), _builder())
    assert allowed.chain("agent", intimate=True) == ["sonnet5", "gpt6_sol"]
    staging = _settings(
        environment="staging",
        allow_non_zdr_intimate=True,
        auth_mode="workos",
        workos_api_key=SecretStr("sk"),
        workos_client_id="client",
        cookie_secret=SecretStr("c" * 43 + "="),
    )
    with pytest.raises(NoZdrRouteError):
        Router(REGISTRY, staging, _builder()).chain("agent", intimate=True)


def test_zdr_endpoints_are_kept_for_intimate_turns() -> None:
    raw = REGISTRY.model_dump(mode="json")
    raw["endpoints"]["gpt6_sol"]["zdr"] = True
    registry = type(REGISTRY).model_validate(raw)
    assert Router(registry, _settings(), _builder()).chain("agent", intimate=True) == ["gpt6_sol"]


def test_real_builder_needs_provider_keys() -> None:
    build = provider_builder(_settings())
    with pytest.raises(MissingApiKeyError, match="ANTHROPIC"):
        build(REGISTRY.endpoints["sonnet5"])


async def test_runs_are_metered_at_registry_prices(sessions: Sessions, keyring: Keyring) -> None:
    user = await create_account(sessions, keyring)
    result = await _runtime(sessions).run(Agent(), "plan my day", user_id=user, tier="fast")
    [call] = await _ledger(sessions, user)
    expected = REGISTRY.endpoints["luna"].price
    assert (call.tier, call.endpoint, call.fallback, call.zdr) == ("fast", "luna", False, False)
    assert (
        call.cost_usd
        == (
            result.usage.input_tokens * expected.input
            + result.usage.output_tokens * expected.output
        )
        / 1_000_000
    )
    async with user_session(sessions, user) as session:
        assert (await spent_today(session, user)).usd == call.cost_usd
    # The ledger names the instructions a call ran under by their hash, never by their words.
    assert call.prompt is None  # this agent had none
    briefly = Agent(instructions="Answer in one line.")
    await _runtime(sessions).run(briefly, "plan my day", user_id=user, tier="fast")
    assert (await _ledger(sessions, user))[-1].prompt == prompt_hash("Answer in one line.")
    # What a caller says besides the instructions is part of the name (report 30, X5): a
    # sentence put after the message or a tool's description moves the model as surely.
    said = ("Say only what you know.", "add_item: Adds a task.")
    await _runtime(sessions).run(briefly, "plan my day", user_id=user, tier="fast", also=said)
    named = (await _ledger(sessions, user))[-1].prompt
    assert named == prompt_hash("Answer in one line.", *said)
    assert len({named, prompt_hash("Answer in one line."), prompt_hash("", *said)}) == 3
    # Where one part ends is part of the name too.
    assert prompt_hash("a", "bc") != prompt_hash("ab", "c") != prompt_hash("abc")


def test_a_paid_answer_is_metered_at_the_paid_price(sessions: Sessions) -> None:
    """Free and paid Gemini report one model name; by the name alone a paid answer went in
    the ledger at the free price, and no cap ever saw the money (L1)."""
    from pathlib import Path

    from pydantic_ai.usage import RequestUsage

    from pa_sakha_core.llm import registry as module

    free = load_registry(Path(module.__file__).with_name("models.free.toml"))
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    runtime = LlmRuntime(Router(free, settings, _builder()), sessions)
    chain = list(free.tiers["fast"].chain)
    paid = free.endpoints["paid_flash_lite"]
    response = ModelResponse(
        [], model_name=paid.model, usage=RequestUsage(input_tokens=1000, output_tokens=100)
    )
    by_name = runtime._meter("fast", chain, response)  # pyright: ignore[reportPrivateUsage]
    assert by_name.endpoint == "flash_lite" and by_name.cost_usd == 0
    answered = f"{paid.provider}:{paid.model}"
    call = runtime._meter("fast", chain, response, answered)  # pyright: ignore[reportPrivateUsage]
    assert call.endpoint == "paid_flash_lite" and call.cost_usd > 0 and call.fallback


async def test_an_answer_outlives_a_ledger_that_cannot_be_written(
    sessions: Sessions, keyring: Keyring, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The write after a run had no guard: a ledger still slow when the run ended raised in
    place of an answer the model had given, and whose tools may already have written."""
    from pa_sakha_core.llm import runtime as module

    async def slow(*args: object, **kwargs: object) -> None:
        raise TimeoutError

    monkeypatch.setattr(module, "record_calls", slow)
    user = await create_account(sessions, keyring)
    result = await _runtime(sessions).run(Agent(), "plan my day", user_id=user, tier="fast")
    assert result.output


async def test_provider_errors_fall_back_and_are_metered_on_the_fallback(
    sessions: Sessions, keyring: Keyring
) -> None:
    def down(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        raise ModelHTTPError(503, "claude-sonnet-5", "overloaded")

    build = _builder({"claude-sonnet-5": FunctionModel(down, model_name="claude-sonnet-5")})
    user = await create_account(sessions, keyring)
    await _runtime(sessions, build).run(Agent(), "hard question", user_id=user, tier="agent")
    [call] = await _ledger(sessions, user)
    assert (call.endpoint, call.fallback) == ("gpt6_sol", True)


async def test_soft_cap_downgrades_expensive_tiers_to_fast(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    soft = REGISTRY.budgets["free"].soft_usd
    await _spend(sessions, user, soft)
    await _runtime(sessions).run(Agent(), "deep question", user_id=user, tier="deep")
    assert [c.tier for c in await _ledger(sessions, user)][-1] == "fast"


async def test_hard_cap_refuses_the_turn_without_calling_a_model(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    await _spend(sessions, user, REGISTRY.budgets["free"].hard_usd)
    with pytest.raises(BudgetExceededError):
        await _runtime(sessions).run(Agent(), "anything", user_id=user, tier="fast")
    assert [c.endpoint for c in await _ledger(sessions, user)] == ["seed"]


async def test_two_runs_near_the_hard_cap_overspend_by_at_most_the_request_each_has_in_flight(
    sessions: Sessions, keyring: Keyring
) -> None:
    hard = REGISTRY.budgets["free"].hard_usd
    request_cost = Decimal("0.01")
    user = await create_account(sessions, keyring)
    await _spend(sessions, user, hard - Decimal("0.001"))
    entered = 0
    both_entered = asyncio.Event()

    async def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        nonlocal entered
        del messages, info
        entered += 1
        if entered == 2:
            both_entered.set()
        await asyncio.wait_for(both_entered.wait(), timeout=5)
        return ModelResponse(
            parts=[TextPart("done")],
            usage=RequestUsage(output_tokens=20_000),
            model_name="gpt-6-luna",
        )

    build = _builder({"gpt-6-luna": FunctionModel(answer, model_name="gpt-6-luna")})
    runtime = _runtime(sessions, build)
    results = await asyncio.gather(
        runtime.run(Agent(), "first", user_id=user, tier="fast"),
        runtime.run(Agent(), "second", user_id=user, tier="fast"),
        return_exceptions=True,
    )
    assert entered == 2
    assert all(isinstance(result, UsageLimitExceeded) for result in results)
    calls = [call for call in await _ledger(sessions, user) if call.endpoint != "seed"]
    assert len(calls) == 2
    assert all(call.cost_usd == request_cost for call in calls)
    async with user_session(sessions, user) as session:
        spent = (await spent_today(session, user)).usd
    # Both requests were sent before either was answered, so both are paid; no more than that.
    assert spent == hard - Decimal("0.001") + 2 * request_cost


async def test_a_long_run_stops_before_its_next_request_once_another_run_crossed_the_cap(
    sessions: Sessions, keyring: Keyring
) -> None:
    """A13: a run used to take its cost limit from what was spent when it began and record its
    calls only at its end, so a tool loop beside another run could spend a whole run past the
    cap. Each call is now recorded as it is metered and each later request checks the day."""
    hard = REGISTRY.budgets["free"].hard_usd
    user = await create_account(sessions, keyring)
    await _spend(sessions, user, hard - Decimal("0.015"))
    other_done, looped = asyncio.Event(), asyncio.Event()
    asked: list[str] = []

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del info
        prompts = [p.content for p in messages[0].parts if isinstance(p, UserPromptPart)]
        said = prompts[0] if prompts and isinstance(prompts[0], str) else ""
        asked.append(said)
        part = ToolCallPart("lookup", {}) if said == "loop" else TextPart("done")
        return ModelResponse(
            parts=[part], usage=RequestUsage(output_tokens=20_000), model_name="gpt-6-luna"
        )

    looping = Agent()

    @looping.tool_plain
    async def lookup() -> str:  # pyright: ignore[reportUnusedFunction]
        looped.set()  # its first request is answered and in the ledger
        await asyncio.wait_for(other_done.wait(), timeout=5)
        return "more"

    build = _builder({"gpt-6-luna": FunctionModel(answer, model_name="gpt-6-luna")})
    runtime = _runtime(sessions, build)
    loop = asyncio.create_task(runtime.run(looping, "loop", user_id=user, tier="fast"))
    await asyncio.wait_for(looped.wait(), timeout=5)
    with pytest.raises(UsageLimitExceeded):  # its one request is paid and crosses the cap
        await runtime.run(Agent(), "once", user_id=user, tier="fast")
    other_done.set()
    with pytest.raises(UsageLimitExceeded):
        await loop
    assert asked == ["loop", "once"]  # the loop's second request was never sent
    async with user_session(sessions, user) as session:
        spent = (await spent_today(session, user)).usd
    assert spent == hard + Decimal("0.005")


async def test_cost_limit_stops_a_runaway_tool_loop_and_still_records_spend(
    sessions: Sessions, keyring: Keyring
) -> None:
    def loop(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        # Expensive requests that keep calling a tool and never finish.
        return ModelResponse(
            parts=[ToolCallPart("lookup", {})],
            usage=RequestUsage(input_tokens=200_000, output_tokens=5_000),
            model_name="pa-sakha-private-model",
        )

    agent = Agent()

    @agent.tool_plain
    def lookup() -> str:  # pyright: ignore[reportUnusedFunction]
        return "more"

    # A model genai-prices does not know: only our registry price can enforce the limit.
    raw = REGISTRY.model_dump(mode="json")
    raw["endpoints"]["luna"]["model"] = "pa-sakha-private-model"
    registry = type(REGISTRY).model_validate(raw)
    build = _builder(
        {"pa-sakha-private-model": FunctionModel(loop, model_name="pa-sakha-private-model")}
    )
    runtime = LlmRuntime(Router(registry, _settings(), build), sessions)
    user = await create_account(sessions, keyring)
    with pytest.raises(UsageLimitExceeded, match="cost_limit"):
        await runtime.run(agent, "loop", user_id=user, tier="fast")
    calls = await _ledger(sessions, user)
    assert 2 <= len(calls) < 50  # stopped by cost, long before the default request limit
    async with user_session(sessions, user) as session:
        spent = (await spent_today(session, user)).usd
    assert spent == sum(c.cost_usd for c in calls) > REGISTRY.budgets["free"].hard_usd


async def test_decider_returns_a_typed_answer(sessions: Sessions, keyring: Keyring) -> None:
    build = _builder(
        {"gpt-6-luna": TestModel(model_name="gpt-6-luna", custom_output_args={"needs_agent": True})}
    )
    user = await create_account(sessions, keyring)
    route = await _runtime(sessions, build).decide(
        TurnRoute, "Plan my week", default=TURN_ROUTE_DEFAULT, user_id=user
    )
    assert route.answer == TurnRoute(needs_agent=True) and route.decided
    assert [c.tier for c in await _ledger(sessions, user)] == ["decider"]


async def test_users_cannot_see_each_others_spend(sessions: Sessions, keyring: Keyring) -> None:
    alice = await create_account(sessions, keyring)
    bob = await create_account(sessions, keyring)
    await _runtime(sessions).run(Agent(), "hi", user_id=alice, tier="fast")
    assert await _ledger(sessions, bob) == []
    async with user_session(sessions, bob) as session:
        assert (await spent_today(session, bob)).usd == Decimal(0)


async def _spend(sessions: Sessions, user: object, amount: Decimal) -> None:
    seed = MeteredCall(
        tier="fast",
        endpoint="seed",
        model="seed",
        input_tokens=0,
        cache_read_tokens=0,
        cache_write_tokens=0,
        output_tokens=0,
        cost_usd=amount,
        fallback=False,
        zdr=False,
    )
    async with user_session(sessions, user) as session:  # pyright: ignore[reportArgumentType]
        await record_calls(session, user, [seed], REGISTRY.version)  # pyright: ignore[reportArgumentType]


def test_free_models_are_capped_by_tokens_when_spend_stays_zero() -> None:
    from pa_sakha_core.llm.registry import Budget
    from pa_sakha_core.llm.runtime import Spent, budget_state

    budget = Budget(soft_usd=Decimal("0.1"), hard_usd=Decimal("0.2"), soft_tokens=100,
                    hard_tokens=200)  # fmt: skip
    assert budget_state(Spent(Decimal(0), 99), budget) == "ok"
    assert budget_state(Spent(Decimal(0), 100), budget) == "soft"
    assert budget_state(Spent(Decimal(0), 200), budget) == "hard"
    assert budget_state(Spent(Decimal("0.2"), 0), budget) == "hard"
    no_tokens = Budget(soft_usd=Decimal("0.1"), hard_usd=Decimal("0.2"))
    assert budget_state(Spent(Decimal(0), 10**9), no_tokens) == "ok"
    with pytest.raises(ValueError, match="both"):
        Budget(soft_usd=Decimal("0.1"), hard_usd=Decimal("0.2"), hard_tokens=5)


async def test_a_run_holding_provider_data_skips_every_endpoint_that_trains() -> None:
    from pydantic_ai.messages import ModelRequest
    from pydantic_ai.models import ModelRequestParameters

    from pa_sakha_core.llm import provenance
    from pa_sakha_core.llm.router import NotOnProviderData, ProviderDataRefusedError

    free = load_registry(Path(registry.__file__).with_name("models.free.toml"))
    model = Router(free, _settings(), _builder()).model("fast", intimate=False)
    ask: list[ModelMessage] = [ModelRequest.user_text_prompt("plan my day")]
    params = ModelRequestParameters()
    first = await model.request(ask, None, params)
    with provenance.run_holding("google"):
        held = await model.request(ask, None, params)
    assert first.model_name == free.endpoints["flash_lite"].model  # the free Gemini keys
    assert held.model_name == free.endpoints["qwen"].model  # the first that does not train
    # With nothing else in the chain the run fails rather than send the data.
    alone = NotOnProviderData(TestModel(model_name="trains"))
    with provenance.run_holding("google"), pytest.raises(ProviderDataRefusedError):
        await alone.request(ask, None, params)
    assert (await alone.request(ask, None, params)).model_name == "trains"


async def test_a_request_past_an_endpoints_minute_goes_to_the_next_unsent() -> None:
    """Groq's free models take 8,000 tokens a minute, less than a long chat turn, and answered
    one 429 at once, resting the keys a short turn could have used (2026-11-08)."""
    from pydantic_ai.messages import ModelRequest
    from pydantic_ai.models import ModelRequestParameters

    from pa_sakha_core.llm import provenance
    from pa_sakha_core.llm.router import TooLargeError, WithinItsMinute, request_chars

    free = load_registry(Path(registry.__file__).with_name("models.free.toml"))
    assert free.endpoints["qwen"].limits is not None
    model = Router(free, _settings(), _builder()).model("fast", intimate=False)
    params = ModelRequestParameters()
    long: list[ModelMessage] = [ModelRequest.user_text_prompt("plan my day " * 4_000)]
    assert request_chars(long, params) > 8_000 * 4
    with provenance.run_holding("google"):  # past the Gemini keys, to Groq's qwen first
        answered = await model.request(long, None, params)
    assert answered.model_name != free.endpoints["qwen"].model
    small = WithinItsMinute(TestModel(model_name="groq"), 8_000)
    short: list[ModelMessage] = [ModelRequest.user_text_prompt("plan my day")]
    assert (await small.request(short, None, params)).model_name == "groq"
    with pytest.raises(TooLargeError):
        await small.request(long, None, params)
