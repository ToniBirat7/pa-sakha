"""Memory retrieval latency at scale (B3, #115; ADR 0026): `python -m pa_sakha_evals.latency`.

Seeds one synthetic user with N active facts about a few hundred people, sealed like real
ones, then times `memory.retrieve.retrieve` on questions a chat turn would ask, each in its
own request session as the app runs it. The bar is p95 under 150 ms at 20,000 facts. No model
is called and nothing leaves the machine; it runs against a `pasakha_evals_<pid>` database.

Warm is the steady state: the process holds the user's decrypted memory (`retrieve.CACHE`).
Cold is a process that does not hold it: without a sealed index segment it decrypts and
tokenizes every fact; with one (ADR 0026 step two) it loads the segment, and after a write
behind the segment it also reads the facts changed since.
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

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Entity, Fact, IndexSegment
from pa_sakha_core.db.session import user_session
from pa_sakha_core.memory.gate import SELF, FactContent
from pa_sakha_core.memory.retrieve import CACHE, retrieve, store_index
from pa_sakha_core.memory.store import EntityContent, Sealer

type Sessions = async_sessionmaker[AsyncSession]

P95_BAR_MS = 150.0
SEED = 20260930
NOW = datetime(2026, 9, 30, 12, 0, tzinfo=UTC)
PEOPLE = 300
BATCH = 2_000
BEHIND = 50  # facts written after the segment was sealed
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
                await retrieve(db, keyring, user_id, question, now=NOW, limit=8, mark_used=False)
            runs.append((time.perf_counter() - start) * 1000)
    return runs


async def run(sizes: list[int], rounds: int) -> list[Timing]:
    from pa_sakha_evals.trajectories.harness import eval_database

    sessions, keyring = eval_database()
    timings: list[Timing] = []
    for size in sizes:
        user_id, people = await seed(sessions, keyring, size)
        await measure(sessions, keyring, user_id, 1)  # warm the connection pool and caches
        warm = await measure(sessions, keyring, user_id, rounds)
        cold = await measure(sessions, keyring, user_id, 1, cold=True)
        async with user_session(sessions, user_id) as db:
            assert await store_index(db, keyring, user_id)
            stored = await db.get(IndexSegment, user_id)
            assert stored is not None
            megabytes = len(stored.content) / 1e6
        segment = await measure(sessions, keyring, user_id, 1, cold=True)
        await add_facts(sessions, keyring, user_id, people, BEHIND, random.Random(SEED))
        behind = await measure(sessions, keyring, user_id, 1, cold=True)
        timings.append(Timing(size, warm, cold, segment, behind, megabytes))
    return timings


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_evals.latency")
    parser.add_argument("--facts", type=int, nargs="+", default=[2_000, 20_000])
    parser.add_argument("--rounds", type=int, default=5, help="passes over the questions")
    args = parser.parse_args()
    print(f"Retrieval latency, {len(QUESTIONS)} questions x {args.rounds} rounds per size")
    for t in asyncio.run(run(args.facts, args.rounds)):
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


if __name__ == "__main__":
    main()
