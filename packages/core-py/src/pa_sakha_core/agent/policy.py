"""The deterministic policy engine (ADR 0010): no model decides whether a tool may act.

Every tool declares a tier and the sinks its effects reach. A call is allowed, held for the
user's approval, or denied, from facts only: the session's tool set (least privilege), the
tier, whether any argument came from untrusted content (taint), crisis mode, and a per-turn
budget of side effects.
"""

import hashlib
import json
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from functools import cache
from typing import Any, Literal

from pydantic import BaseModel

Tier = Literal["read", "ask", "write_own", "suggest", "sensitive"]
# Where a tool's effect lands. Anything but "none" and "user_data" leaves the user's account.
Sink = Literal["none", "user_data", "email", "calendar", "message", "payment", "public"]
EXTERNAL_SINKS: frozenset[str] = frozenset({"email", "calendar", "message", "payment", "public"})
Verdict = Literal["allow", "approve", "deny"]
Provenance = Literal["user", "untrusted"]
MAX_SIDE_EFFECTS_PER_TURN = 5


@dataclass(frozen=True)
class Tool[ArgsT: BaseModel]:
    """A first-party tool. `sensitive` means per-action approval: any send, share, purchase,
    delete, or first contact with a new person. `suggest` is a write of Sakha's own idea, such
    as a step toward a goal: it waits for the person too (ADR 0024). `ask` puts a question to
    the person and changes nothing of theirs (ADR 0028)."""

    name: str
    description: str
    tier: Tier
    sinks: frozenset[Sink]
    args: type[ArgsT]
    run: Callable[[ArgsT], Awaitable[str]] = field(compare=False)
    # True when what the tool returns can carry someone else's words (a calendar invite's
    # title); running it taints the rest of the turn, so later actions need approval.
    untrusted_output: bool = False
    # Why this call cannot work, if it cannot; asked before the call runs or waits, since a
    # card that fails once approved helps nobody.
    check: Callable[[ArgsT], Awaitable[str | None]] | None = field(default=None, compare=False)
    # Why this one call waits for the person although its tier would let it run: a confirm of
    # a health, money or highly sensitive fact, whose sensitivity only the sealed fact knows
    # (A-64). The reason is said on the card.
    hold: Callable[[ArgsT], Awaitable[str | None]] | None = field(default=None, compare=False)

    @property
    def schema_hash(self) -> str:
        """Pinned in tests: a changed schema is a reviewed change, never a silent one."""
        schema = _schema(self.args)
        blob = f"{self.name}|{self.tier}|{sorted(self.sinks)}|{schema}"
        if self.untrusted_output:
            blob += "|untrusted-output"
        return hashlib.sha256(blob.encode()).hexdigest()[:16]


@cache
def _schema(args: type[BaseModel]) -> str:
    # Once a type: every chat turn names its prompt by each tool's hash.
    return json.dumps(args.model_json_schema(), sort_keys=True)


@dataclass(frozen=True)
class Call:
    tool: str
    args: Mapping[str, Any]
    # Per argument: "user" if it came from the user's request or trusted memory, "untrusted" if
    # from a quarantined read. Missing arguments count as untrusted (fail closed).
    provenance: Mapping[str, Provenance]


@dataclass(frozen=True)
class Session:
    """What this turn may do. A summarizing session gets read tools only (least privilege)."""

    tools: frozenset[str]
    crisis: bool = False
    tainted: bool = False  # untrusted content entered the planner's context this turn
    side_effects: int = 0  # already executed or queued this turn


@dataclass(frozen=True)
class Decision:
    verdict: Verdict
    reason: str
    tainted: bool = False


def is_tainted(call: Call, session: Session) -> bool:
    return session.tainted or any(call.provenance.get(k) != "user" for k in call.args)


def decide(call: Call, tools: Mapping[str, Tool[Any]], session: Session) -> Decision:
    tool = tools.get(call.tool)
    if tool is None or call.tool not in session.tools:
        return Decision("deny", "tool not available in this session")
    tainted = is_tainted(call, session)
    if tool.tier == "read" and tool.sinks & EXTERNAL_SINKS:
        # A read whose words leave the account (a web search): after someone else's words its
        # query could carry them, or the person's, out, so it is never made then.
        if tainted:
            return Decision("deny", "no search after content you did not write", tainted)
        if session.crisis:
            return Decision("deny", "crisis mode: actions are paused", tainted)
        return Decision("allow", "a search: only its words leave your account", tainted)
    if tool.tier == "read":
        return Decision("allow", "read-only", tainted)
    if session.crisis:
        return Decision("deny", "crisis mode: actions are paused", tainted)
    if tool.tier == "ask":  # a question changes nothing of the person's; they decide by answering
        return Decision("allow", "a question to you", tainted)
    if session.side_effects >= MAX_SIDE_EFFECTS_PER_TURN:
        return Decision("deny", "too many actions in one turn", tainted)
    if tool.tier == "sensitive":
        return Decision(
            "approve", "sends, shares, deletes and payments need your approval", tainted
        )
    if tool.tier == "suggest":
        return Decision("approve", "Sakha's own suggestion: it is added when you approve", tainted)
    if tainted:
        return Decision("approve", "details came from content you did not write", tainted)
    if tool.sinks & EXTERNAL_SINKS:  # a mis-declared tool: leaving the account is never own-data
        return Decision("approve", "leaves your account", tainted)
    return Decision("allow", "reversible change to your own data", tainted)
