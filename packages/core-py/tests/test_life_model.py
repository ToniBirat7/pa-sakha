"""The life model's storage rules (ADR 0024, #114): a goal hierarchy that stays one user's and
never loops, and facts that record when Sakha stopped believing them."""

from datetime import UTC, datetime
from functools import partial
from uuid import UUID, uuid7
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.agent.guard import Guard, pending_actions, settle
from pa_sakha_core.agent.policy import Session
from pa_sakha_core.agent.tools import user_tools
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.events import append_event
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Fact, Item, Page
from pa_sakha_core.db.session import user_session
from pa_sakha_core.dump.extract import ItemContent, load_items
from pa_sakha_core.life import (
    LifeRuleError,
    add_life_item,
    ancestors,
    check_parent,
    check_recurrence,
    subtree,
)
from pa_sakha_core.memory.gate import Candidate, FactContent
from pa_sakha_core.memory.pages import read_pages, render_recent
from pa_sakha_core.memory.store import Sealer, StoredFact, remember

Sessions = async_sessionmaker[AsyncSession]


def _item(user: UUID, kind: str, parent: UUID | None = None, **extra: object) -> Item:
    return Item(id=uuid7(), user_id=user, kind=kind, parent_id=parent, content=b"sealed", **extra)


async def _add(sessions: Sessions, user: UUID, *items: Item) -> None:
    async with user_session(sessions, user) as session:
        session.add_all(items)


async def test_a_goal_owns_projects_and_tasks(sessions: Sessions, keyring: Keyring) -> None:
    user = await create_account(sessions, keyring)
    vision = _item(user, "vision")
    goal = _item(user, "goal", vision.id, progress=40)
    project = _item(user, "project", goal.id)
    task = _item(user, "task", project.id)
    await _add(sessions, user, vision, goal, project, task)
    async with user_session(sessions, user) as session:
        rows = (await session.execute(select(Item.id, Item.parent_id))).all()
        parents = {row.id: row.parent_id for row in rows}
    expected = {vision.id: None, goal.id: vision.id, project.id: goal.id, task.id: project.id}
    assert parents == expected


async def test_a_parent_must_be_the_same_users_item(sessions: Sessions, keyring: Keyring) -> None:
    mine, theirs = await create_account(sessions, keyring), await create_account(sessions, keyring)
    their_goal = _item(theirs, "goal")
    await _add(sessions, theirs, their_goal)
    with pytest.raises(DBAPIError, match="is not an item of the same user"):
        await _add(sessions, mine, _item(mine, "task", their_goal.id))


async def test_the_hierarchy_never_loops(sessions: Sessions, keyring: Keyring) -> None:
    user = await create_account(sessions, keyring)
    goal = _item(user, "goal")
    project = _item(user, "project", goal.id)
    task = _item(user, "task", project.id)
    await _add(sessions, user, goal, project, task)
    for child, parent in ((goal.id, task.id), (goal.id, goal.id)):
        with pytest.raises(DBAPIError, match="would be its own ancestor"):
            async with user_session(sessions, user) as session:
                await session.execute(update(Item).where(Item.id == child).values(parent_id=parent))


async def test_deleting_a_goal_keeps_its_children_at_the_top(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    goal = _item(user, "goal")
    task = _item(user, "task", goal.id)
    await _add(sessions, user, goal, task)
    async with user_session(sessions, user) as session:
        await session.delete(await session.get_one(Item, goal.id))
    async with user_session(sessions, user) as session:
        assert (await session.get_one(Item, task.id)).parent_id is None


async def test_progress_is_a_percentage(sessions: Sessions, keyring: Keyring) -> None:
    user = await create_account(sessions, keyring)
    with pytest.raises(DBAPIError, match="progress"):
        await _add(sessions, user, _item(user, "goal", progress=101))


async def test_a_superseded_fact_records_when_it_was_retired(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)

    def moved(city: str, event: UUID) -> Candidate:
        content = FactContent(subject="Hari", predicate="lives in", value=city)
        return Candidate(kind="biographical", content=content, trust="user_direct",
                         confidence=0.9, evidence_event_ids=(event,))  # fmt: skip

    async with user_session(sessions, user) as session:
        event = await append_event(
            session, keyring, user, source="app", trust="user_direct", text="Hari moved."
        )
        await remember(session, keyring, user, moved("Butwal", event), actor="extractor")
    async with user_session(sessions, user) as session:
        await remember(session, keyring, user, moved("Pokhara", event), actor="extractor")
    async with user_session(sessions, user) as session:
        facts = (await session.scalars(select(Fact).order_by(Fact.recorded_at))).all()
        old, new = facts
        assert (old.status, new.status) == ("superseded", "active")
        assert old.retired_at is not None and old.retired_at >= old.recorded_at
        assert new.retired_at is None
        # Believed again (a correction undone): no longer retired.
        await session.execute(update(Fact).where(Fact.id == old.id).values(status="active"))
        await session.refresh(old)
        assert old.retired_at is None


async def test_task_lists_leave_the_hierarchy_out(sessions: Sessions, keyring: Keyring) -> None:
    """A goal is not a task: lists, plans and weekly counts see only actionable kinds."""
    user = await create_account(sessions, keyring)
    async with user_session(sessions, user) as session:
        sealer = Sealer(session, keyring, user)
        for kind, title in (("goal", "Finish the thesis"), ("task", "Email the supervisor")):
            item_id = uuid7()
            content = await sealer.seal("items", item_id, ItemContent(title=title, quote=title))
            session.add(Item(id=item_id, user_id=user, kind=kind, content=content))
    async with user_session(sessions, user) as session:
        listed = await load_items(session, keyring, user)
    assert [(i.kind, c.title) for i, c in listed] == [("task", "Email the supervisor")]


def test_each_kind_sits_only_where_it_means_something() -> None:
    check_parent("goal", "vision")
    check_parent("task", "project")
    check_parent("note", "value")
    check_parent("vision", None)  # anything may stand alone
    for kind, parent in (("vision", "goal"), ("goal", "task"), ("project", "value")):
        with pytest.raises(LifeRuleError, match=f"a {kind} cannot sit under a {parent}"):
            check_parent(kind, parent)  # pyright: ignore[reportArgumentType]


def test_a_routine_repeats_at_most_daily() -> None:
    start = datetime(2026, 10, 1, tzinfo=UTC)
    assert check_recurrence("rrule:freq=weekly;byday=mo,we,fr", start) == (
        "FREQ=WEEKLY;BYDAY=MO,WE,FR"
    )
    with pytest.raises(LifeRuleError, match="daily, weekly"):
        check_recurrence("FREQ=HOURLY", start)
    with pytest.raises(LifeRuleError, match="not a recurrence rule"):
        check_recurrence("every monday", start)


async def test_a_goal_subtree_and_a_tasks_ancestors_are_one_read_each(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    vision = _item(user, "vision")
    goal = _item(user, "goal", vision.id)
    project = _item(user, "project", goal.id)
    task = _item(user, "task", project.id)
    other = _item(user, "goal")
    await _add(sessions, user, vision, goal, project, task, other)
    async with user_session(sessions, user) as session:
        under = {i.id for i in await subtree(session, goal.id)}
        above = [i.id for i in await ancestors(session, task.id)]
    assert under == {goal.id, project.id, task.id}
    assert above == [project.id, goal.id, vision.id]


async def test_goals_through_the_chat_tools(sessions: Sessions, keyring: Keyring) -> None:
    """The model reads the outline for ids, adds under the right parent, and is told why a
    placement is refused; tasks can serve a project."""
    user = await create_account(sessions, keyring)
    tools = {t.name: t for t in user_tools(sessions, keyring, user, "Asia/Kathmandu")}

    async def call(name: str, **args: object) -> str:
        tool = tools[name]
        return await tool.run(tool.args.model_validate(args))

    assert await call("list_goals") == "No vision, values or goals yet."

    def added(reply: str) -> UUID:
        return UUID(reply.removeprefix("Added [item ").removesuffix("]."))

    goal = added(await call("add_goal", kind="goal", title="Finish the thesis",
                            why="to graduate", target="2026-12-15"))  # fmt: skip
    # The same goal said again within minutes is one goal, however it is spaced or cased.
    assert await call("add_goal", kind="goal", title="finish the  Thesis") == (
        f"Already in the outline: [item {goal}]."
    )
    project = added(await call("add_goal", kind="project", title="Chapter 3", parent_id=goal))
    await call("add_goal", kind="routine", title="Write two hours", parent_id=goal,
               recurrence="FREQ=WEEKLY;BYDAY=MO,WE,FR")  # fmt: skip
    added(await call("add_item", title="Run the bootstrap", parent_id=project))
    outline_text = await call("list_goals")
    assert f"[item {goal}] goal: Finish the thesis (by 2026-12-15)" in outline_text
    assert f"  [item {project}] project: Chapter 3" in outline_text
    assert "routine: Write two hours (FREQ=WEEKLY;BYDAY=MO,WE,FR)" in outline_text
    assert "Run the bootstrap" not in outline_text  # tasks stay in list_items
    refused = await call("add_goal", kind="vision", title="Live well", parent_id=project)
    assert refused == "Not added: a vision cannot sit under a project."
    assert (await call("add_goal", kind="goal", title="x", recurrence="FREQ=DAILY")) == (
        "Not added: only a routine repeats."
    )
    async with user_session(sessions, user) as session:
        assert {i.id for i in await subtree(session, goal)} >= {goal, project}


async def test_a_step_sakha_suggests_waits_for_the_person(
    sessions: Sessions, keyring: Keyring
) -> None:
    """Sakha's own idea of a step never enters the hierarchy by itself (ADR 0024): it becomes
    a card, a step that could not be added is refused before a card is made, and the step is
    added when the person approves it."""
    user = await create_account(sessions, keyring)
    now = datetime(2026, 10, 1, 3, 15, tzinfo=UTC)
    tools = user_tools(sessions, keyring, user, "Asia/Kathmandu", now=now)
    by_name = {t.name: t for t in tools}

    async def add(**args: object) -> UUID:
        tool = by_name["add_goal"]
        reply = await tool.run(tool.args.model_validate(args))
        return UUID(reply.removeprefix("Added [item ").removesuffix("]."))

    goal = await add(kind="goal", title="Finish the thesis", target="2026-12-15")
    project = await add(kind="project", title="Chapter 3", parent_id=goal)
    guard = Guard(tools, sessions, keyring, user, Session(tools=frozenset(by_name)))

    async def suggest(parent: UUID = goal, **args: object) -> tuple[str, str]:
        outcome = await guard.call("suggest_step", {"parent_id": str(parent), **args})
        return outcome.status, outcome.reason

    draft = await guard.call(
        "suggest_step",
        {"parent_id": str(goal), "kind": "milestone", "title": "Full draft to the supervisor",
         "by": "2026-11-15"},
    )  # fmt: skip
    assert draft.status == "pending" and draft.approval_id is not None
    assert draft.reason == "Sakha's own suggestion: it is added when you approve"
    async with user_session(sessions, user) as db:
        assert {i.id for i in await subtree(db, goal)} == {goal, project}  # nothing added yet
        (card,) = await pending_actions(db, keyring, user)
    # The card says the goal in words; the id stays what will run.
    assert card.args["parent_id"] == str(goal)
    assert card.names == {"parent_id": "goal: Finish the thesis"}

    def refused(why: str) -> tuple[str, str]:
        return "denied", why

    assert await suggest(kind="project", title="chapter 3.") == refused("already under it")
    assert await suggest(kind="milestone", title="Full draft to the supervisor!") == refused(
        "already suggested and waiting for the user"
    )
    assert await suggest(title="Submit", by="2027-01-10") == refused(
        "later than what it serves, which is meant for 2026-12-15"
    )
    assert await suggest(title="Pick a topic", by="2026-09-01") == refused("that date has passed")
    assert await suggest(title="Read papers", by="soon") == refused("not a date")
    assert await suggest(project, kind="project", title="Section 3.1") == refused(
        "a project cannot sit under a project"
    )
    assert await suggest(title="Write daily", recurrence="FREQ=DAILY") == refused(
        "only a routine repeats"
    )
    assert await suggest(uuid7(), title="Anything") == refused("no such open goal or project")
    step = {"parent_id": str(project), "title": "Outline section 3.1", "by": "2026-10-10"}
    task = await guard.call("suggest_step", step)
    assert task.status == "pending" and task.approval_id is not None

    done = await settle(tools, sessions, keyring, user, draft.approval_id, approve=True)
    assert done.status == "executed"
    await settle(tools, sessions, keyring, user, task.approval_id, approve=True)
    async with user_session(sessions, user) as db:
        under = {i.kind: i for i in await subtree(db, goal) if i.id not in (goal, project)}
    assert set(under) == {"milestone", "task"}
    assert under["milestone"].parent_id == goal
    assert under["milestone"].target_at == datetime(2026, 11, 14, 18, 15, tzinfo=UTC)
    assert under["task"].parent_id == project
    assert under["task"].due_at == datetime(2026, 10, 9, 18, 15, tzinfo=UTC)

    # After a crisis turn nothing is suggested either.
    paused = Guard(tools, sessions, keyring, user, Session(tools=frozenset(by_name), crisis=True))
    held = await paused.call("suggest_step", {"parent_id": str(goal), "title": "Rest"})
    assert (held.status, held.reason) == ("denied", "crisis mode: actions are paused")


async def test_vision_and_goal_pages_follow_the_hierarchy(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    now = datetime(2026, 10, 1, 3, 15, tzinfo=UTC)
    async with user_session(sessions, user) as db:
        add = partial(add_life_item, db, keyring, user, now=now)
        await add("vision", "A calm, useful life in Kathmandu")
        await add("value", "Honesty")
        goal = await add("goal", "Finish the thesis", why="To graduate this year",
                         target_at=datetime(2026, 12, 14, 18, 15, tzinfo=UTC))  # fmt: skip
        project = await add("project", "Chapter 3", parent_id=goal)
        await add("routine", "Write two hours", parent_id=goal, recurrence="FREQ=DAILY")
        sealer = Sealer(db, keyring, user)
        task = uuid7()
        content = ItemContent(title="Run the bootstrap", quote="Run the bootstrap")
        db.add(Item(id=task, user_id=user, kind="task", parent_id=project,
                    due_at=datetime(2026, 10, 1, 18, 15, tzinfo=UTC),
                    content=await sealer.seal("items", task, content)))  # fmt: skip
    async with user_session(sessions, user) as db:
        pages = {p.path: p for p in await read_pages(db, keyring, user)}
    vision = pages["vision.md"]
    assert "## Goals\n- Finish the thesis (by 2026-12-14)" in vision.markdown  # UTC, no zone set
    assert "## Values\n- Honesty" in vision.markdown and goal in vision.cites
    thesis = pages["goals/finish-the-thesis.md"].markdown
    for line in ("## Why\n- To graduate this year", "## Projects\n- Chapter 3",
                 "## Routines\n- Write two hours (FREQ=DAILY)",
                 "## Next actions\n- Run the bootstrap (due 2026-10-01)"):  # fmt: skip
        assert line in thesis
    async with user_session(sessions, user) as db:  # done: gone from next actions
        await db.execute(update(Item).where(Item.id == task).values(status="done"))
    async with user_session(sessions, user) as db:
        pages = {p.path: p for p in await read_pages(db, keyring, user)}
    assert "Run the bootstrap" not in pages["goals/finish-the-thesis.md"].markdown
    async with user_session(sessions, user) as db:  # the goal goes, and its page with it
        await db.execute(delete(Item).where(Item.id == goal))
        assert (
            await db.scalar(select(func.count()).select_from(Page).where(Page.kind == "goal")) == 0
        )
    async with user_session(sessions, user) as db:
        paths = {p.path for p in await read_pages(db, keyring, user)}
    assert "goals/finish-the-thesis.md" not in paths and "vision.md" in paths


def test_recent_is_a_dated_log_in_the_users_own_days() -> None:
    zone, now = ZoneInfo("Asia/Kathmandu"), datetime(2026, 10, 1, 3, 15, tzinfo=UTC)
    user = uuid7()

    def item(title: str, created: datetime, status: str = "open") -> tuple[Item, ItemContent]:
        row = Item(id=uuid7(), user_id=user, kind="task", status=status, created_at=created,
                   updated_at=now, content=b"")  # fmt: skip
        return row, ItemContent(title=title, quote=title)

    def fact(value: str, recorded: datetime, sensitivity: str = "low") -> StoredFact:
        row = Fact(id=uuid7(), user_id=user, kind="biographical", recorded_at=recorded)
        content = FactContent(subject="Hari", predicate="lives in", value=value,
                              sensitivity=sensitivity)  # pyright: ignore[reportArgumentType]  # fmt: skip
        return StoredFact(row, content)

    items = [
        item("Pay the bill", datetime(2026, 9, 30, 20, 0, tzinfo=UTC), status="done"),  # 1 Oct
        item("Old chore", datetime(2026, 9, 1, tzinfo=UTC)),  # outside two weeks
    ]
    facts = [fact("Pokhara", datetime(2026, 9, 29, 6, 0, tzinfo=UTC)),
             fact("a clinic", datetime(2026, 9, 29, 7, 0, tzinfo=UTC), "high")]  # fmt: skip
    rendered = render_recent(items, facts, zone, now)
    assert rendered is not None
    markdown, cites = rendered
    assert markdown == (
        "# Recent\n\n## 2026-10-01 (Thursday)\n- Added task: Pay the bill\n- Done: Pay the bill\n"
        "\n## 2026-09-29 (Tuesday)\n- Learned Hari: lives in Pokhara\n"
    )
    assert set(cites) == {items[0][0].id, facts[0].row.id}
    assert render_recent([], [], zone, now) is None
