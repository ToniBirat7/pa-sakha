from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Fact
from pa_sakha_core.db.session import user_session
from pa_sakha_core.memory.retrieve import retrieve
from pa_sakha_evals.latency import NOW, QUESTIONS, Timing, measure, seed

Sessions = async_sessionmaker[AsyncSession]


async def test_the_seeded_user_has_the_facts_and_retrieval_finds_them(
    sessions: Sessions, keyring: Keyring
) -> None:
    user_id, _ = await seed(sessions, keyring, 300)
    async with user_session(sessions, user_id) as db:
        assert await db.scalar(select(func.count()).select_from(Fact)) == 300
        hits = await retrieve(db, keyring, user_id, "Where does Hari live now?", now=NOW)
    assert hits and any("Hari" in h.content.subject for h in hits)
    runs = await measure(sessions, keyring, user_id, 1)
    assert len(runs) == len(QUESTIONS) and all(r > 0 for r in runs)


def test_p95_is_the_upper_tail() -> None:
    timing = Timing(10, [float(n) for n in range(1, 101)])
    assert (timing.p50, round(timing.p95, 2)) == (50.5, 95.05)
