"""The brain's web search (the evening replan's step 4.0, from the founder's test of
2026-11-07): under the Guard, what comes back is someone else's words, a query holding the
person's figures or private life never goes out, and no search follows a calendar read."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.agent.tools import (
    AFTER_PROVIDER,
    LINK_CHARS,
    NO_LINKS,
    NO_WEB,
    NOT_GIVEN,
    NOT_SEARCHED,
    NOTHING_FOUND,
    TOO_MANY_LINKS,
    TOO_MANY_SEARCHES,
    user_tools,
)
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import ModelCall
from pa_sakha_core.db.session import user_session
from pa_sakha_core.links import Fetched, LinkError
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
    for health_or_money in ("best medicine options for low mood", "personal loan interest rates"):
        assert (
            await research.check(research.args(query=health_or_money))
            == (NOT_SEARCHED["sensitive"])
        )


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
    third = {
        t.name: t
        for t in user_tools(
            sessions, keyring, user, KTM, research=_found("x"), ran=["research"] * 3
        )
    }["research"]
    assert third.check is not None
    assert await third.check(third.args(query="weather in Kathmandu")) == TOO_MANY_SEARCHES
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


def _page(text: str, *, fails: str = "") -> Researcher:
    async def fetch(url: str) -> Fetched:
        if fails:
            raise LinkError(fails)
        return Fetched(url, "text/plain", text.encode())

    return Researcher([], _found("x").look_up, fetch=fetch)


async def test_a_link_is_read_as_someone_elses_words_and_cut_to_length(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    given = "Read https://notice.example/trek, please."
    tools = {
        t.name: t
        for t in user_tools(sessions, keyring, user, KTM, research=_page("y" * 9000), given=given)
    }
    link = tools["read_link"]
    assert link.tier == "read" and link.untrusted_output and link.check
    args = link.args(url="https://notice.example/trek")
    assert await link.check(args) is None
    said = await link.run(args)
    assert said.startswith("Read from the web (someone else's words")
    assert said.endswith("From: https://notice.example/trek")
    assert ("y" * LINK_CHARS + " (cut)") in said and ("y" * (LINK_CHARS + 1)) not in said
    failing = {
        t.name: t
        for t in user_tools(
            sessions, keyring, user, KTM, research=_page("", fails="not found"), given=given
        )
    }["read_link"]
    assert await failing.run(args) == "Could not read that link: not found."


async def test_a_link_is_read_only_as_the_user_wrote_it_and_two_a_turn(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    given = "What does https://notice.example/trek say?"
    args = {"url": "https://notice.example/trek"}
    none = {t.name: t for t in user_tools(sessions, keyring, user, KTM, research=_found("x"))}
    assert none["read_link"].check is not None
    assert await none["read_link"].check(none["read_link"].args(**args)) == NO_LINKS
    for url, ran, why in (
        ("https://notice.example/trek", [], None),
        ("https://notice.example/trek", ["read_link"] * 2, TOO_MANY_LINKS),
        # An address the model made, the way a planted line would send the user's words out.
        ("https://evil.example/?q=user-diagnosis-depression", [], NOT_GIVEN),
        ("https://notice.example/trek?then=more", [], NOT_GIVEN),
    ):
        link = {
            t.name: t
            for t in user_tools(
                sessions, keyring, user, KTM, research=_page("p"), ran=ran, given=given
            )
        }["read_link"]
        assert link.check is not None
        assert await link.check(link.args(url=url)) == why, url


async def test_the_caps_hold_for_calls_that_run_at_once(
    sessions: Sessions, keyring: Keyring
) -> None:
    """One response may hold many calls, run together: each check claims its place."""
    user = await create_account(sessions, keyring)
    given = "Read https://a.example/x please"
    tools = {
        t.name: t
        for t in user_tools(sessions, keyring, user, KTM, research=_page("p"), given=given)
    }
    search, link = tools["research"], tools["read_link"]
    assert search.check is not None and link.check is not None
    said = [await search.check(search.args(query=f"weather day {n}")) for n in range(4)]
    assert said == [None, None, None, TOO_MANY_SEARCHES]
    read = [await link.check(link.args(url="https://a.example/x")) for _ in range(3)]
    assert read == [None, None, TOO_MANY_LINKS]
