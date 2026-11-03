"""A word no fact holds asks in everyday words for the same thing (report 45, I14 without
vectors): "boss" meets "my manager", "ghar" meets "lives in"; a word some fact holds asks only
for itself."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.session import user_session
from pa_sakha_core.memory.gate import SELF, Candidate, FactContent
from pa_sakha_core.memory.retrieve import retrieve
from pa_sakha_core.memory.store import remember
from pa_sakha_core.memory.text import stem, with_same_words

Sessions = async_sessionmaker[AsyncSession]
NOW = datetime(2026, 11, 3, 3, 0, tzinfo=UTC)


def test_everyday_words_for_the_same_thing() -> None:
    assert stem("manager") in with_same_words({stem("boss")})
    assert stem("live") in with_same_words({stem("ghar")})
    assert stem("work") in with_same_words({stem("अफिस")})
    assert with_same_words({"momo"}) == {"momo"}


async def _person(sessions: Sessions, keyring: Keyring) -> tuple[UUID, dict[str, UUID]]:
    user = await create_account(sessions, keyring)
    ids: dict[str, UUID] = {}
    for key, subject, predicate, value in (
        ("boss", "Bikash", "is", "my manager at Everest Insurance"),
        ("city", SELF, "lives in", "Lalitpur"),
        ("work", SELF, "works at", "Everest Insurance"),
        ("role", SELF, "job title", "claims officer"),
    ):
        content = FactContent(subject=subject, predicate=predicate, value=value)
        candidate = Candidate(
            kind="biographical", content=content, trust="user_direct", confidence=1.0
        )
        async with user_session(sessions, user) as db:
            outcome = await remember(db, keyring, user, candidate, actor="user", now=NOW)
        assert outcome.fact_id
        ids[key] = outcome.fact_id
    return user, ids


async def test_a_word_no_fact_holds_finds_the_fact_said_another_way(
    sessions: Sessions, keyring: Keyring
) -> None:
    user, ids = await _person(sessions, keyring)
    async with user_session(sessions, user) as db:
        boss = await retrieve(db, keyring, user, "Who is my boss?", now=NOW, limit=8)
        home = await retrieve(db, keyring, user, "Mero ghar kaha ho?", now=NOW, limit=8)
        work = await retrieve(db, keyring, user, "Where do I work?", now=NOW, limit=8)
    assert boss[0].fact_id == ids["boss"]
    assert home[0].fact_id == ids["city"]
    assert [h.fact_id for h in work] == [ids["work"]]  # "work" is held, so "job" is not asked
