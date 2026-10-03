from collections.abc import Callable
from decimal import Decimal

import pytest
from pydantic import BaseModel, SecretStr
from pydantic_ai import Agent
from pydantic_ai.exceptions import ModelHTTPError, UsageLimitExceeded
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models import Model
from pydantic_ai.models.fallback import FallbackModel
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.test import TestModel
from pydantic_ai.usage import RequestUsage
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import ModelCall
from pa_sakha_core.db.session import user_session
from pa_sakha_core.llm.decisions import TURN_ROUTE_DEFAULT, TurnRoute
from pa_sakha_core.llm.registry import Endpoint, load_registry, prompt_hash
from pa_sakha_core.llm.router import MissingApiKeyError, NoZdrRouteError, Router, provider_builder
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
    assert isinstance(router.model("fast", intimate=False), FallbackModel)


async def test_a_streamed_run_asks_for_text_only_where_text_streams() -> None:
    first, second = REGISTRY.tiers["fast"].chain[:2]
    writes = REGISTRY.endpoints[first].model_copy(update={"streams_text": True})
    registry = REGISTRY.model_copy(update={"endpoints": {**REGISTRY.endpoints, first: writes}})
    asked: list[tuple[str, bool]] = []
    busy: set[str] = set()

    def build(endpoint: Endpoint) -> Model:
        def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            del messages
            if endpoint.model in busy:
                raise ModelHTTPError(429, endpoint.model, "busy")
            asked.append((endpoint.model, bool(info.output_tools)))
            if info.output_tools:
                return ModelResponse([ToolCallPart(info.output_tools[0].name, {"reply": "hi"})])
            return ModelResponse([TextPart('{"reply": "hi"}')])

        return FunctionModel(respond, model_name=endpoint.model)

    class Reply(BaseModel):
        reply: str

    router = Router(registry, _settings(), build)
    agent = Agent(output_type=Reply)
    by_tool, as_text = (writes.model, True), (writes.model, False)
    streamed = router.model("fast", intimate=False, streamed=True)
    assert (await agent.run("hi", model=streamed)).output.reply == "hi"
    assert asked == [as_text]
    # A run that is not streamed asks as before, and so does an endpoint without the mark.
    await agent.run("hi", model=router.model("fast", intimate=False))
    assert asked == [as_text, by_tool]
    busy.add(writes.model)
    await agent.run("hi", model=streamed)
    assert asked[2:] == [(REGISTRY.endpoints[second].model, True)]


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
