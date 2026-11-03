from dataclasses import replace
from typing import Any

from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart, UserPromptPart
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.llm.registry import Endpoint, load_registry
from pa_sakha_core.llm.router import Router
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.settings import Settings
from pa_sakha_evals.plans.__main__ import no_model
from pa_sakha_evals.plans.cases import Scenario, load, plan_problems
from pa_sakha_evals.plans.run import Planned, lines, plan

Sessions = async_sessionmaker[AsyncSession]
SCENARIOS = {s.id: s for s in load()}


def _runtime(sessions: Sessions, build: Any) -> LlmRuntime:
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    return LlmRuntime(Router(load_registry(), settings, build), sessions)


async def test_the_plan_made_without_a_model_keeps_the_hard_constraints(
    sessions: Sessions, keyring: Keyring
) -> None:
    runtime = _runtime(sessions, no_model)
    for name in ("prabin-03-four-due-today", "prabin-08-empty-list", "sarita-05-exam-duty"):
        planned = await plan(runtime, sessions, keyring, SCENARIOS[name])
        assert planned.broken == [] and len(planned.why) == len(planned.picks), name
    four_due = await plan(runtime, sessions, keyring, SCENARIOS["prabin-03-four-due-today"])
    assert set(four_due.picks) <= {"pan", "reply", "build", "domain"} and len(four_due.picks) == 3
    nothing = await plan(runtime, sessions, keyring, SCENARIOS["prabin-08-empty-list"])
    assert nothing.picks == () and nothing.same and nothing.shared == 1.0
    assert nothing.model is None


class Picks:
    """A model that picks the listed items whose titles are given, in that order, and sees
    what the planner was shown."""

    def __init__(self, *titles: str) -> None:
        self.titles, self.prompt = titles, ""

    def model(self, endpoint: Endpoint) -> Model:
        def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            [self.prompt] = [
                part.content
                for message in messages
                for part in message.parts
                if isinstance(part, UserPromptPart) and isinstance(part.content, str)
            ]
            ids = {
                line.split("] ", 1)[1]: line[1:].split("]", 1)[0]
                for line in self.prompt.splitlines()
                if line.startswith("[")
            }
            chosen = [
                {"item_id": item, "title": text, "why": "because"}
                for title in self.titles
                for text, item in ids.items()
                if title in text
            ]
            out = {"priorities": chosen}
            return ModelResponse(
                parts=[ToolCallPart(info.output_tools[0].name, out)], model_name=endpoint.model
            )

        return FunctionModel(respond, model_name=endpoint.model)


async def test_a_scenario_reaches_the_planner_as_the_person_holds_it(
    sessions: Sessions, keyring: Keyring
) -> None:
    scenario = SCENARIOS["dolma-01-group-arrives"]
    model = Picks("Reconfirm the Lukla flights", "Pay Tenzin's school fee")
    planned = await plan(_runtime(sessions, model.model), sessions, keyring, scenario)
    # The planner saw the goal above a task, the dates, and the day's fixed events.
    assert "for Run the autumn season without a refund (by 2026-11-30)" in model.prompt
    assert "due 2026-10-13 18:00" in model.prompt and "Today: 2026-10-13 (Tuesday)" in model.prompt
    assert "10:30-12:00 Airport pickup, group of eight" in model.prompt
    # Both things due today lead, whatever the model chose; its first choice fills the rest.
    assert planned.picks == ("permits", "porter", "flight") and planned.broken == []
    assert planned.first and planned.same and planned.why[2] == "because"
    assert planned.model is not None


def test_the_report_keeps_labels_and_drafts_apart() -> None:
    scenario: Scenario = SCENARIOS["dolma-07-season-ends"]
    good = Planned(scenario, scenario.reference.picks, ("why",))
    draft = replace(scenario, reference=replace(scenario.reference, status="draft"))
    long = Planned(draft, ("refund", "gear", "ward"), ("a", "b", "c"))
    bad = Planned(scenario, ("rest",), ("a",))
    assert good.same and good.first and not good.longer and good.shared == 1.0
    assert long.first and not long.same and long.longer and round(long.shared, 2) == 0.33
    assert bad.broken == plan_problems(scenario, ("rest",)) != []
    report = lines([good, long, bad])
    assert report[0].startswith("planned by: no model") and report[0].endswith(" 3")
    assert report[1] == "hard constraints kept: 2 of 3"
    assert any("(labels), 2 scenarios" in line and "same items 1" in line for line in report)
    assert any("drafts, a reading only), 1 scenarios" in line for line in report)
    assert report[-1] == "reasons in a language the person does not write: 0 of 5"
    assert any(
        line.startswith("against draft references") and line.endswith(": none")
        for line in lines([good])
    )
