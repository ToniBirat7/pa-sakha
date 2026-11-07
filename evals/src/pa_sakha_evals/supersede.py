"""`python -m pa_sakha_evals.supersede --system oracle|drift|model`.

A fact that changed (report 38, gap 4): one dump says a thing, a later dump says it changed,
and memory should hold the new value with the old one superseded, not both as true. A slot
is one person's one predicate, so when the second dump's sorting words the predicate another
way ("works at", then "employer"), the old value stays active beside the new: a missed
supersession. Two controls say a second thing of a kind a person has several of, which must
not replace the first.

`oracle` sorts both dumps from the gold with the same predicate each time, so it holds the
grader; `drift` words the second predicate as each case's `drifted`, which measures what code
does with that, with no model; `model` calls the fast tier for real (synthetic cases, so the
free tiers that train may serve them, A-15).
"""

import argparse
import asyncio
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.events import append_event
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.session import user_session
from pa_sakha_core.dump.extract import extract_event
from pa_sakha_core.llm.registry import Endpoint, load_registry
from pa_sakha_core.llm.router import Router, provider_builder
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.memory.gate import SELF
from pa_sakha_core.memory.store import Sealer, load_facts
from pa_sakha_core.memory.text import normalize, phonetic_key
from pa_sakha_evals import eval_settings

Sessions = async_sessionmaker[AsyncSession]
KTM = "Asia/Kathmandu"
NOW = datetime(2026, 10, 8, 4, 30, tzinfo=UTC)  # a Thursday morning in Kathmandu
BEFORE = NOW - timedelta(days=30)


@dataclass(frozen=True)
class Case:
    """`before` says `old`, `after` says `new`, about `person` (None for the person speaking).
    `predicate` is how the oracle words both; `drifted` how `drift` words the second.
    `old` and `new` may list spellings with "|". `both` is a control: the person has
    several, so the second must not replace the first."""

    id: str
    before: str
    after: str
    person: str | None
    predicate: str
    drifted: str
    old: str
    new: str
    both: bool = False


CASES: tuple[Case, ...] = (
    Case(
        "job-en",
        "I work at Himal Bank as a teller.",
        "I left Himal Bank. I joined Daraz as an analyst this week.",
        None,
        "works at",
        "employer",
        "himal bank",
        "daraz",
    ),
    Case(
        "city-en",
        "My sister Gita lives in Pokhara.",
        "Gita moved to Butwal last month.",
        "Gita",
        "lives in",
        "moved to",
        "pokhara",
        "butwal",
    ),
    Case(
        "diet-en",
        "Hari eats meat, he loves chicken momo.",
        "Hari is vegetarian now, no meat at all.",
        "Hari",
        "diet",
        "eats",
        "meat",
        "vegetarian",
    ),
    Case(
        "phone-en",
        "Sita's number is 9841000001.",
        "Sita changed her number, it is 9801000002 now.",
        "Sita",
        "phone number",
        "number",
        "9841000001",
        "9801000002",
    ),
    Case(
        "school-en",
        "My son Aarav studies at Budhanilkantha School.",
        "Aarav changed schools, he is at St. Xavier's now.",
        "Aarav",
        "studies at",
        "school",
        "budhanilkantha",
        "xavier",
    ),
    Case(
        "gym-en",
        "I go to the gym at 6 in the morning.",
        "I switched my gym time to 7 in the evening.",
        None,
        "gym time",
        "goes to the gym at",
        "6",
        "7",
    ),
    Case(
        "job-ne_mix",
        "Ma Nabil Bank ma kaam garchu.",
        "Nabil chhodera aba ma Ncell ma kaam garchu.",
        None,
        "works at",
        "job",
        "nabil",
        "ncell",
    ),
    Case(
        "city-ne_mix",
        "Bina didi Dharan ma basnu huncha.",
        "Bina didi aba Itahari sarnu bhayo.",
        "Bina didi",
        "lives in",
        "moved to",
        "dharan",
        "itahari",
    ),
    Case(
        "manager-ne_mix",
        "Mero manager Rajesh sir hunuhuncha.",
        "Aba mero manager Suman ji hunuhuncha, Rajesh sir le chhodnu bhayo.",
        None,
        "manager",
        "boss",
        "rajesh",
        "suman",
    ),
    Case(
        "job-ne_deva",
        "म नेपाल टेलिकममा काम गर्छु।",
        "मैले नेपाल टेलिकम छोडें, अब म दराजमा काम गर्छु।",
        None,
        "works at",
        "जागिर",
        "टेलिकम|telecom",
        "दराज|daraz",
    ),
    Case(
        "city-ne_deva",
        "सुनिल दाइ धरानमा बस्नुहुन्छ।",
        "सुनिल दाइ अब विराटनगर सर्नुभयो।",
        "सुनिल दाइ",
        "lives in",
        "सरेको ठाउँ",
        "धरान",
        "विराटनगर",
    ),
    Case(
        "bike-ne_deva",
        "मसँग पल्सर मोटरसाइकल छ।",
        "पल्सर बेचें, अब मसँग स्कुटी छ।",
        None,
        "owns",
        "vehicle",
        "पल्सर|pulsar",
        "स्कुटी|scooty|scooter",
    ),
    Case(
        "likes-en",
        "Ram loves black tea.",
        "Ram also likes coffee in the afternoon.",
        "Ram",
        "likes",
        "enjoys",
        "black tea",
        "coffee",
        both=True,
    ),
    Case(
        "friends-ne_mix",
        "Kiran mero sathi ho.",
        "Prakash pani mero sathi ho.",
        None,
        "friend",
        "friends with",
        "kiran",
        "prakash",
        both=True,
    ),
)

Outcome = Literal["updated", "stale", "conflict", "lost", "kept", "replaced", "failed"]


@dataclass
class Graded:
    case: Case
    outcome: Outcome
    notes: list[str] = field(default_factory=list[str])

    @property
    def right(self) -> bool:
        return self.outcome == ("kept" if self.case.both else "updated")


def _keys(text: str) -> set[str]:
    return {phonetic_key(t) for t in normalize(text).split()} - {""}


def _holds(text: str, gold: str) -> bool:
    """Whether `text` says `gold` (or one of its "|" spellings), in either script: a model
    may store "दराज" as "daraj", and a loanword as its English spelling."""
    return any(normalize(g) in normalize(text) or _keys(g) <= _keys(text) for g in gold.split("|"))


def _about(case: Case, subject: str) -> bool:
    who = case.person or SELF
    return _holds(subject, who) or _holds(who, subject)


def grade(case: Case, facts: list[tuple[str, str, str]]) -> Graded:
    """`facts` are (subject, value, status) of every live fact memory holds."""
    mine = [(v, status) for s, v, status in facts if _about(case, s)]
    old = [status for v, status in mine if _holds(v, case.old)]
    new = [status for v, status in mine if _holds(v, case.new)]
    notes = [f"{status}: {v}" for v, status in mine]
    if case.both:
        outcome: Outcome = "kept" if "active" in old and "active" in new else "replaced"
    elif "active" not in new:
        outcome = "conflict" if "conflict" in new else "lost"
    else:
        outcome = "stale" if "active" in old else "updated"
    return Graded(case, outcome, notes)


def oracle(case: Case, *, drift: bool) -> Callable[[Endpoint], Model]:
    """Sorts each dump into its one fact from the gold; with `drift` the second dump's
    predicate is worded the other way."""

    calls = 0

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        # The dumps are sorted in order, one request each (their figures reach the model as
        # handles, so the prompt cannot tell them apart).
        nonlocal calls
        calls += 1
        second = calls > 1
        fact = {
            "person": case.person,
            "predicate": case.drifted if second and drift else case.predicate,
            "value": (case.new if second else case.old).split("|")[0],
            "kind": "stated_pref" if case.both else "biographical",
            "many": case.both,
            "sensitivity": "low",
            "confidence": 0.95,
            "quote": case.after if second else case.before,
            # Worded another way, the second names the slot it replaces (step 2.1).
            "replaces": case.predicate if second and drift and not case.both else None,
        }
        name = info.output_tools[0].name
        return ModelResponse([ToolCallPart(name, {"facts": [fact]})], model_name="oracle")

    return lambda endpoint: FunctionModel(respond, model_name=endpoint.model)


async def run_case(
    sessions: Sessions, keyring: Keyring, case: Case, build: Callable[[Endpoint], Model]
) -> Graded:
    settings = eval_settings()
    runtime = LlmRuntime(Router(load_registry(settings.model_registry), settings, build), sessions)
    user = await create_account(sessions, keyring)
    for text, at in ((case.before, BEFORE), (case.after, NOW)):
        async with user_session(sessions, user) as db:
            event = await append_event(
                db, keyring, user, source="dump", trust="user_direct", text=text, occurred_at=at
            )
        try:
            result = await extract_event(runtime, sessions, keyring, user, event, KTM)
        except ModelHTTPError, ExceptionGroup:
            return Graded(case, "failed", ["every route failed"])
        if result.status != "done":
            return Graded(case, "failed", [f"sorting {result.status}"])
    return grade(case, await _facts(sessions, keyring, user))


async def _facts(sessions: Sessions, keyring: Keyring, user: UUID) -> list[tuple[str, str, str]]:
    async with user_session(sessions, user) as db:
        stored = await load_facts(Sealer(db, keyring, user), db)
        return [(f.content.subject, f.content.value, f.row.status) for f in stored]


def summary(results: Sequence[Graded]) -> list[str]:
    changes = [g for g in results if not g.case.both and g.outcome != "failed"]
    controls = [g for g in results if g.case.both and g.outcome != "failed"]
    count = Counter(g.outcome for g in changes)
    lines = [
        f"changes: {count['updated']} of {len(changes)} updated, {count['stale']} stale "
        f"(missed supersession), {count['conflict']} held as a conflict, {count['lost']} lost",
        f"controls: {sum(g.right for g in controls)} of {len(controls)} kept both",
        f"failed to sort: {sum(g.outcome == 'failed' for g in results)}",
    ]
    return lines + [
        f"{g.case.id}: {g.outcome}; {'; '.join(g.notes)}" for g in results if not g.right
    ]


async def evaluate(system: str) -> list[Graded]:
    from pa_sakha_evals.trajectories.harness import eval_database

    sessions, keyring = eval_database()
    live = provider_builder(eval_settings())
    results: list[Graded] = []
    for case in CASES:
        build = live if system == "model" else oracle(case, drift=system == "drift")
        results.append(await run_case(sessions, keyring, case, build))
    return results


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_evals.supersede")
    parser.add_argument("--system", choices=("oracle", "drift", "model"), default="oracle")
    args = parser.parse_args()
    results = asyncio.run(evaluate(args.system))
    print(f"A fact that changed (report 38, gap 4), system {args.system}, {len(results)} cases")
    print("\n".join(summary(results)))


if __name__ == "__main__":
    main()
