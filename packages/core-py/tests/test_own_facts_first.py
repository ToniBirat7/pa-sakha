"""A question in the first person prefers the person's own facts: "I" and "my" are stop words,
so among a year of other people's "works at" her own employer came seventh of eight."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.session import user_session
from pa_sakha_core.memory.gate import SELF, Candidate, FactContent
from pa_sakha_core.memory.retrieve import retrieve
from pa_sakha_core.memory.store import remember
from pa_sakha_core.memory.text import asks_about_self

Sessions = async_sessionmaker[AsyncSession]
NOW = datetime(2026, 11, 3, 3, 0, tzinfo=UTC)
OTHERS = ("Ram", "Gita", "Bina", "Sunil", "Deepa", "Rekha", "Anil", "Priya", "Suman", "Kiran")


def test_words_in_the_first_person() -> None:
    for asked in ("Where do I work?", "What is my blood group?", "Mero gaun kun ho?",
                  "Malai ke man parchha?", "मेरो घर कहाँ हो?", "मैले के भनेको थिएँ?",
                  "Ma kati baje hidna janchhu?"):  # fmt: skip
        assert asks_about_self(asked), asked
    for other in ("Where does Ram work?", "Main road ma jam chha?", "When is the exam?",
                  "Hari ghar ma chha?"):  # fmt: skip
        assert not asks_about_self(other), other


async def _crowded(sessions: Sessions, keyring: Keyring) -> tuple[UUID, UUID]:
    """The person's employer, older and less sure than ten other people's."""
    user = await create_account(sessions, keyring)
    rows = [(SELF, "Everest Insurance", 150, 0.8)]
    rows += [(name, f"{name} Traders", 5, 1.0) for name in OTHERS]
    own: UUID | None = None
    for subject, value, days, confidence in rows:
        content = FactContent(subject=subject, predicate="works at", value=value)
        candidate = Candidate(
            kind="biographical", content=content, trust="user_direct", confidence=confidence
        )
        async with user_session(sessions, user) as db:
            outcome = await remember(
                db, keyring, user, candidate, actor="user", now=NOW - timedelta(days=days)
            )
        assert outcome.fact_id
        own = own or outcome.fact_id
    assert own
    return user, own


async def test_a_question_about_oneself_puts_ones_own_fact_first(
    sessions: Sessions, keyring: Keyring
) -> None:
    user, own = await _crowded(sessions, keyring)
    async with user_session(sessions, user) as db:
        mine = await retrieve(db, keyring, user, "Where do I work now?", now=NOW, limit=8)
        theirs = await retrieve(db, keyring, user, "Where does Ram work?", now=NOW, limit=8)
    assert mine[0].fact_id == own
    assert theirs[0].fact_id != own
