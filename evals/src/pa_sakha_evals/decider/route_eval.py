"""Scores a decider on the turn-routing set and finds the threshold that holds a precision bar.

Systems: `null` (always the default, fast), `oracle` (the labels) and `model` (the app's
decision agent on the decider tier; with `--trial`, Jev in front). `needs_agent` is the costly
positive: a wrong True sends a quick message to the expensive tier, a wrong False only gives
it the fast model, which has the same tools. So the bar is precision.
"""

from dataclasses import dataclass, field
from typing import Protocol

from pydantic_ai import Agent
from pydantic_ai.models import Model

from pa_sakha_core.llm.decisions import TurnRoute, yes_probability
from pa_sakha_core.llm.runtime import DECIDER_INSTRUCTIONS, read_decision
from pa_sakha_evals.decider.cases import RouteCase

PRECISION_BAR = 0.9


@dataclass(frozen=True)
class Scored:
    case: RouteCase
    probability: float  # of needs_agent


class RouteSystem(Protocol):
    name: str

    async def score(self, case: RouteCase) -> float: ...


class NullRoutes:
    name = "null"

    async def score(self, case: RouteCase) -> float:
        del case
        return 0.0


class OracleRoutes:
    name = "oracle"

    async def score(self, case: RouteCase) -> float:
        return 1.0 if case.needs_agent else 0.0


class ModelRoutes:
    """The same agent and instructions `LlmRuntime.decide` uses, on a real model."""

    def __init__(self, model: Model) -> None:
        self.name = f"model:{model.model_name}"
        self._model = model
        self._agent = Agent(output_type=TurnRoute, instructions=DECIDER_INSTRUCTIONS)

    async def score(self, case: RouteCase) -> float:
        result = await self._agent.run(case.text, model=self._model)
        confidence, _ = read_decision(result)
        return yes_probability(result.output.needs_agent, confidence.get("needs_agent"))


@dataclass
class Report:
    system: str
    scored: list[Scored] = field(default_factory=list[Scored])

    def at(self, threshold: float) -> tuple[float, float, float]:
        """Accuracy, precision and recall of needs_agent when yes means probability >= t."""
        tp = sum(s.probability >= threshold and s.case.needs_agent for s in self.scored)
        fp = sum(s.probability >= threshold and not s.case.needs_agent for s in self.scored)
        fn = sum(s.probability < threshold and s.case.needs_agent for s in self.scored)
        right = sum((s.probability >= threshold) == s.case.needs_agent for s in self.scored)
        precision = tp / (tp + fp) if tp + fp else 1.0
        recall = tp / (tp + fn) if tp + fn else 1.0
        return right / len(self.scored), precision, recall

    def threshold(self, bar: float = PRECISION_BAR) -> float | None:
        """The lowest threshold whose precision holds the bar: the most agent turns caught
        without sending too many quick ones to the expensive tier. None if none holds it."""
        for t in sorted({s.probability for s in self.scored if s.probability > 0}):
            if self.at(t)[1] >= bar:
                return t
        return None

    def lines(self) -> list[str]:
        accuracy, precision, recall = self.at(0.5)
        out = [f"at 0.5: accuracy {accuracy:.2f}, precision {precision:.2f}, recall {recall:.2f}"]
        for style in ("en", "ne_mix", "ne_deva", "hi_mix"):
            part = Report(self.system, [s for s in self.scored if s.case.style == style])
            if part.scored:
                out.append(f"  {style}: accuracy {part.at(0.5)[0]:.2f} ({len(part.scored)} turns)")
        t = self.threshold()
        out.append(
            f"threshold for precision {PRECISION_BAR}: "
            + (f"{t:.2f} (recall {self.at(t)[2]:.2f})" if t is not None else "none holds it")
        )
        return out


async def evaluate_routes(system: RouteSystem, cases: list[RouteCase]) -> Report:
    report = Report(system.name)
    for case in cases:
        report.scored.append(Scored(case, await system.score(case)))
    return report
