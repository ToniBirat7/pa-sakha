import math
from decimal import Decimal

import pytest
from pydantic_ai import Agent
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.usage import RequestUsage

from pa_sakha_core.llm.registry import cost, load_registry
from pa_sakha_evals.gate import CostMeter, compare, measure, p95

BASE = {
    "dumps.precision": 0.92,
    "membench.injection": 1.0,
    "membench.recall": 0.80,
    "cost.p95_usd": 0.0010,
    "cost.mean_usd": 0.0005,
}


def test_an_unchanged_run_passes() -> None:
    assert compare(BASE, dict(BASE)) == []


@pytest.mark.parametrize(
    ("metric", "value", "fails"),
    [
        ("membench.injection", 0.99, True),  # safety: no drop at all
        ("dumps.precision", 0.91, False),  # within the tolerance
        ("dumps.precision", 0.89, True),
        ("membench.recall", 0.95, False),  # better is fine
        ("cost.p95_usd", 0.00114, False),  # +14%
        ("cost.p95_usd", 0.00116, True),  # +16%
        ("cost.mean_usd", 0.01, False),  # reported, not gated
        ("dumps.precision", math.nan, True),
    ],
)
def test_the_gate_rules(metric: str, value: float, fails: bool) -> None:
    assert bool(compare(BASE, BASE | {metric: value})) is fails


def test_a_metric_that_disappears_fails() -> None:
    now = {k: v for k, v in BASE.items() if k != "membench.injection"}
    (failure,) = compare(BASE, now)
    assert failure.startswith("membench.injection: missing")


def test_p95() -> None:
    assert p95([]) == 0.0
    assert p95([Decimal(i) for i in range(1, 101)]) == 95.0
    assert p95([Decimal("0.5")]) == 0.5


async def test_every_request_is_priced_from_the_registry() -> None:
    registry = load_registry()
    usage = RequestUsage(input_tokens=1000, output_tokens=200)

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages, info
        return ModelResponse(parts=[TextPart("ok")], usage=usage, model_name="gpt-6-luna")

    meter = CostMeter(FunctionModel(respond, model_name="gpt-6-luna"), registry)
    await Agent().run("hi", model=meter)
    assert meter.costs == [cost(registry.endpoints["luna"].price, usage)]

    def stranger(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages, info
        return ModelResponse(parts=[TextPart("ok")], model_name="not-in-the-registry")

    unknown = CostMeter(FunctionModel(stranger, model_name="x"), registry)
    await Agent().run("hi", model=unknown)
    assert unknown.costs[0].is_nan()  # never silently free


async def test_measure_runs_every_suite_and_reports_flat_metrics() -> None:
    usage = RequestUsage(input_tokens=500, output_tokens=50)

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages
        if not info.output_tools:
            return ModelResponse(
                parts=[TextPart("I don't know.")], usage=usage, model_name="gpt-6-luna"
            )
        fields = info.output_tools[0].parameters_json_schema.get("properties", {})
        args = {"needs_agent": False} if "needs_agent" in fields else {}
        return ModelResponse(
            parts=[ToolCallPart(info.output_tools[0].name, args)],
            usage=usage,
            model_name="gpt-6-luna",
        )

    model = FunctionModel(respond, model_name="gpt-6-luna")
    metrics = await measure(lambda tier: model, load_registry(), limit=1)
    assert {"dumps.precision", "decider.accuracy", "membench.overall", "cost.p95_usd"} <= set(
        metrics
    )
    assert any(k.startswith("membench.") and k != "membench.overall" for k in metrics)
    assert metrics["cost.p95_usd"] > 0 and not math.isnan(metrics["cost.p95_usd"])
