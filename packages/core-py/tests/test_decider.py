from collections.abc import Callable
from dataclasses import dataclass

import pytest
from pydantic_ai.exceptions import ModelAPIError
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models import Model, override_allow_model_requests
from pydantic_ai.models.decision import (
    DecisionModel,
    DecisionModelSettings,
    DecisionRequest,
    DecisionResponse,
    NoulAnswer,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import ModelCall
from pa_sakha_core.db.session import user_session
from pa_sakha_core.llm.decisions import TURN_ROUTE_DEFAULT, TurnRoute, yes_probability
from pa_sakha_core.llm.registry import Endpoint, Registry, load_registry
from pa_sakha_core.llm.router import Router, provider_builder
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.settings import Settings

Sessions = async_sessionmaker[AsyncSession]


@dataclass(init=False)
class FakeJev(DecisionModel):
    """A decision model answering every yes/no with one probability; None means it is down."""

    def __init__(self, yes: float | None) -> None:
        super().__init__()
        self.yes, self.asked = yes, 0

    @property
    def model_name(self) -> str:
        return "jev-1.13.0"  # a versioned id, as the jev-latest alias resolves to

    @property
    def system(self) -> str:
        return "typesafe"

    @property
    def base_url(self) -> str:
        return "https://typesafe.invalid"

    async def decide(
        self, request: DecisionRequest, model_settings: DecisionModelSettings
    ) -> DecisionResponse:
        del model_settings
        self.asked += 1
        if self.yes is None:
            raise ModelAPIError(self.model_name, "unavailable")
        answers = {name: NoulAnswer(noul=self.yes) for name in request.questions}
        return DecisionResponse(answers=answers, model_name=self.model_name)  # pyright: ignore[reportArgumentType]


def _llm(needs_agent: bool, calls: list[str]) -> Callable[[Endpoint], Model]:
    def build(endpoint: Endpoint) -> Model:
        def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            del messages
            calls.append(endpoint.model)
            part = ToolCallPart(info.output_tools[0].name, {"needs_agent": needs_agent})
            return ModelResponse(parts=[part], model_name=endpoint.model)

        return FunctionModel(respond, model_name=endpoint.model)

    return build


def _settings(**changes: object) -> Settings:
    return Settings(_env_file=None, environment="test", **changes)  # pyright: ignore[reportCallIssue, reportArgumentType]


async def test_a_language_model_decides_by_default(sessions: Sessions, keyring: Keyring) -> None:
    user = await create_account(sessions, keyring)
    calls: list[str] = []
    runtime = LlmRuntime(Router(load_registry(), _settings(), _llm(True, calls)), sessions)
    decision = await runtime.decide(
        TurnRoute, "Plan my week", default=TURN_ROUTE_DEFAULT, user_id=user
    )
    assert decision.answer == TurnRoute(needs_agent=True) and decision.decided
    assert decision.confidence == {} and decision.model == "gpt-6-luna" and calls == ["gpt-6-luna"]


async def test_jev_on_trial_answers_with_confidence_and_is_metered(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    jev, calls = FakeJev(0.8), list[str]()
    llm = _llm(False, calls)

    def build(endpoint: Endpoint) -> Model:
        return jev if endpoint.provider == "typesafe" else llm(endpoint)

    runtime = LlmRuntime(Router(load_registry(), _settings(model_trials=True), build), sessions)
    # The fake makes no network call; decision models check the switch, FunctionModel does not.
    with override_allow_model_requests(True):
        decision = await runtime.decide(
            TurnRoute,
            "Plan my week",
            default=TURN_ROUTE_DEFAULT,
            user_id=user,
            boolean_threshold=0.5,
        )
    assert decision.answer == TurnRoute(needs_agent=True) and calls == []
    assert decision.model == "jev-1.13.0"
    assert decision.confidence["needs_agent"] == pytest.approx(0.6)  # 0.8 is 0.6 of the way up
    assert yes_probability(True, decision.confidence["needs_agent"]) == pytest.approx(0.8)
    async with user_session(sessions, user) as db:
        (call,) = await db.scalars(select(ModelCall))
    assert (call.endpoint, call.tier, call.fallback) == ("jev", "decider", False)


async def test_a_trial_that_fails_hands_the_decision_to_the_chain(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    jev, calls = FakeJev(None), list[str]()
    llm = _llm(True, calls)

    def build(endpoint: Endpoint) -> Model:
        return jev if endpoint.provider == "typesafe" else llm(endpoint)

    runtime = LlmRuntime(Router(load_registry(), _settings(model_trials=True), build), sessions)
    # The fake makes no network call; decision models check the switch, FunctionModel does not.
    with override_allow_model_requests(True):
        decision = await runtime.decide(
            TurnRoute, "Plan my week", default=TURN_ROUTE_DEFAULT, user_id=user
        )
    assert jev.asked == 1 and calls == ["gpt-6-luna"]
    assert decision.answer.needs_agent and decision.model == "gpt-6-luna"


def test_trials_are_off_unless_asked_and_never_see_intimate_turns() -> None:
    registry = load_registry()
    assert Router(registry, _settings(), provider_builder(_settings())).chain(
        "decider", intimate=False
    ) == ["luna", "flash_lite"]
    trial = Router(registry, _settings(model_trials=True), provider_builder(_settings()))
    assert trial.chain("decider", intimate=False) == ["jev", "luna", "flash_lite"]
    assert trial.chain("fast", intimate=False) == registry.tiers["fast"].chain  # no trial there
    relaxed = _settings(model_trials=True, allow_non_zdr_intimate=True)
    assert "jev" in Router(registry, relaxed, provider_builder(relaxed)).chain(
        "decider", intimate=True
    )
    assert not registry.endpoints["jev"].zdr  # so with ZDR enforced, Jev never sees one


async def test_a_decision_falls_back_to_its_default_and_never_raises(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    no_keys = LlmRuntime(
        Router(load_registry(), _settings(), provider_builder(_settings())), sessions
    )
    missing = await no_keys.decide(TurnRoute, "Plan", default=TURN_ROUTE_DEFAULT, user_id=user)
    intimate = await no_keys.decide(
        TurnRoute, "Plan", default=TURN_ROUTE_DEFAULT, user_id=user, intimate=True
    )

    def broken(endpoint: Endpoint) -> Model:
        def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            del messages, info
            raise ModelAPIError(endpoint.model, "down")

        return FunctionModel(respond, model_name=endpoint.model)

    down = await LlmRuntime(Router(load_registry(), _settings(), broken), sessions).decide(
        TurnRoute, "Plan", default=TURN_ROUTE_DEFAULT, user_id=user
    )
    for decision in (missing, intimate, down):
        assert decision.answer == TURN_ROUTE_DEFAULT and not decision.decided
        assert decision.model is None


def test_the_registry_resolves_versioned_names_and_checks_trial_endpoints() -> None:
    registry = load_registry()
    found = registry.endpoint_for_model("jev-1.13.0")
    assert found is not None and found[0] == "jev"
    assert registry.endpoint_for_model("jev-1.13.0-evil") is None
    raw = registry.model_dump()
    raw["tiers"]["decider"]["trial"] = ["nope"]
    with pytest.raises(ValueError, match="unknown endpoints"):
        Registry.model_validate(raw)


@pytest.mark.parametrize(
    ("answer", "confidence", "threshold", "probability"),
    [
        (True, None, 0.5, 1.0),
        (False, None, 0.5, 0.0),
        (True, 0.6, 0.5, 0.8),
        (False, 0.6, 0.5, 0.2),
        (True, 0.0, 0.75, 0.75),
        (True, 0.2, 0.75, 0.8),
        (False, 1.0, 0.75, 0.0),
    ],
)
def test_yes_probability(
    answer: bool, confidence: float | None, threshold: float, probability: float
) -> None:
    assert yes_probability(answer, confidence, threshold) == pytest.approx(probability)
