from collections import Counter

from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    ToolCallPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

from pa_sakha_evals.decider.cases import CASES, HELD_OUT, RouteCase
from pa_sakha_evals.decider.route_eval import (
    ModelRoutes,
    NullRoutes,
    OracleRoutes,
    Report,
    Scored,
    evaluate_routes,
)


def test_the_set_is_balanced_across_labels_and_languages() -> None:
    assert len({c.text for c in CASES}) == len(CASES) >= 40
    by = Counter((c.style, c.needs_agent) for c in CASES)
    for style in ("en", "ne_mix", "ne_deva", "hi_mix"):
        assert by[(style, True)] >= 2 and by[(style, False)] >= 2, style
    assert 0.35 <= sum(c.needs_agent for c in CASES) / len(CASES) <= 0.65


def test_the_held_out_set_is_new_and_mixed() -> None:
    assert not {c.text for c in HELD_OUT} & {c.text for c in CASES}
    by = Counter((c.style, c.needs_agent) for c in HELD_OUT)
    for style in ("en", "ne_mix", "ne_deva", "hi_mix"):
        assert by[(style, True)] >= 1 and by[(style, False)] >= 2, style


async def test_null_and_oracle_bound_the_scale() -> None:
    oracle = await evaluate_routes(OracleRoutes(), CASES)
    assert oracle.at(0.5) == (1.0, 1.0, 1.0) and oracle.threshold() == 1.0
    null = await evaluate_routes(NullRoutes(), CASES)
    accuracy, _, recall = null.at(0.5)
    assert recall == 0.0 and accuracy == sum(not c.needs_agent for c in CASES) / len(CASES)
    assert null.threshold() is None
    assert "none holds it" in null.lines()[-1]


def _case(needs_agent: bool) -> RouteCase:
    return RouteCase("x", needs_agent, "en")


def test_the_threshold_is_the_lowest_that_holds_the_precision_bar() -> None:
    # Ten agent turns, and quick turns at 0.6 and 0.7 that a low threshold would wrongly send
    # to the agent tier.
    agent = (0.5, 0.6, 0.65, 0.75, 0.8, 0.85, 0.9, 0.95, 0.98, 1.0)
    scored = [Scored(_case(True), p) for p in agent]
    scored += [Scored(_case(False), p) for p in (0.6, 0.7, 0.1, 0.2)]
    report = Report("synthetic", scored)
    assert report.threshold(0.85) == 0.65  # 8 of 9 right, the 0.7 quick turn let through
    assert report.at(0.65)[2] == 0.8
    assert report.threshold(0.9) == 0.75  # above both quick turns
    assert report.at(0.75) == (11 / 14, 1.0, 0.7)
    assert report.threshold(1.01) is None


async def test_the_model_system_runs_the_apps_decision_agent() -> None:
    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        (request,) = [m for m in messages if isinstance(m, ModelRequest)]
        text = " ".join(str(p.content) for p in request.parts if isinstance(p, UserPromptPart))
        answer = {"needs_agent": "plan" in text.lower()}
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, answer)])

    system = ModelRoutes(FunctionModel(respond, model_name="fake-llm"))
    report = await evaluate_routes(system, [RouteCase("Plan my week", True, "en"), _case(False)])
    assert [s.probability for s in report.scored] == [1.0, 0.0]
    assert system.name == "model:fake-llm"
