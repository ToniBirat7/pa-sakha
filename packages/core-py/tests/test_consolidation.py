import asyncio
from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid7

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from pa_sakha_core.consolidate import RosterRow, consolidate, due_night, roster
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.events import append_event
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import ConsolidationRun, Fact, FactKind, Page, UserSettings
from pa_sakha_core.db.session import user_session
from pa_sakha_core.memory.gate import SELF, Candidate, FactContent
from pa_sakha_core.memory.pages import (
    CORE_LINES,
    MORE,
    Compiled,
    compile_pages,
    core_page,
    draft_pages,
    read_pages,
    within_budget,
)
from pa_sakha_core.memory.store import StoredFact, correct, forget, relabel, remember
from pa_sakha_core.rights import delete_event

Sessions = async_sessionmaker[AsyncSession]
KTM = "Asia/Kathmandu"


def _candidate(
    subject: str,
    predicate: str,
    value: str,
    kind: FactKind = "biographical",
    *,
    sensitivity: str = "low",
    valid_to: datetime | None = None,
    event: UUID | None = None,
) -> Candidate:
    return Candidate(
        kind=kind,
        content=FactContent(
            subject=subject,
            predicate=predicate,
            value=value,
            sensitivity=sensitivity,  # pyright: ignore[reportArgumentType]
        ),
        trust="user_direct",
        confidence=1.0,
        valid_to=valid_to,
        single_valued=kind != "goal_context",
        evidence_event_ids=(event,) if event else (),
    )


async def _user(sessions: Sessions, keyring: Keyring, *facts: Candidate) -> tuple[UUID, list[UUID]]:
    user = await create_account(sessions, keyring)
    ids: list[UUID] = []
    async with user_session(sessions, user) as db:
        db.add(UserSettings(user_id=user, timezone=KTM))
        for fact in facts:
            outcome = await remember(db, keyring, user, fact, actor="user")
            assert outcome.fact_id is not None
            ids.append(outcome.fact_id)
    return user, ids


ASHA = (
    _candidate(SELF, "name", "Asha"),
    _candidate(SELF, "goal this month", "Finish the grant report", "goal_context"),
    _candidate(SELF, "likes help that is", "brief", "stated_pref"),
    _candidate(SELF, "gym", "Tuesday mornings", "routine"),
    _candidate("Sita", "is", "sister", "relationship"),
    _candidate("Sita", "birthday", "12 October"),
)


async def _pages(sessions: Sessions, keyring: Keyring, user: UUID) -> dict[str, str]:
    async with user_session(sessions, user) as db:
        return {p.path: p.markdown for p in await read_pages(db, keyring, user)}


async def test_pages_are_compiled_from_active_facts_and_cite_them(
    sessions: Sessions, keyring: Keyring
) -> None:
    user, ids = await _user(sessions, keyring, *ASHA)
    pages = await _pages(sessions, keyring, user)
    assert list(pages) == [
        "core.md",
        "recent.md",
        "style.md",
        "routines.md",
        "people/sita.md",
        "index.md",
        "log.md",
    ]
    assert pages["core.md"] == (
        "# About you\n\n## Who you are\n- name: Asha\n\n"
        "## Goals\n- goal this month: Finish the grant report\n"
    )
    assert pages["style.md"] == "# How you like help\n\n- likes help that is: brief\n"
    assert pages["routines.md"] == "# Routines\n\n- gym: Tuesday mornings\n"
    assert pages["people/sita.md"] == "# Sita\n\n- birthday: 12 October\n- is: sister\n"
    assert "- Learned Sita: birthday 12 October" in pages["recent.md"]
    assert "- Learned you: name Asha" in pages["recent.md"]
    assert "- people/sita.md: 2 facts" in pages["index.md"]
    assert pages["log.md"] == "# Log\n\nNo consolidation has run yet.\n"
    async with user_session(sessions, user) as db:
        index = await db.scalar(select(Page).where(Page.kind == "index"))
        assert index is not None and sorted(index.cites) == sorted(ids)
        core = await core_page(db, keyring, user)
    assert core is not None
    assert f"[{ids[0]}] name: Asha" in core.text  # the model sees which fact each line is
    assert set(core.facts) == {ids[0], ids[1]}


async def test_a_fact_that_ended_since_the_page_was_compiled_leaves_the_prompt(
    sessions: Sessions, keyring: Keyring
) -> None:
    """No trigger fires when a date passes, so core.md as compiled still holds a stay that
    ended; the prompt's copy leaves it out at once."""
    soon = datetime.now(UTC) + timedelta(seconds=1)
    stay = _candidate(SELF, "staying in", "Bandipur", "goal_context", valid_to=soon)
    user, ids = await _user(sessions, keyring, ASHA[0], stay)
    async with user_session(sessions, user) as db:
        core = await core_page(db, keyring, user)
    assert core is not None and ids[1] in core.facts
    await asyncio.sleep(1.2)
    async with user_session(sessions, user) as db:
        core = await core_page(db, keyring, user)
    assert core is not None and set(core.facts) == {ids[0]}
    assert "Bandipur" not in core.text


async def test_a_fact_filed_under_money_leaves_the_page_in_every_prompt(
    sessions: Sessions, keyring: Keyring
) -> None:
    """The area filer files a fact the extractor left in no area: under money it is
    kept off the pages as any money fact is, so core.md drops it."""
    user, ids = await _user(sessions, keyring, ASHA[0], _candidate(SELF, "rent", "15,000"))
    async with user_session(sessions, user) as db:
        assert await relabel(db, keyring, user, ids[1], "money")
        core = await core_page(db, keyring, user)
    assert core is not None and set(core.facts) == {ids[0]}


def test_a_health_or_money_fact_stays_off_the_pages_whatever_its_words() -> None:
    """ADR 0034: a health or money fact stays out of the pages in every prompt. Its words
    need not say so ("sees Dr. Sharma on Fridays", "rent Rs 15,000 a month"), and it keeps
    its sensitivity, so a note to the landlord may still use the rent."""
    for domain, predicate, value in [
        ("health", "sees", "Dr. Sharma on Fridays"),
        ("money", "rent", "Rs 15,000 a month"),
    ]:
        fact = FactContent(subject=SELF, predicate=predicate, value=value, domain=domain)
        assert fact.off_the_pages and fact.sensitivity == "low"
    assert not FactContent(subject=SELF, predicate="gym", value="Tuesdays").off_the_pages


async def test_the_page_in_every_prompt_has_a_budget_and_the_page_itself_stays_whole(
    sessions: Sessions, keyring: Keyring
) -> None:
    """core.md goes into every chat prompt and nothing bounded it: 405 lines for a person
    with 400 facts of their own (report 30, X3b). The prompt carries `CORE_LINES` of them:
    every rule and boundary, then who the person is, newest first, and it says how many
    more there are. The page the person reads is not cut."""
    told = [_candidate(SELF, f"studied topic {n}", f"course {n}") for n in range(70)]
    told += [_candidate(SELF, f"heard that {n}", f"rumour {n}", "world") for n in range(20)]
    rules = [_candidate(SELF, f"never {n}", f"call before {n} am", "rule") for n in range(3)]
    goal = _candidate(SELF, "goal this month", "Finish the grant report", "goal_context")
    user, ids = await _user(sessions, keyring, *told, *rules, goal)
    pages = await _pages(sessions, keyring, user)
    assert pages["core.md"].count("\n- ") == 94  # the person's page holds all of it
    async with user_session(sessions, user) as db:
        core = await core_page(db, keyring, user)
    assert core is not None
    shown = [line for line in core.text.splitlines() if line.startswith("[")]
    assert len(shown) == len(core.facts) == CORE_LINES
    assert all(f"never {n}: call before {n} am" in core.text for n in range(3))  # every rule
    assert "goal this month: Finish the grant report" not in core.text  # after who they are
    assert "studied topic 69: course 69" in core.text  # the newest of who they are
    assert "studied topic 0: course 0" not in core.text and "rumour" not in core.text
    assert "## Goals" not in core.text and "## Other things" not in core.text  # no bare heading
    assert core.text.endswith(MORE.format(n=94 - CORE_LINES))
    # Only a fact the prompt showed can be cited from the page.
    assert set(core.facts) == {i for i in ids if f"[{i}]" in core.text}
    # Under the budget the page reads as it always did, with nothing said about more.
    few, _ = await _user(sessions, keyring, *ASHA)
    async with user_session(sessions, few) as db:
        small = await core_page(db, keyring, few)
    assert small is not None and "more things" not in small.text and "## Goals" in small.text


def test_rules_and_boundaries_are_never_cut_from_the_prompt() -> None:
    kinds = {uuid7(): "rule" for _ in range(CORE_LINES + 5)} | {uuid7(): "biographical"}
    kept = within_budget(kinds)
    assert {kinds[i] for i in kept} == {"rule"} and len(kept) == CORE_LINES + 5


async def test_pages_are_sealed_names_and_all(
    sessions: Sessions, keyring: Keyring, owner_engine: AsyncEngine
) -> None:
    user, _ = await _user(sessions, keyring, _candidate("Kumari Pradhan", "is", "my mentor"))
    await _pages(sessions, keyring, user)
    async with owner_engine.connect() as connection:
        rows = await connection.execute(text("SELECT * FROM pages WHERE user_id = :u"), {"u": user})
        stored = b"".join(str(v).encode() for row in rows for v in row)
    assert (
        stored and b"Kumari" not in stored and b"kumari" not in stored and b"mentor" not in stored
    )


async def test_sensitive_and_expired_facts_stay_out_of_pages(
    sessions: Sessions, keyring: Keyring
) -> None:
    yesterday = datetime.now(UTC) - timedelta(days=1)
    user, _ = await _user(
        sessions,
        keyring,
        _candidate(SELF, "name", "Asha"),
        _candidate(SELF, "diagnosis", "anxiety", sensitivity="high"),
        _candidate(SELF, "staying in", "Pokhara", valid_to=yesterday),
    )
    core = (await _pages(sessions, keyring, user))["core.md"]
    assert "Asha" in core and "anxiety" not in core and "Pokhara" not in core


def _stored(fact_id: UUID, predicate: str, value: str, subject: UUID) -> StoredFact:
    row = Fact(id=fact_id, kind="biographical", status="active", subject_entity_id=subject)
    return StoredFact(row, FactContent(subject="x", predicate=predicate, value=value))


def test_each_life_area_with_facts_gets_a_page_but_health_and_money() -> None:
    """Report 53 section 5, layer 2: one page per life area, about the person and about
    others, with a fixed anchor each; health and money have no page."""
    gita = uuid7()

    def filed(predicate: str, value: str, domain: str, subject: UUID | None = None) -> StoredFact:
        row = Fact(id=uuid7(), kind="biographical", status="active", subject_entity_id=subject)
        content = FactContent(subject="x", predicate=predicate, value=value, domain=domain)
        return StoredFact(row, content)

    drafts = draft_pages(
        [
            filed("works at", "Daraz", "work"),
            filed("works at", "Himal Bank", "work", gita),
            filed("blood pressure", "runs high", "health"),
            filed("rent", "25,000", "money"),
            filed("name", "Asha", "general"),
        ],
        {gita: ("person", "Gita")},
        datetime.now(UTC),
    )
    by_path = {d.path: d for d in drafts}
    assert "areas/work.md" in by_path and len([p for p in by_path if p.startswith("areas/")]) == 1
    work = by_path["areas/work.md"]
    assert work.kind == "area" and work.anchor is None and work.area == "work"
    assert work.markdown == "# Work\n\n- Gita: works at: Himal Bank\n- works at: Daraz\n"
    areas = "".join(d.markdown for d in drafts if d.kind == "area")
    assert "runs high" not in areas and "25,000" not in areas
    assert "- areas/work.md: 2 facts" in by_path["index.md"].markdown


def test_two_people_with_one_name_get_two_pages() -> None:
    first, second = uuid7(), uuid7()
    drafts = draft_pages(
        [
            _stored(uuid7(), "lives in", "Pokhara", first),
            _stored(uuid7(), "lives in", "Butwal", second),
        ],
        {first: ("person", "Ram"), second: ("person", "Ram")},
        datetime.now(UTC),
    )
    paths = [d.path for d in drafts]
    assert (
        paths[0] == "people/ram.md" and paths[1].startswith("people/ram-") and len(set(paths)) == 3
    )


async def test_recompiling_changes_only_what_changed(sessions: Sessions, keyring: Keyring) -> None:
    user, _ = await _user(sessions, keyring, *ASHA)
    await _pages(sessions, keyring, user)
    async with user_session(sessions, user) as db:
        before = {(p.kind, p.anchor): p.version for p in await db.scalars(select(Page))}
        assert await compile_pages(db, keyring, user) == Compiled()
        await remember(db, keyring, user, _candidate("Sita", "lives in", "Lalitpur"), actor="user")
        compiled = await compile_pages(db, keyring, user)
        after = {(p.kind, p.anchor): p.version for p in await db.scalars(select(Page))}
    assert {kind for key, kind in ((k, k[0]) for k in after) if after[key] != before[key]} == {
        "entity",
        "index",
    }
    # One line added to Sita's page, and her index line "2 facts" became "3 facts".
    assert compiled == Compiled(changed=2, removed=0, lines=3)


async def test_two_compiles_of_one_persons_pages_at_once_do_not_collide(
    sessions: Sessions, keyring: Keyring
) -> None:
    """The capture workflow compiles the pages while a screen reads them, which compiles them
    too: both found no page and both added it, and the second was refused by the database,
    which the person saw as a failed request."""
    user, _ = await _user(sessions, keyring, *ASHA)

    async def compiled() -> Compiled:
        async with user_session(sessions, user) as db:
            return await compile_pages(db, keyring, user)

    first, second, third, *_ = await asyncio.gather(*(compiled() for _ in range(8)))
    assert sorted(c.changed for c in (first, second, third))[:2] == [0, 0]  # one wrote them
    async with user_session(sessions, user) as db:
        kinds = list(await db.scalars(select(Page.kind).where(Page.user_id == user)))
    assert kinds.count("core") == 1


async def test_a_forgotten_fact_leaves_the_pages_at_once(
    sessions: Sessions, keyring: Keyring
) -> None:
    user, ids = await _user(sessions, keyring, *ASHA)
    await _pages(sessions, keyring, user)
    async with user_session(sessions, user) as db:
        assert await forget(db, user, ids[0])
        # The trigger dropped every page citing the fact, in the same transaction.
        left = {p.kind for p in await db.scalars(select(Page))}
        assert left == {"style", "routines", "entity"}
        core = await core_page(db, keyring, user)
    assert core is not None and "Asha" not in core.text and "grant report" in core.text


async def test_a_correction_shows_in_the_pages_at_once(
    sessions: Sessions, keyring: Keyring
) -> None:
    user, ids = await _user(sessions, keyring, *ASHA)
    await _pages(sessions, keyring, user)
    async with user_session(sessions, user) as db:
        await correct(db, keyring, user, ids[5], "14 October")
        await correct(db, keyring, user, ids[0], "Asha Rai")
        core = await core_page(db, keyring, user)  # what the next conversation sees
    assert core is not None and "Asha Rai" in core.text and "name: Asha\n" not in core.text
    pages = await _pages(sessions, keyring, user)
    assert "- birthday: 14 October" in pages["people/sita.md"]
    assert "12 October" not in "".join(pages.values())


async def test_deleting_a_dump_takes_its_facts_out_of_the_pages(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    async with user_session(sessions, user) as db:
        event = await append_event(
            db, keyring, user, source="app", trust="user_direct", text="Ram lives in Pokhara."
        )
        await remember(
            db, keyring, user, _candidate("Ram", "lives in", "Pokhara", event=event), actor="user"
        )
    assert "people/ram.md" in await _pages(sessions, keyring, user)
    async with user_session(sessions, user) as db:
        await delete_event(db, user, event)
    assert await _pages(sessions, keyring, user) == {
        "log.md": "# Log\n\nNo consolidation has run yet.\n"
    }


async def test_pages_follow_row_level_security(sessions: Sessions, keyring: Keyring) -> None:
    owner, _ = await _user(sessions, keyring, *ASHA)
    await _pages(sessions, keyring, owner)
    stranger = await create_account(sessions, keyring)
    async with user_session(sessions, stranger) as db:
        assert await db.scalar(select(func.count()).select_from(Page)) == 0


async def test_a_night_runs_once_and_records_counts_only(
    sessions: Sessions, keyring: Keyring
) -> None:
    user, _ = await _user(sessions, keyring, *ASHA)
    day = date(2026, 9, 29)
    run = await consolidate(sessions, keyring, user, day)
    assert run is not None and run.pages_changed == 5 and run.conflicts == 0
    assert await consolidate(sessions, keyring, user, day) is None
    async with user_session(sessions, user) as db:
        rows = list(await db.scalars(select(ConsolidationRun)))
    assert len(rows) == 1 and rows[0].finished_at is not None and rows[0].lines_changed > 0
    log = (await _pages(sessions, keyring, user))["log.md"]
    assert log.startswith("# Log\n\n- 2026-09-29: 5 pages updated")


async def test_a_night_counts_orphans_and_expired_facts(
    sessions: Sessions, keyring: Keyring
) -> None:
    past = datetime.now(UTC) - timedelta(hours=1)
    user, ids = await _user(
        sessions,
        keyring,
        _candidate(SELF, "staying in", "Pokhara", valid_to=past),
        _candidate("Hari", "is", "a friend", "relationship"),
    )
    async with user_session(sessions, user) as db:
        await forget(db, user, ids[1])  # Hari's entity stays, with nothing about him
    run = await consolidate(sessions, keyring, user, date(2026, 9, 30))
    assert run is not None and (run.facts_expired, run.orphans) == (1, 1)


def _row(**changes: object) -> RosterRow:
    base = {
        "user_id": UUID(int=0),  # slot 0: the window opens at 02:00
        "timezone": KTM,
        "last_activity": datetime(2026, 9, 28, 12, 0, tzinfo=UTC),
        "last_run_day": None,
        "last_run_at": None,
    }
    return RosterRow(**(base | changes))  # pyright: ignore[reportArgumentType]


@pytest.mark.parametrize(
    ("local", "changes", "due"),
    [
        ("2026-09-29T02:10", {}, True),
        ("2026-09-29T01:59", {}, False),  # before the night window
        ("2026-09-29T05:00", {}, False),  # after it
        ("2026-09-29T02:10", {"last_activity": None}, False),  # never did anything
        ("2026-09-29T02:10", {"last_run_day": date(2026, 9, 29)}, False),  # already ran
        (
            "2026-09-29T02:10",
            {
                "last_run_day": date(2026, 9, 28),
                "last_run_at": datetime(2026, 9, 28, 13, tzinfo=UTC),
            },
            False,  # nothing happened since the last run
        ),
        ("2026-09-29T02:10", {"user_id": UUID(int=60)}, False),  # this user's slot is 03:00
        ("2026-09-29T03:05", {"user_id": UUID(int=60)}, True),
    ],
)
def test_due_night(local: str, changes: dict[str, object], due: bool) -> None:
    from zoneinfo import ZoneInfo

    now = datetime.fromisoformat(local).replace(tzinfo=ZoneInfo(KTM))
    assert (due_night(_row(**changes), now) == date(2026, 9, 29)) is due


async def test_the_roster_returns_activity_times_not_content(
    sessions: Sessions, keyring: Keyring
) -> None:
    user, _ = await _user(sessions, keyring, *ASHA)
    await consolidate(sessions, keyring, user, date(2026, 10, 1))
    row = next(r for r in await roster(sessions) if r.user_id == user)
    assert row.timezone == KTM and row.last_run_day == date(2026, 10, 1)
    assert row.last_activity is not None and row.last_run_at is not None
