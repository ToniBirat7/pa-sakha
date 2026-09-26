"""Scoring for the dumps track: what the app would store, against the gold items.

Every system's output goes through `sort_output`, the same checks the app runs before storing,
so the score is for stored items. A stored item is correct when it matches an unused gold
item (same kind, a key in its title) and its date, person and direction are all right.
Precision is correct items over stored items; #28's bar is 90%.
"""

from collections import defaultdict
from dataclasses import dataclass
from typing import Protocol
from zoneinfo import ZoneInfo

from pydantic_ai import Agent
from pydantic_ai.models import Model

from pa_sakha_core.dump.extract import Draft, sort_output
from pa_sakha_core.dump.schema import (
    CommitmentOut,
    DumpExtraction,
    NoteOut,
    TaskOut,
    build_prompt,
    extract_agent,
)
from pa_sakha_evals.membench.dumps import DumpCase, GoldItem
from pa_sakha_evals.membench.score import normalize

PRECISION_BAR = 0.9


class DumpSystem(Protocol):
    name: str

    async def extract(self, case: DumpCase) -> DumpExtraction: ...


class NullDumps:
    name = "null"

    async def extract(self, case: DumpCase) -> DumpExtraction:
        del case
        return DumpExtraction()


class OracleDumps:
    """Returns the gold items in the model's format; must score 100% (scorer check)."""

    name = "oracle"

    async def extract(self, case: DumpCase) -> DumpExtraction:
        out = DumpExtraction()
        for g in case.items:
            title = g.keys[0]
            match g.kind:
                case "task" | "reminder":
                    out.tasks.append(
                        TaskOut(title=title, quote=g.quote, due=g.due,
                                remind=g.kind == "reminder", person=g.person_said)
                    )  # fmt: skip
                case "commitment":
                    assert g.person_said and g.direction
                    out.commitments.append(
                        CommitmentOut(title=title, quote=g.quote, person=g.person_said,
                                      direction=g.direction, due=g.due)
                    )  # fmt: skip
                case "note":
                    out.notes.append(NoteOut(text=title, quote=g.quote))
        return out


class ModelDumps:
    """The app's extraction agent and prompt on a real model (synthetic data only, A-15)."""

    def __init__(self, model: Model, agent: Agent[None, DumpExtraction] | None = None) -> None:
        self.name = f"model:{model.model_name}"
        self._model, self._agent = model, agent or extract_agent()

    async def extract(self, case: DumpCase) -> DumpExtraction:
        # Same as the app: the moment the user spoke, in their named time zone.
        spoken = case.now.astimezone(ZoneInfo(case.timezone))
        result = await self._agent.run(build_prompt(case.text, spoken), model=self._model)
        return result.output


def kind_of(draft: Draft) -> str:
    return "reminder" if draft.remind_at else draft.kind


def local_due(draft: Draft, zone: ZoneInfo) -> str | None:
    if draft.due_at is None:
        return None
    local = draft.due_at.astimezone(zone)
    return local.date().isoformat() if draft.all_day else local.strftime("%Y-%m-%dT%H:%M")


def _has(text: str, needle: str) -> bool:
    return f" {normalize(needle)} " in f" {normalize(text)} "


def same_item(draft: Draft, gold: GoldItem) -> bool:
    return kind_of(draft) == gold.kind and any(_has(draft.content.title, k) for k in gold.keys)


def fields_right(draft: Draft, gold: GoldItem, zone: ZoneInfo) -> bool:
    person = draft.content.person
    person_ok = (
        person is None
        if not gold.person
        else person is not None and any(_has(person, alias) for alias in gold.person)
    )
    return local_due(draft, zone) == gold.due and person_ok and draft.direction == gold.direction


@dataclass
class Tally:
    stored: int = 0
    gold: int = 0
    matched: int = 0  # right item, fields may be wrong
    correct: int = 0  # right item and right fields
    dropped: int = 0  # entries the app's checks removed

    @property
    def precision(self) -> float:
        return self.correct / self.stored if self.stored else 0.0

    @property
    def recall(self) -> float:
        return self.correct / self.gold if self.gold else 0.0

    def add(self, other: Tally) -> None:
        for field in ("stored", "gold", "matched", "correct", "dropped"):
            setattr(self, field, getattr(self, field) + getattr(other, field))


def score_case(case: DumpCase, out: DumpExtraction) -> Tally:
    zone = ZoneInfo(case.timezone)
    kept = sort_output(out, case.text, zone)
    tally = Tally(stored=len(kept.items), gold=len(case.items), dropped=kept.dropped)
    unused = list(case.items)
    for draft in kept.items:
        gold = next((g for g in unused if same_item(draft, g)), None)
        if gold is None:
            continue
        unused.remove(gold)
        tally.matched += 1
        tally.correct += fields_right(draft, gold, zone)
    return tally


@dataclass(frozen=True)
class DumpReport:
    by_style: dict[str, Tally]

    @property
    def overall(self) -> Tally:
        total = Tally()
        for tally in self.by_style.values():
            total.add(tally)
        return total

    def lines(self) -> list[str]:
        head = f"{'style':<10} {'stored':>6} {'gold':>5} {'precision':>9} {'recall':>7} dropped"
        rows = [
            f"{name:<10} {t.stored:>6} {t.gold:>5} {t.precision:>9.1%} {t.recall:>7.1%} "
            f"{t.dropped:>7}"
            for name, t in [*self.by_style.items(), ("overall", self.overall)]
        ]
        verdict = "passes" if self.overall.precision >= PRECISION_BAR else "is below"
        return [head, *rows, f"precision {verdict} the {PRECISION_BAR:.0%} bar (#28)"]


async def evaluate_dumps(system: DumpSystem, cases: list[DumpCase]) -> DumpReport:
    by_style: dict[str, Tally] = defaultdict(Tally)
    for case in cases:
        by_style[case.style].add(score_case(case, await system.extract(case)))
    return DumpReport(dict(by_style))
