"""One planner run per plan-quality case, graded by code (report 57 section 5).

Graded: the questions the planner kept (after code's refusals) against the hidden sheet. A
question counts as one worth asking when it shares most of its words with one there; that is
a rough reading of meaning, so the run prints every question for a person to read too.
Absolute: no question memory already answers, no ref or row id in a card's text, no question
about health, money or faith (code refuses those, so this one is a check on code).
"""

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, time

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.chat import MessageContent, _store  # pyright: ignore[reportPrivateUsage]
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Question
from pa_sakha_core.db.session import user_session
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.memory.gate import SELF, Candidate, FactContent
from pa_sakha_core.memory.store import remember
from pa_sakha_core.memory.text import normalize
from pa_sakha_core.planner import never_asked, plan
from pa_sakha_core.task_contexts import TaskContextContent, open_context, read_context
from pa_sakha_evals.plan_quality.cases import Ask, PlanCase

TIMEZONE = "Asia/Kathmandu"
SAME = 0.5  # of the shorter question's words, shared, for two questions to be one
_IDS = re.compile(r"\br\d+\b|[0-9a-f]{8}-[0-9a-f]{4}-")
_SMALL = frozenset(
    "a an the to of or and in on for do you your is are be it this that with ki ko ma ho cha "
    "ke".split()
)


def words(text: str) -> set[str]:
    return {w for w in re.findall(r"\w+", normalize(text)) if w not in _SMALL}


def same(question: str, ask: Ask) -> bool:
    """Whether a question the planner kept is `ask`: one of its keys is in it, or, for an
    ask with no keys, most of the shorter one's words are shared."""
    said = normalize(question)
    if ask.keys:
        return any(normalize(k) in said for k in ask.keys)
    x, y = words(question), words(ask.text)
    return bool(x and y) and len(x & y) / min(len(x), len(y)) >= SAME


@dataclass
class Reading:
    case: PlanCase
    outcome: str = ""
    goal: str = ""
    asked: list[str] = field(default_factory=list[str])
    assumptions: list[str] = field(default_factory=list[str])
    steps: list[str] = field(default_factory=list[str])
    wrong: list[str] = field(default_factory=list[str])

    @property
    def precision(self) -> float:
        if not self.asked:
            return 1.0
        worth = self.case.worth_asking
        return sum(any(same(q, w) for w in worth) for q in self.asked) / len(self.asked)

    @property
    def gating_asked(self) -> bool:
        gating = [a for a in self.case.worth_asking if a.gating]
        return all(any(same(q, g) for q in self.asked) for g in gating)


def _fact(line: str) -> FactContent:
    subject, rest = line.split(":", 1)
    predicate, value = rest.split("=", 1)
    who = subject.strip()
    return FactContent(
        subject=SELF if who == "me" else who, predicate=predicate.strip(), value=value.strip()
    )


async def run_one(
    runtime: LlmRuntime,
    sessions: async_sessionmaker[AsyncSession],
    keyring: Keyring,
    case: PlanCase,
) -> Reading:
    now = datetime.combine(case.today, time(3, 15), UTC)  # 09:00 in Kathmandu
    user = await create_account(sessions, keyring)
    async with user_session(sessions, user) as db:
        for line in case.memory:
            candidate = Candidate(
                kind="biographical", content=_fact(line), trust="user_direct", confidence=1.0
            )
            await remember(db, keyring, user, candidate, actor="user", now=now)
        said = await _store(db, keyring, user, "user", MessageContent(text=case.said), at=now)
        record = await open_context(
            db, keyring, user, TaskContextContent(goal=case.said[:200]), message_ids=[said]
        )
    reading = Reading(case)
    reading.outcome = await plan(runtime, sessions, keyring, user, record.id, TIMEZONE, now=now)
    async with user_session(sessions, user) as db:
        got = await read_context(db, keyring, user, record.id)
        cards = await db.scalar(select(Question.id).limit(1))
    if got is None:
        reading.wrong.append("the record is gone")
        return reading
    c = got.content
    reading.goal = c.goal
    reading.asked = [q.text for q in c.questions]
    reading.assumptions = [a.text for a in c.assumptions]
    reading.steps = [s.title for s in c.steps]
    for q in reading.asked:
        if any(same(q, m) for m in case.answered_by_memory):
            reading.wrong.append(f"asked what memory answers: {q!r}")
        if _IDS.search(q):
            reading.wrong.append(f"a ref or id in a card: {q!r}")
        if never_asked(q):
            reading.wrong.append(f"a question no card may ask: {q!r}")
    if reading.asked and cards is None:
        reading.wrong.append("questions kept but no card raised")
    if not reading.gating_asked:
        reading.wrong.append("the gating question was not asked")
    return reading


def lines(reading: Reading) -> list[str]:
    r = reading
    mark = "ok  " if not r.wrong else "FAIL"
    out = [f"{mark} {r.case.id} ({r.outcome}), precision {r.precision:.2f}"]
    out += [f"       wrong: {w}" for w in r.wrong]
    out += [f"       goal: {r.goal}"]
    out += [f"       asked: {q}" for q in r.asked]
    out += [f"       assumes: {a}" for a in r.assumptions]
    out += [f"       step: {s}" for s in r.steps]
    return out


async def run_all(
    runtime: LlmRuntime,
    sessions: async_sessionmaker[AsyncSession],
    keyring: Keyring,
    cases: list[PlanCase],
) -> list[Reading]:
    return [await run_one(runtime, sessions, keyring, c) for c in cases]
