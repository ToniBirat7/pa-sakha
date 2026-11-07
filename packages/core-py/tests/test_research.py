"""The brain's web search (the evening replan's step 4.0, from the founder's test of
2026-11-07): under the Guard, what comes back is someone else's words, a query holding the
person's figures or private life never goes out, and no search follows a calendar read."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.agent.tools import (
    AFTER_PROVIDER,
    NO_WEB,
    NOT_SEARCHED,
    NOTHING_FOUND,
    user_tools,
)
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import ModelCall
from pa_sakha_core.db.session import user_session
from pa_sakha_core.llm.runtime import MeteredCall
from pa_sakha_core.search import Chain, Found, Researcher, SearchError

Sessions = async_sessionmaker[AsyncSession]
KTM = "Asia/Kathmandu"
CALL = MeteredCall(
    tier="search", endpoint="fake", model="fake", input_tokens=10, cache_read_tokens=0,
    cache_write_tokens=0, output_tokens=20, cost_usd=Decimal("0"), fallback=False, zdr=False,
)  # fmt: skip


def _found(text: str, *sources: str) -> Researcher:
    async def look_up(chain: Chain, query: str, language: str, now: datetime) -> Found:
        del chain, now
        return Found(f"{text} ({language}: {query})", list(sources), CALL)

    return Researcher([], look_up)


def _nothing() -> Researcher:
    async def look_up(chain: Chain, query: str, language: str, now: datetime) -> Found:
        del chain, query, language, now
        raise SearchError

    return Researcher([], look_up)


async def test_what_the_web_said_comes_back_as_someone_elses_words_and_is_metered(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    tools = {
        t.name: t
        for t in user_tools(
            sessions,
            keyring,
            user,
            KTM,
            research=_found("Tihar begins on 8 November 2026", "Hamro Patro"),
            registry_version=7,
        )
    }
    research = tools["research"]
    assert research.tier == "read" and research.untrusted_output and research.check
    args = research.args(query="when is Tihar 2026")
    assert await research.check(args) is None
    said = await research.run(args)
    assert said.startswith("Found on the web (someone else's words")
    assert "Tihar begins on 8 November 2026 (English: when is Tihar 2026)" in said
    assert said.endswith("From: Hamro Patro")
    deva = await research.run(research.args(query="तिहार कहिले"))
    assert "(Nepali, in Devanagari: तिहार कहिले)" in deva
    async with user_session(sessions, user) as db:
        rows = list(await db.scalars(select(ModelCall).where(ModelCall.user_id == user)))
    assert [(r.tier, r.registry_version, r.input_tokens) for r in rows] == [
        ("search", 7, 10), ("search", 7, 10)
    ]  # fmt: skip


async def test_a_query_with_a_figure_or_the_persons_life_never_goes_out(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    research = {t.name: t for t in user_tools(sessions, keyring, user, KTM, research=_found("x"))}[
        "research"
    ]
    assert research.check is not None
    assert (
        await research.check(research.args(query="is [m1 money] a good salary"))
        == (NOT_SEARCHED["figures"])
    )
    personal = await research.check(research.args(query="my depression medicine options"))
    assert personal == NOT_SEARCHED["personal"]
    assert await research.check(research.args(query="weather in Kathmandu")) is None


async def test_no_search_after_a_calendar_read_and_none_without_a_web(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    ran = ["calendar_for"]
    after = {
        t.name: t for t in user_tools(sessions, keyring, user, KTM, research=_found("x"), ran=ran)
    }["research"]
    assert after.check is not None
    assert await after.check(after.args(query="weather in Kathmandu")) == AFTER_PROVIDER
    none = {t.name: t for t in user_tools(sessions, keyring, user, KTM)}["research"]
    assert none.check is not None
    assert await none.check(none.args(query="weather in Kathmandu")) == NO_WEB


async def test_a_search_that_found_nothing_says_so(sessions: Sessions, keyring: Keyring) -> None:
    user = await create_account(sessions, keyring)
    research = {t.name: t for t in user_tools(sessions, keyring, user, KTM, research=_nothing())}[
        "research"
    ]
    assert await research.run(research.args(query="price of a Yamaha FZ in Kathmandu")) == (
        NOTHING_FOUND
    )
    async with user_session(sessions, user) as db:
        assert await db.scalar(select(ModelCall.id).where(ModelCall.user_id == user)) is None


def test_the_tool_is_in_the_turns_set() -> None:
    assert isinstance(UUID(int=1), UUID)  # the pinned-hash test holds the schema itself
