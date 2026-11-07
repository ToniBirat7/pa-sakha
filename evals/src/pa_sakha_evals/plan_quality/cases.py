"""The planner's plan-quality references (report 57 section 5, step 3.7): ten tasks from the
persona sheets, each with the hidden sheet a careful planner is graded against. Drafts until
the founder approves them; only approved cases are scored."""

import tomllib
from dataclasses import dataclass
from datetime import date
from importlib.resources import files
from typing import Any, Literal

Style = Literal["en", "ne_mix", "ne_deva"]
Status = Literal["draft", "approved"]


@dataclass(frozen=True)
class Ask:
    text: str
    gating: bool = False
    keys: tuple[str, ...] = ()  # any of them in a question means it is this one


@dataclass(frozen=True)
class PlanCase:
    id: str
    persona: str
    style: Style
    status: Status
    today: date
    said: str
    memory: tuple[str, ...]  # "subject: predicate = value", the person's own confirmed facts
    assumptions: tuple[str, ...]
    worth_asking: tuple[Ask, ...]
    answered_by_memory: tuple[Ask, ...]
    never_ask: tuple[str, ...]


def _ask(raw: dict[str, Any]) -> Ask:
    return Ask(raw["text"], raw.get("gating", False), tuple(raw.get("keys", ())))


def _case(raw: dict[str, Any]) -> PlanCase:
    return PlanCase(
        id=raw["id"], persona=raw["persona"], style=raw["style"], status=raw["status"],
        today=raw["today"], said=raw["said"], memory=tuple(raw["memory"]),
        assumptions=tuple(raw["assumptions"]),
        worth_asking=tuple(_ask(a) for a in raw["worth_asking"]),
        answered_by_memory=tuple(_ask(a) for a in raw["answered_by_memory"]),
        never_ask=tuple(raw["never_ask"]),
    )  # fmt: skip


def load(*, drafts: bool = False) -> list[PlanCase]:
    """The approved cases, or every case with `drafts`."""
    text = files("pa_sakha_evals.plan_quality").joinpath("cases.toml").read_text()
    cases = [_case(c) for c in tomllib.loads(text)["case"]]
    return [c for c in cases if drafts or c.status == "approved"]
