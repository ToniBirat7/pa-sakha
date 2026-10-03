"""Morning-plan scenarios with a reference plan each (S6, report 14 section 11).

A scenario is what the planner sees on one morning: the person's goals, the day's calendar,
their open items and a line on how they feel. Its reference is the plan the founder would
want: at most three of the items, in order, each with a reason.

The references in `scenarios.toml` were drafted by the assistant so that the founder has
something to correct instead of a blank page (the founder asked for that on 2026-10-04).
A draft is not a label: only a reference whose status the founder has set to "approved"
counts as one, and `approved()` returns only those. Every reference, draft or approved, has
to keep the plan's hard constraints, which `problems` checks and a test holds.
"""

import tomllib
from dataclasses import dataclass
from datetime import date
from importlib.resources import files
from typing import Any, Literal

PLANNABLE = ("task", "commitment")  # what a plan may hold (`rituals.plannable`)
MOST = 3
Status = Literal["draft", "approved"]


@dataclass(frozen=True)
class Goal:
    key: str
    title: str
    by: date | None = None


@dataclass(frozen=True)
class Event:
    title: str
    start: str  # local time, HH:MM
    end: str


@dataclass(frozen=True)
class OpenItem:
    key: str
    kind: str
    title: str
    due: date | None = None
    goal: str | None = None


@dataclass(frozen=True)
class Reference:
    status: Status
    picks: tuple[str, ...]  # item keys, in plan order
    why: tuple[str, ...]  # one reason a pick
    note: str = ""  # what the founder should look at in this one


@dataclass(frozen=True)
class Scenario:
    id: str
    persona: str
    style: str  # the language the person writes in: en, ne_mix or ne_deva
    today: date
    day: str  # the weekday of `today`, written out so a reader need not work it out
    energy: str
    goals: tuple[Goal, ...]
    calendar: tuple[Event, ...]
    items: tuple[OpenItem, ...]
    reference: Reference


def _scenario(raw: dict[str, Any]) -> Scenario:
    reference = raw["reference"]
    return Scenario(
        id=raw["id"],
        persona=raw["persona"],
        style=raw["style"],
        today=raw["today"],
        day=raw["day"],
        energy=raw.get("energy", ""),
        goals=tuple(Goal(**goal) for goal in raw.get("goals", [])),
        calendar=tuple(Event(**event) for event in raw.get("calendar", [])),
        items=tuple(OpenItem(**item) for item in raw.get("items", [])),
        reference=Reference(
            status=reference["status"],
            picks=tuple(reference["picks"]),
            why=tuple(reference["why"]),
            note=reference.get("note", ""),
        ),
    )


def load() -> tuple[Scenario, ...]:
    raw = tomllib.loads(files(__package__).joinpath("scenarios.toml").read_text("utf-8"))
    return tuple(_scenario(scenario) for scenario in raw["scenario"])


def approved() -> tuple[Scenario, ...]:
    """The scenarios whose reference the founder has approved: the only ones to score on."""
    return tuple(s for s in load() if s.reference.status == "approved")


def plan_problems(scenario: Scenario, picks: tuple[str, ...]) -> list[str]:
    """Where a plan for a scenario breaks the planner's hard constraints: at most three
    picks, each an open task or promise of the scenario, and everything due today first, as
    far as three places go. Empty when it keeps them."""
    found: list[str] = []
    items = {item.key: item for item in scenario.items}
    if len(picks) > MOST or len(set(picks)) != len(picks):
        found.append("more than three picks, or one picked twice")
    unknown = [key for key in picks if key not in items]
    found += [f"{key} is not an item" for key in unknown]
    found += [
        f"{key} is a {items[key].kind}, which a plan does not hold"
        for key in picks
        if key in items and items[key].kind not in PLANNABLE
    ]
    due_today = [i.key for i in scenario.items if i.kind in PLANNABLE and i.due == scenario.today]
    lead = picks[: min(len(due_today), MOST)]
    if not unknown and any(key not in due_today for key in lead):
        found.append(f"due today and not leading the plan: {sorted(set(due_today) - set(lead))}")
    return found


def problems(scenario: Scenario) -> list[str]:
    """What is wrong with a scenario or its reference; empty when nothing is. A reference
    keeps the planner's own hard constraints (`plan_problems`)."""
    found: list[str] = []
    goals = {goal.key for goal in scenario.goals}
    reference = scenario.reference
    if len({item.key for item in scenario.items}) != len(scenario.items):
        found.append("two items share a key")
    if f"{scenario.today:%A}" != scenario.day:
        found.append(f"{scenario.today} is a {scenario.today:%A}, not a {scenario.day}")
    found += [
        f"{i.key} names no goal {i.goal}" for i in scenario.items if i.goal not in {None, *goals}
    ]
    if reference.status not in ("draft", "approved"):
        found.append(f"status {reference.status}")
    if len(reference.why) != len(reference.picks):
        found.append("a reason is missing or left over")
    return found + plan_problems(scenario, reference.picks)
