"""Reading back what was kept from the person's days (ADR 0034): only what may be shown."""

from datetime import UTC, date, datetime
from uuid import UUID, uuid7

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.agent.tools import user_tools
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.events import append_event
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Episode
from pa_sakha_core.db.session import user_session
from pa_sakha_core.dump.extract import EpisodeContent
from pa_sakha_core.episodes import SHOWN, may_be_shown, past_days
from pa_sakha_core.memory.pages import read_pages
from pa_sakha_core.memory.store import Sealer


@pytest.mark.parametrize(
    "quote",
    [
        "I converted to Islam today.",
        "My religion is Islam.",
        "I found faith in God.",
        "Maile dharma pariwartan gare.",
        "म धर्मान्तरण गरेँ।",
        "मलाई धर्ममा आस्था छ।",
    ],
)
def test_faith_episodes_are_not_shown(quote: str) -> None:
    assert not may_be_shown(EpisodeContent(quote=quote))


@pytest.mark.parametrize(
    "quote",
    [
        "Went to Pashupati with mum.",
        "Converted the report to PDF for Ram.",
        "Plan ma pariwartan bhayo, Patan gayau.",
    ],
)
def test_an_outing_or_a_change_of_plan_is_shown(quote: str) -> None:
    assert may_be_shown(EpisodeContent(quote=quote))


Sessions = async_sessionmaker[AsyncSession]
KTM = "Asia/Kathmandu"


async def _kept(
    sessions: Sessions, keyring: Keyring, user: UUID, days: list[tuple[str, EpisodeContent]]
) -> None:
    async with user_session(sessions, user) as session:
        event = await append_event(
            session, keyring, user, source="app", trust="user_direct", text="what I said"
        )
        sealer = Sealer(session, keyring, user)
        for day, kept in days:
            row = uuid7()
            session.add(
                Episode(
                    id=row,
                    user_id=user,
                    source_event_id=event,
                    day=date.fromisoformat(day),
                    content=await sealer.seal("episodes", row, kept),
                )
            )


async def test_a_span_of_days_comes_back_oldest_first_with_who_where_and_what_was_felt(
    sessions: Sessions, keyring: Keyring
) -> None:
    user, other = await create_account(sessions, keyring), await create_account(sessions, keyring)
    momo = EpisodeContent(
        quote="Had momo with Sita didi in Patan", people=["Sita didi"], places=["Patan"],
        feeling="really happy",
    )  # fmt: skip
    await _kept(
        sessions, keyring, user,
        [
            ("2026-10-09", EpisodeContent(quote="Walked to Swayambhu alone")),
            ("2026-10-03", momo),
            ("2026-09-01", EpisodeContent(quote="Long day at the office")),
        ],
    )  # fmt: skip
    await _kept(sessions, keyring, other, [("2026-10-05", EpisodeContent(quote="Not theirs"))])
    since, until = date(2026, 10, 1), date(2026, 10, 31)
    async with user_session(sessions, user) as db:
        found = await past_days(db, keyring, user, since, until)
        named = await past_days(db, keyring, user, since, until, "sita swayambhu didi")
        none = await past_days(db, keyring, user, since, until, "janakpur")
        backwards = await past_days(db, keyring, user, until, since)
    assert [d.quote for d in found.shown] == [momo.quote, "Walked to Swayambhu alone"]
    assert found.matched == 2 and (none.shown, none.matched) == ([], 0)
    assert [d.day for d in named.shown] == [date(2026, 10, 3), date(2026, 10, 9)]
    assert backwards.matched == 0
    (tool,) = [t for t in user_tools(sessions, keyring, user, KTM) if t.name == "past_days"]
    said = await tool.run(tool.args(since=since, until=until, words="didi"))
    assert said.splitlines()[1:] == [
        "2026-10-03: Had momo with Sita didi in Patan; with Sita didi; at Patan; felt: really happy"
    ]
    nothing = await tool.run(tool.args(since=since, until=until, words="janakpur"))
    assert nothing == "Nothing kept from those days matches."


async def test_health_money_and_a_crisis_never_come_back(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    await _kept(
        sessions, keyring, user,
        [
            ("2026-10-02", EpisodeContent(quote="Saw the doctor", sensitivity="high")),
            # Kept before a pattern knew it: the words are read again.
            ("2026-10-03", EpisodeContent(quote="My BP was 150/95 at the clinic")),
            ("2026-10-04", EpisodeContent(quote="Rough day", feeling="I want to end my life")),
            ("2026-10-05", EpisodeContent(quote="Tea with Hari")),
        ],
    )  # fmt: skip
    async with user_session(sessions, user) as db:
        found = await past_days(db, keyring, user, date(2026, 10, 1), date(2026, 10, 31))
    assert [d.quote for d in found.shown] == ["Tea with Hari"] and found.matched == 1


async def test_a_long_span_is_cut_to_a_year_and_the_newest_are_shown(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    days = [(f"2026-09-{n:02d}", EpisodeContent(quote=f"Day {n}")) for n in range(1, SHOWN + 6)]
    await _kept(sessions, keyring, user, [("2024-01-01", EpisodeContent(quote="Old")), *days])
    async with user_session(sessions, user) as db:
        found = await past_days(db, keyring, user, date(2020, 1, 1), date(2026, 10, 1))
    assert found.matched == SHOWN + 5 and len(found.shown) == SHOWN
    assert found.shown[0].quote == "Day 6" and found.shown[-1].quote == f"Day {SHOWN + 5}"


async def test_days_are_compiled_into_recent_and_a_page_a_month_without_what_is_sensitive(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    momo = EpisodeContent(
        quote="Had momo with Sita didi in Patan", people=["Sita didi"], places=["Patan"],
        feeling="really happy",
    )  # fmt: skip
    await _kept(
        sessions, keyring, user,
        [
            ("2026-10-09", EpisodeContent(quote="Walked to Swayambhu alone")),
            ("2026-10-03", momo),
            ("2026-08-20", EpisodeContent(quote="Long day at the office", feeling="worn out")),
            ("2026-10-08", EpisodeContent(quote="Doctor said my sugar is 180", sensitivity="high")),
            ("2026-10-07", EpisodeContent(quote="Paid the hospital bill for my diabetes")),
        ],
    )  # fmt: skip
    now = datetime(2026, 10, 10, 6, 0, tzinfo=UTC)
    async with user_session(sessions, user) as session:
        pages = {p.path: p for p in await read_pages(session, keyring, user, now)}
    assert [p for p in pages if p.startswith("days/")] == ["days/2026-08.md", "days/2026-10.md"]
    october = pages["days/2026-10.md"].markdown
    assert october == (
        "# October 2026\n\n"
        "## 2026-10-03 (Saturday)\n"
        "- Had momo with Sita didi in Patan (with Sita didi; at Patan; felt: really happy)\n\n"
        "## 2026-10-09 (Friday)\n"
        "- Walked to Swayambhu alone\n"
    )
    assert len(pages["days/2026-10.md"].cites) == 2
    assert "- Long day at the office (felt: worn out)" in pages["days/2026-08.md"].markdown
    # The last two weeks, in their words, without the feeling: what happened, as recent.md is.
    recent = pages["recent.md"].markdown
    assert "- You said: Had momo with Sita didi in Patan\n" in recent
    assert "- You said: Walked to Swayambhu alone\n" in recent
    assert "happy" not in recent and "office" not in recent
    for page in pages.values():
        assert "sugar" not in page.markdown and "hospital" not in page.markdown
