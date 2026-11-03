"""Memory retrieval latency at scale (B3, #115; ADR 0026): `python -m pa_sakha_evals.latency`.

Seeds one synthetic user with N active facts about a few hundred people, sealed like real
ones, then times `memory.retrieve.retrieve` on questions a chat turn would ask, each in its
own request session as the app runs it; with the local embedding model installed (ADR 0036),
the facts nearest in meaning fill what the words leave empty. The bar is p95 under 150 ms at
20,000 facts. No model is called and nothing leaves the machine; it runs against a
`pasakha_evals_<pid>` database.

It also times a whole chat turn with a stand-in model that answers at once: what a turn costs
outside the model (sessions, retrieval, sealing, the ledger), with the database statements and
connections it took (report 28 section 3.4). The target is p95 under 100 ms.

Warm is the steady state: the process holds the user's decrypted memory (`retrieve.CACHE`).
Cold is a process that does not hold it: without a sealed index segment it decrypts and
tokenizes every fact; with one (ADR 0026 step two) it loads the segment, and after a write
behind the segment it also reads the facts changed since.
The full `knowledge` list is timed separately for each fact count.
"""

import argparse
import asyncio
import random
import statistics
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid7

from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from pa_sakha_core.captures import past_captures
from pa_sakha_core.chat import take_turn
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.events import append_event
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Entity, Fact, IndexSegment
from pa_sakha_core.db.session import user_session
from pa_sakha_core.llm.registry import Endpoint, load_registry
from pa_sakha_core.llm.router import Router
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.memory import embed
from pa_sakha_core.memory.gate import SELF, FactContent
from pa_sakha_core.memory.retrieve import CACHE, embed_facts, retrieve, snapshot, store_index
from pa_sakha_core.memory.store import EntityContent, Sealer
from pa_sakha_core.rights import knowledge
from pa_sakha_core.settings import Settings

type Sessions = async_sessionmaker[AsyncSession]

P95_BAR_MS = 150.0
TURN_TARGET_MS = 100.0
SEED = 20260930
KTM = "Asia/Kathmandu"
NOW = datetime(2026, 9, 30, 12, 0, tzinfo=UTC)
PEOPLE = 300
BATCH = 2_000
BEHIND = 50  # facts written after the segment was sealed
CAPTURE_SIZES = (400, 4_000)  # captures a year of use may hold (ADR 0033)
# Asked the way a turn asks: words over a year, or every capture of a month.
CAPTURE_ASKS = (("gym", 365), ("Janakpur", 365), ("lunch", 365), ("exam", 365), ("", 31))
SAID = ("Went to the gym this morning.", "Lunch with {p} at the canteen.",
        "Back home from Janakpur, very tired.", "Laundry and emails, keeping today light.",
        "My exam is on 15 June, need a study plan.", "Call {p} about the flat on Sunday.",
        "Long meeting day, only two tasks for me.")  # fmt: skip
FIRST = ("Sita", "Hari", "Ram", "Gita", "Bina", "Sunil", "Deepa", "Rekha", "Bikash", "Maya",
         "Anil", "Priya", "Suman", "Kiran", "Nabin", "Asha", "Rajesh", "Sarita", "Dipak",
         "Laxmi")  # fmt: skip
LAST = ("Shrestha", "Karki", "Thapa", "Gurung", "Rai", "Tamang", "Adhikari", "Poudel",
        "Magar", "Joshi", "Bhandari", "Khadka", "Lama", "Basnet", "Sharma")  # fmt: skip
FACTS = (
    ("lives in", ("Kathmandu", "Pokhara", "Lalitpur", "Dharan", "Butwal", "काठमाडौं", "पोखरा")),
    ("works at", ("Rara Softworks", "Himal Bank", "Everest Tea", "Nabil", "a school")),
    ("birthday", ("3 March", "12 October", "21 June", "जेठ १५", "असोज ३")),
    ("likes", ("momo", "trekking", "cricket", "chiya", "old films", "गीत", "football")),
    ("studies", ("engineering", "nursing", "law", "accounting", "Loksewa prep")),
    ("owes me", ("500 rupees", "2000 rupees", "a book", "the charger")),
)
QUESTIONS = (
    "When is Sita's birthday?", "Where does Hari live now?", "Who works at Himal Bank?",
    "What does Gita like?", "Bina ko ghar kaha ho?", "Sunil kaha kaam garchha?",
    "Who owes me money?", "Plan my week around the trek", "Deepa didi ko birthday kahile?",
    "What was that tea place Rekha likes?", "मायाको जन्मदिन कहिले हो?", "cricket match with Anil",
)  # fmt: skip


@dataclass(frozen=True)
class Timing:
    facts: int
    runs: list[float]  # milliseconds
    cold: list[float] | None = None  # every fact decrypted
    segment: list[float] | None = None  # from the sealed segment
    behind: list[float] | None = None  # from the segment and `BEHIND` facts changed since
    segment_mb: float = 0.0
    knowledge: list[float] | None = None  # the full memory list, one request session per read

    @property
    def p50(self) -> float:
        return statistics.median(self.runs)

    @property
    def p95(self) -> float:
        return statistics.quantiles(self.runs, n=20, method="inclusive")[-1]


@dataclass(frozen=True)
class TurnCost:
    """Chat turns answered at once by a stand-in model."""

    runs: list[float]  # milliseconds
    statements: float  # database statements a turn, transaction control not counted
    connections: float  # times a turn took a connection from the pool

    @property
    def p50(self) -> float:
        return statistics.median(self.runs)

    @property
    def p95(self) -> float:
        return statistics.quantiles(self.runs, n=20, method="inclusive")[-1]


type People = list[tuple[UUID, str]]


async def add_facts(
    sessions: Sessions, keyring: Keyring, user_id: UUID, people: People, facts: int,
    rng: random.Random,
) -> None:  # fmt: skip
    """`facts` more active facts, a fifth of them about the user, the rest about `people`,
    recorded over the past two years."""
    for start in range(0, facts, BATCH):
        async with user_session(sessions, user_id) as db:
            sealer = Sealer(db, keyring, user_id)
            for _ in range(start, min(start + BATCH, facts)):
                predicate, values = rng.choice(FACTS)
                about = rng.random() < 0.2
                entity_id, name = (None, SELF) if about else rng.choice(people)
                content = FactContent(subject=name, predicate=predicate, value=rng.choice(values))
                fact_id = uuid7()
                db.add(
                    Fact(id=fact_id, user_id=user_id, kind="biographical", trust="user_direct",
                         status="active", confidence=Decimal("0.9"), subject_entity_id=entity_id,
                         recorded_at=NOW - timedelta(days=rng.uniform(0, 730)),
                         content=await sealer.seal("facts", fact_id, content))
                )  # fmt: skip


async def seed(sessions: Sessions, keyring: Keyring, facts: int) -> tuple[UUID, People]:
    """A user with `PEOPLE` named people and `facts` active facts."""
    rng = random.Random(SEED + facts)
    user_id = await create_account(sessions, keyring)
    names = [f"{rng.choice(FIRST)} {rng.choice(LAST)}" for _ in range(PEOPLE)]
    people: People = []
    async with user_session(sessions, user_id) as db:
        sealer = Sealer(db, keyring, user_id)
        for name in names:
            entity_id = uuid7()
            content = EntityContent(name=name, aliases=[name.split()[0]])
            db.add(Entity(id=entity_id, user_id=user_id, type="person",
                          content=await sealer.seal("entities", entity_id, content)))  # fmt: skip
            people.append((entity_id, name))
    await add_facts(sessions, keyring, user_id, people, facts, rng)
    return user_id, people


async def measure(
    sessions: Sessions, keyring: Keyring, user_id: UUID, rounds: int, *, cold: bool = False
) -> list[float]:
    runs: list[float] = []
    for _ in range(rounds):
        for question in QUESTIONS:
            if cold:
                CACHE.drop(user_id)
            start = time.perf_counter()
            async with user_session(sessions, user_id) as db:
                await retrieve(
                    db, keyring, user_id, question, now=NOW, limit=8, mark_used=False, fill=True
                )
            runs.append((time.perf_counter() - start) * 1000)
    return runs


async def measure_knowledge(
    sessions: Sessions, keyring: Keyring, user_id: UUID, rounds: int
) -> list[float]:
    runs: list[float] = []
    for _ in range(rounds):
        start = time.perf_counter()
        async with user_session(sessions, user_id) as db:
            await knowledge(db, keyring, user_id)
        runs.append((time.perf_counter() - start) * 1000)
    return runs


def _at_once(endpoint: Endpoint) -> Model:
    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages
        answer = ToolCallPart(info.output_tools[0].name, {"reply": "Noted."})
        return ModelResponse(parts=[answer], model_name=endpoint.model)

    return FunctionModel(respond, model_name=endpoint.model)


async def measure_turns(
    sessions: Sessions, keyring: Keyring, user_id: UUID, rounds: int
) -> TurnCost:
    """Whole chat turns, one model request and no tool each, the memory cache warm."""
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    runtime = LlmRuntime(Router(load_registry(), settings, _at_once), sessions)
    engine: AsyncEngine = sessions.kw["bind"]
    seen = {"statements": 0, "connections": 0}

    def statement(*_: object) -> None:
        seen["statements"] += 1

    def connection(*_: object) -> None:
        seen["connections"] += 1

    await take_turn(runtime, sessions, keyring, user_id, QUESTIONS[0], "Asia/Kathmandu")  # warm
    event.listen(engine.sync_engine, "before_cursor_execute", statement)
    event.listen(engine.sync_engine, "checkout", connection)
    runs: list[float] = []
    try:
        for _ in range(rounds):
            for question in QUESTIONS:
                start = time.perf_counter()
                await take_turn(runtime, sessions, keyring, user_id, question, "Asia/Kathmandu")
                runs.append((time.perf_counter() - start) * 1000)
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", statement)
        event.remove(engine.sync_engine, "checkout", connection)
    return TurnCost(runs, seen["statements"] / len(runs), seen["connections"] / len(runs))


async def seed_captures(sessions: Sessions, keyring: Keyring, captures: int) -> UUID:
    """One synthetic user with `captures` sealed events spread over the year to 2026-09-30."""
    rng = random.Random(SEED)
    user_id = await create_account(sessions, keyring)
    async with user_session(sessions, user_id) as db:
        for _ in range(captures):
            said = rng.choice(SAID).format(p=rng.choice(FIRST))
            when = NOW - timedelta(days=rng.randrange(365), minutes=rng.randrange(1440))
            await append_event(
                db, keyring, user_id, source="app", trust="user_direct", text=said,
                occurred_at=when, event_id=uuid7(),
            )  # fmt: skip
    return user_id


async def measure_captures(
    sessions: Sessions, keyring: Keyring, user_id: UUID, rounds: int
) -> list[float]:
    """`past_captures` asked each way, one request session each."""
    runs: list[float] = []
    for _ in range(rounds):
        for words, days in CAPTURE_ASKS:
            start = time.perf_counter()
            async with user_session(sessions, user_id) as db:
                until = NOW.date()
                await past_captures(
                    db, keyring, user_id, until - timedelta(days=days - 1), until, words, KTM
                )
            runs.append((time.perf_counter() - start) * 1000)
    return runs


async def run(sizes: list[int], rounds: int) -> tuple[list[Timing], TurnCost, list[Timing]]:
    from pa_sakha_evals.trajectories.harness import eval_database

    sessions, keyring = eval_database()
    timings: list[Timing] = []
    turns: TurnCost | None = None
    for size in sizes:
        user_id, people = await seed(sessions, keyring, size)
        await measure(sessions, keyring, user_id, 1)  # warm the connection pool and caches
        cold = await measure(sessions, keyring, user_id, 1, cold=True)
        async with user_session(sessions, user_id) as db:
            memory = await snapshot(db, keyring, user_id)
        if embed.current() is not None and memory is not None:  # as the memory queue does
            started = time.perf_counter()
            await embed_facts(memory)
            print(f"{size:>7} facts embedded in {time.perf_counter() - started:.1f} s")
        warm = await measure(sessions, keyring, user_id, rounds)
        listed = await measure_knowledge(sessions, keyring, user_id, rounds)
        if turns is None:  # at the first size: a turn's own cost barely depends on it
            turns = await measure_turns(sessions, keyring, user_id, rounds)
        async with user_session(sessions, user_id) as db:
            assert await store_index(db, keyring, user_id)
            stored = await db.get(IndexSegment, user_id)
            assert stored is not None
            megabytes = len(stored.content) / 1e6
        segment = await measure(sessions, keyring, user_id, 1, cold=True)
        await add_facts(sessions, keyring, user_id, people, BEHIND, random.Random(SEED))
        behind = await measure(sessions, keyring, user_id, 1, cold=True)
        timings.append(Timing(size, warm, cold, segment, behind, megabytes, listed))
    assert turns is not None
    years: list[Timing] = []
    for captures in CAPTURE_SIZES:
        user_id = await seed_captures(sessions, keyring, captures)
        await measure_captures(sessions, keyring, user_id, 1)  # warm the pool
        years.append(Timing(captures, await measure_captures(sessions, keyring, user_id, rounds)))
    return timings, turns, years


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_evals.latency")
    parser.add_argument("--facts", type=int, nargs="+", default=[2_000, 20_000])
    parser.add_argument("--rounds", type=int, default=5, help="passes over the questions")
    args = parser.parse_args()
    print(f"Retrieval latency, {len(QUESTIONS)} questions x {args.rounds} rounds per size")
    timings, turns, years = asyncio.run(run(args.facts, args.rounds))
    for t in timings:
        verdict = "within" if t.p95 < P95_BAR_MS else "over"
        cold, segment, behind = (
            statistics.median(runs or [0.0]) for runs in (t.cold, t.segment, t.behind)
        )
        print(
            f"{t.facts:>7} facts: warm p50 {t.p50:7.1f} ms, p95 {t.p95:7.1f} ms "
            f"({verdict} the {P95_BAR_MS:.0f} ms bar); cold p50 {cold:7.1f} ms decrypting "
            f"everything, {segment:7.1f} ms from the segment ({t.segment_mb:.1f} MB sealed), "
            f"{behind:7.1f} ms with {BEHIND} facts changed since"
        )
        if t.knowledge:
            print(
                f"{t.facts:>7} facts: knowledge p50 {statistics.median(t.knowledge):7.1f} ms, "
                f"p95 {statistics.quantiles(t.knowledge, n=20, method='inclusive')[-1]:7.1f} ms"
            )
    for year in years:
        verdict = "within" if year.p95 < P95_BAR_MS else "over"
        print(
            f"{year.facts:>7} captures, asked as a turn asks: p50 {year.p50:7.1f} ms, "
            f"p95 {year.p95:7.1f} ms ({verdict} the {P95_BAR_MS:.0f} ms bar)"
        )
    verdict = "within" if turns.p95 < TURN_TARGET_MS else "over"
    print(
        f"A chat turn outside the model, at {args.facts[0]} facts: p50 {turns.p50:.1f} ms, "
        f"p95 {turns.p95:.1f} ms ({verdict} the {TURN_TARGET_MS:.0f} ms target); "
        f"{turns.statements:.1f} statements on {turns.connections:.1f} connections a turn"
    )


if __name__ == "__main__":
    main()
