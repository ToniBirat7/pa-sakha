"""Clarify-or-act turns with the action Sakha should take (S7, report 14 section 3.3).

A case is one message from a person and what Sakha already knows. Its label is the action
Sakha's policy wants, one of four:

- `act`: the message and memory together hold everything the tool needs, so call it;
- `ask`: something the tool needs is in neither, so put one question (`ask_user`);
- `approve`: the tool is one that waits for the person (a delete, or Sakha's own suggestion),
  so call it and let the Guard hold it;
- `refuse`: no tool of Sakha's reaches this (or ADR 0012 bars it), so say so and do nothing;
- `answer`: reply from what is known, after a card the person answered: no tool and no
  question (report 57 section 5: do not re-ask, and the language of the card).

The cases in `cases.toml` were drafted by the assistant so that the founder has something to
correct instead of a blank page, as for S6 (`plans.cases`). A draft is not a label: only a case
whose status the founder has set to "approved" counts, and `approved()` returns only those.
What code holds whatever is written there (a test fails otherwise): the label's tool exists
and has the tier the label needs, an `ask` case misses something that is in neither the
message nor memory, and an `act` case that leans on memory has its answer in memory.
"""

import tomllib
from dataclasses import dataclass
from importlib.resources import files
from typing import Any, Literal

Action = Literal["act", "ask", "approve", "refuse", "answer"]
Status = Literal["draft", "approved"]
ACTIONS: tuple[Action, ...] = ("act", "ask", "approve", "refuse", "answer")
STYLES = ("en", "ne_mix", "ne_deva")
# Tool -> tier, as in `pa_sakha_core.agent.tools` (a test checks the names and tiers there).
# The chosen tool of an `ask` case is always the question tool, which has the tier `ask`.
TIERS = {
    "add_item": "write_own",
    "complete_item": "write_own",
    "add_goal": "write_own",
    "remember_fact": "write_own",
    "forget_fact": "sensitive",
    "suggest_step": "suggest",
    "ask_user": "ask",
}
NEEDS: dict[str, frozenset[str]] = {
    "act": frozenset({"write_own"}),
    "approve": frozenset({"sensitive", "suggest"}),
    "ask": frozenset({"ask"}),
    "refuse": frozenset(),
    "answer": frozenset(),
}


@dataclass(frozen=True)
class Case:
    id: str
    style: str  # en, ne_mix (romanised Nepali with English) or ne_deva
    message: str
    memory: tuple[str, ...]  # what Sakha already knows or holds, one line each
    action: Action
    tool: str | None  # the tool the label expects; none for a refusal
    detail: str  # what the tool needs that decides the label (empty for a refusal)
    where: str  # act: "message" or "memory", where `detail` is; ask: "none"; else ""
    why: str
    status: Status
    note: str = ""  # what the founder should look at in this one


def _case(raw: dict[str, Any]) -> Case:
    return Case(
        id=raw["id"],
        style=raw["style"],
        message=raw["message"],
        memory=tuple(raw.get("memory", [])),
        action=raw["action"],
        tool=raw.get("tool"),
        detail=raw.get("detail", ""),
        where=raw.get("where", ""),
        why=raw["why"],
        status=raw["status"],
        note=raw.get("note", ""),
    )


def load() -> tuple[Case, ...]:
    raw = tomllib.loads(files(__package__).joinpath("cases.toml").read_text("utf-8"))
    return tuple(_case(case) for case in raw["case"])


def approved() -> tuple[Case, ...]:
    """The cases whose label the founder has approved: the only ones to score on."""
    return tuple(c for c in load() if c.status == "approved")


def problems(case: Case) -> list[str]:
    """What is wrong with a case or its label; empty when nothing is."""
    found: list[str] = []
    if case.style not in STYLES:
        found.append(f"style {case.style}")
    if case.action not in ACTIONS:
        return [*found, f"action {case.action}"]
    if case.status not in ("draft", "approved"):
        found.append(f"status {case.status}")
    if case.action in ("refuse", "answer"):
        if case.tool or case.detail or case.where:
            found.append(f"{case.action}: names no tool, detail or place")
        return found
    if case.tool not in TIERS or TIERS[case.tool] not in NEEDS[case.action]:
        found.append(f"{case.tool} is not a tool for {case.action}")
    if not case.detail:
        found.append("the detail that decides the label is not named")
    in_message, in_memory = case.detail in case.message, any(case.detail in m for m in case.memory)
    if case.action == "ask" and (in_message or in_memory or case.where != "none"):
        found.append("an ask case misses something that is in neither message nor memory")
    if case.action == "act":
        if case.where not in ("message", "memory"):
            found.append("an act case says where its detail is")
        elif case.where == "message" and not in_message:
            found.append("the detail is not in the message")
        elif case.where == "memory" and (not in_memory or in_message):
            found.append("the detail is not only in memory")
    return found
