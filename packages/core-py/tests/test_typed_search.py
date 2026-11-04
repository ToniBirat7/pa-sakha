"""A typed chat turn searches the web (A-100's typed turns, report 49 section 5.5)."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.agent.tools import SEARCH_TOOL, SearchWeb, search_tool
from pa_sakha_core.chat import LOOKED_UP_TYPED, history, later_text, take_turn
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import ModelCall
from pa_sakha_core.db.session import user_session
from pa_sakha_core.llm import provenance
from pa_sakha_core.llm.registry import Endpoint, load_registry
from pa_sakha_core.llm.router import Router
from pa_sakha_core.llm.runtime import LlmRuntime, MeteredCall
from pa_sakha_core.search import Found, SearchError

Sessions = async_sessionmaker[AsyncSession]
KTM = "Asia/Kathmandu"
NOW = datetime(2026, 11, 5, 3, 0, tzinfo=UTC)
NEWS = "The budget passed the House today (Kantipur)."


class Searches:
    def __init__(self) -> None:
        self.asked: list[tuple[str, str]] = []
        self.zones: list[str] = []

    async def __call__(self, query: str, language: str, now: datetime) -> Found:
        self.asked.append((query, language))
        self.zones.append(str(now.tzinfo))
        call = MeteredCall(
            tier="search", endpoint="gemini_grounded", model="gemini-2.5-flash",
            input_tokens=40, cache_read_tokens=0, cache_write_tokens=0, output_tokens=30,
            cost_usd=Decimal("0"), fallback=False, zdr=False,
        )  # fmt: skip
        return Found(NEWS, ["Kantipur"], call)


class Planner:
    """Makes each step's calls in turn (one model response each), then says what came back;
    records the tools it was shown and what the tools returned."""

    def __init__(self, *steps: list[tuple[str, dict[str, Any]]]) -> None:
        self.steps = steps
        self.shown: list[set[str]] = []
        self.returned: list[str] = []

    def model(self, endpoint: Endpoint) -> Model:
        def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            returned = [
                str(p.content)
                for m in messages
                if isinstance(m, ModelRequest)
                for p in m.parts
                if isinstance(p, ToolReturnPart)
            ]
            if not returned:
                self.shown.append({t.name for t in info.function_tools})
            step = len(returned)
            if step < len(self.steps):
                calls = self.steps[step]
                return ModelResponse([ToolCallPart(n, a) for n, a in calls], model_name="m")
            self.returned = returned
            reply = {"reply": "Kantipur says the budget passed today."}
            return ModelResponse([ToolCallPart(info.output_tools[0].name, reply)], model_name="m")

        return FunctionModel(respond, model_name=endpoint.model)


def _runtime(sessions: Sessions, planner: Planner, web: Searches) -> LlmRuntime:
    from pa_sakha_core.settings import Settings

    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    runtime = LlmRuntime(Router(load_registry(), settings, planner.model), sessions)
    runtime.web = web
    return runtime


async def test_a_typed_question_about_the_news_is_searched_kept_tainted_and_metered(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    web, planner = Searches(), Planner([(SEARCH_TOOL, {"query": "Nepal news today"})])
    runtime = _runtime(sessions, planner, web)
    turn = await take_turn(
        runtime, sessions, keyring, user, "आजको नेपालको समाचार के छ?", KTM, now=NOW
    )
    assert turn.reply == "Kantipur says the budget passed today."
    assert web.asked == [("Nepal news today", "Nepali, in Devanagari")]
    assert web.zones == [KTM]  # the person's day, not UTC's (08:45 there, 03:00 UTC)
    assert NEWS in planner.returned[0] and "Kantipur" in planner.returned[0]
    assert "other people wrote" in planner.returned[0]  # marked as someone else's words
    async with user_session(sessions, user) as db:
        said = await history(db, keyring, user, 10)
        tiers = (await db.scalars(select(ModelCall.tier))).all()
    reply = said[-1].content
    assert reply.tainted and later_text(reply) == LOOKED_UP_TYPED
    assert "search" in tiers


async def test_no_search_in_a_personal_turn_or_when_none_is_set(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    web, planner = Searches(), Planner()
    runtime = _runtime(sessions, planner, web)
    # An intimate turn: the query would go to a searcher that trains, so it is not offered.
    await take_turn(
        runtime, sessions, keyring, user, "I had a panic attack, what is the news?", KTM,
        now=NOW,
    )  # fmt: skip
    runtime.web = None
    await take_turn(runtime, sessions, keyring, user, "What is the news today?", KTM, now=NOW)
    assert all(SEARCH_TOOL not in shown for shown in planner.shown)
    assert web.asked == []


async def test_no_search_after_the_calendar_was_read(sessions: Sessions, keyring: Keyring) -> None:
    user = await create_account(sessions, keyring)
    calendar, search = ("calendar_for", {"day": "2026-11-05"}), (SEARCH_TOOL, {"query": "my day"})
    web, planner = Searches(), Planner([calendar], [search])
    runtime = _runtime(sessions, planner, web)
    await take_turn(runtime, sessions, keyring, user, "What is on today, and the news?", KTM,
                    now=NOW)  # fmt: skip
    # The calendar's titles taint the turn: the search is refused, and nothing was sent.
    assert web.asked == []
    assert any("Not allowed" in r for r in planner.returned)


async def test_the_query_carries_no_provider_data_figure_or_intimate_words(
    sessions: Sessions, keyring: Keyring
) -> None:
    web = Searches()
    tool = search_tool(web, sessions, UUID(int=1), 1, "news?", NOW)
    assert tool.check is not None
    assert await tool.check(SearchWeb(query="Nepal budget news today")) is None
    # A figure the chat prompt carried as a handle is mapped back in a tool's arguments.
    assert await tool.check(SearchWeb(query="home loan Rs 40,00,000 at 11% rate cut"))
    assert await tool.check(SearchWeb(query="how to get over a breakup fast"))
    # After a calendar was read, nothing of the run goes to a search, tainted or not.
    with provenance.run_holding("google"):
        assert await tool.check(SearchWeb(query="Nepal budget news today"))


async def test_a_search_that_finds_nothing_fails_and_taints_nothing(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)

    async def nothing(query: str, language: str, now: datetime) -> Found:
        raise SearchError

    planner = Planner([(SEARCH_TOOL, {"query": "Nepal news today"})])
    runtime = _runtime(sessions, planner, Searches())
    runtime.web = nothing
    await take_turn(runtime, sessions, keyring, user, "What is the news today?", KTM, now=NOW)
    assert planner.returned == ["That did not work."]
    async with user_session(sessions, user) as db:
        reply = (await history(db, keyring, user, 10))[-1].content
    assert not reply.tainted


async def test_no_search_while_they_vent(sessions: Sessions, keyring: Keyring) -> None:
    user = await create_account(sessions, keyring)
    web, planner = Searches(), Planner()
    runtime = _runtime(sessions, planner, web)
    rant = "I am so tired of everything at work, nobody listens, I just need to let it out."
    await take_turn(runtime, sessions, keyring, user, rant, KTM, now=NOW)
    assert SEARCH_TOOL not in planner.shown[-1]
