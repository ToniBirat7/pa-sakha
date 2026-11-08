import asyncio
from datetime import UTC, date, datetime, time, timedelta
from functools import partial
from typing import Any
from uuid import UUID, uuid7
from zoneinfo import ZoneInfo

import pytest
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    ToolCallPart,
    UserPromptPart,
)
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core import rituals
from pa_sakha_core.chat import MessageContent
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import DailyRitual, Item, Message, Nudge, Question, UserSettings
from pa_sakha_core.db.session import user_session
from pa_sakha_core.dump.extract import ItemContent
from pa_sakha_core.llm.registry import Endpoint, load_registry
from pa_sakha_core.llm.router import MissingApiKeyError, Router
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.memory.store import Sealer
from pa_sakha_core.questions import open_questions
from pa_sakha_core.rituals import (
    PLAN_ITEMS,
    Priority,
    RitualContent,
    RosterRow,
    deliver_reminder,
    due_reminders,
    due_rituals,
    fallback_plan,
    keep_today,
    may_nudge,
    plannable,
    roster,
    run_ritual,
)
from pa_sakha_core.settings import Settings

Sessions = async_sessionmaker[AsyncSession]
KTM = "Asia/Kathmandu"
ROW = RosterRow(uuid7(), KTM, time(7, 30), time(21, 0), 6)
DAY = date(2026, 9, 26)  # a Saturday


def _at(local: str) -> datetime:
    """A Kathmandu wall-clock time on DAY (or the next day with "+1 ") as UTC."""
    day = DAY + timedelta(days=1) if local.startswith("+1 ") else DAY
    clock = time.fromisoformat(local.removeprefix("+1 "))
    return datetime.combine(day, clock, ZoneInfo(KTM)).astimezone(UTC)


def test_rituals_fall_due_in_local_time_with_a_catch_up_window() -> None:
    assert _at("07:30") == datetime(2026, 9, 26, 1, 45, tzinfo=UTC)  # UTC+5:45
    assert due_rituals(ROW, _at("07:29")) == []
    assert due_rituals(ROW, _at("07:30")) == [("morning", DAY)]
    assert due_rituals(ROW, _at("11:29")) == [("morning", DAY)]
    assert due_rituals(ROW, _at("11:31")) == []
    assert due_rituals(ROW, _at("21:05")) == [("evening", DAY)]
    # After midnight, yesterday's evening check-in can still catch up.
    assert due_rituals(ROW, _at("+1 00:30")) == [("evening", DAY)]
    # A 05:00 morning in Kathmandu is 23:15 UTC the day before: days must be local.
    early = RosterRow(ROW.user_id, KTM, time(5, 0), time(21, 0), 6)
    assert due_rituals(early, _at("05:10")) == [("morning", DAY)]
    # Sunday (weekday 6) evening is the weekly review instead.
    assert due_rituals(ROW, _at("+1 21:00")) == [("weekly", DAY + timedelta(days=1))]


class Planner:
    def __init__(self, choose: list[dict[str, Any]] | None = None) -> None:
        self.choose, self.calls, self.prompts = choose or [], 0, list[str]()

    def model(self, endpoint: Endpoint) -> Model:
        def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            self.prompts += [
                p.content
                for m in messages
                if isinstance(m, ModelRequest)
                for p in m.parts
                if isinstance(p, UserPromptPart) and isinstance(p.content, str)
            ]
            self.calls += 1
            out = {"priorities": self.choose}
            return ModelResponse(
                parts=[ToolCallPart(info.output_tools[0].name, out)], model_name=endpoint.model
            )

        return FunctionModel(respond, model_name=endpoint.model)


def _runtime(sessions: Sessions, build: Any) -> LlmRuntime:
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    return LlmRuntime(Router(load_registry(), settings, build), sessions)


async def _user(sessions: Sessions, keyring: Keyring, **settings: Any) -> UUID:
    user = await create_account(sessions, keyring)
    async with user_session(sessions, user) as db:
        db.add(UserSettings(user_id=user, timezone=KTM, **settings))
    return user


async def _item(
    sessions: Sessions, keyring: Keyring, user: UUID, title: str, **values: Any
) -> UUID:
    item_id = uuid7()
    async with user_session(sessions, user) as db:
        sealer = Sealer(db, keyring, user)
        content = ItemContent(title=title, quote=title)
        db.add(
            Item(
                id=item_id,
                user_id=user,
                kind=values.pop("kind", "task"),
                content=await sealer.seal("items", item_id, content),
                **values,
            )
        )
    return item_id


async def _rituals(
    sessions: Sessions, keyring: Keyring, user: UUID
) -> list[tuple[str, RitualContent]]:
    async with user_session(sessions, user) as db:
        sealer = Sealer(db, keyring, user)
        return [
            (r.kind, await sealer.open(RitualContent, "rituals", r.id, r.content))
            for r in await db.scalars(select(DailyRitual).order_by(DailyRitual.created_at))
        ]


async def _messages(sessions: Sessions, user: UUID) -> list[str]:
    async with user_session(sessions, user) as db:
        return list(await db.scalars(select(Message.kind).order_by(Message.created_at)))


async def test_a_plan_made_in_the_evening_does_not_say_good_morning(
    sessions: Sessions, keyring: Keyring
) -> None:
    # The first plan comes with sign-up, whatever the hour.
    user = await _user(sessions, keyring)
    runtime = _runtime(sessions, Planner([]).model)
    await run_ritual(runtime, sessions, keyring, user, "morning", DAY, _at("18:22"))
    ((_, plan),) = await _rituals(sessions, keyring, user)
    assert plan.text.startswith("Good evening. Nothing is on your list yet")


async def test_the_morning_plan_picks_real_items_once(sessions: Sessions, keyring: Keyring) -> None:
    user = await _user(sessions, keyring)
    rent = await _item(sessions, keyring, user, "Pay rent", due_at=_at("18:00"))
    call = await _item(sessions, keyring, user, "Call Sita")
    planner = Planner(
        [
            # Items are named by the short refs the prompt shows, never by row ids (X3).
            {"item_id": "r1", "title": "ignored", "why": "due today"},
            {"item_id": "r9", "title": "Invented item", "why": "made up"},
            {"item_id": "r2", "title": "x", "why": "overdue"},
        ]
    )
    runtime = _runtime(sessions, planner.model)
    made = await run_ritual(runtime, sessions, keyring, user, "morning", DAY, _at("07:31"))
    again = await run_ritual(runtime, sessions, keyring, user, "morning", DAY, _at("07:36"))
    assert made is not None and again is None and planner.calls == 1
    ((kind, plan),) = await _rituals(sessions, keyring, user)
    assert kind == "morning"
    assert [(p.item_id, p.title) for p in plan.priorities] == [
        (rent, "Pay rent"),
        (call, "Call Sita"),
    ]
    assert plan.text.startswith("Good morning. Your plan for today:\n1. Pay rent (due today)")
    assert (
        "[r1] task: Pay rent" in planner.prompts[0] and "[r2] task: Call Sita" in planner.prompts[0]
    )
    assert str(rent) not in planner.prompts[0] and str(call) not in planner.prompts[0]
    assert await _messages(sessions, user) == ["ritual:morning"]


async def test_whatever_the_model_picks_what_is_due_today_leads_the_plan(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await _user(sessions, keyring)
    rice = await _item(sessions, keyring, user, "Buy rice")
    sita = await _item(sessions, keyring, user, "Call Sita")
    idea = await _item(sessions, keyring, user, "An idea for the talk", kind="note")
    await _item(sessions, keyring, user, "Pay rent", due_at=_at("18:00"))
    taxes = await _item(sessions, keyring, user, "File taxes", due_at=_at("09:00"))
    planner = Planner(
        [
            {"item_id": str(idea), "title": "x", "why": "interesting"},  # a note is no plan
            {"item_id": str(rice), "title": "x", "why": "an easy win"},
            {"item_id": str(taxes), "title": "x", "why": "the office closes at noon"},
            {"item_id": str(sita), "title": "x", "why": "overdue"},
        ][:3]
    )
    await run_ritual(
        _runtime(sessions, planner.model), sessions, keyring, user, "morning", DAY, _at("07:31")
    )
    ((_, plan),) = await _rituals(sessions, keyring, user)
    assert [(p.title, p.why) for p in plan.priorities] == [
        ("File taxes", "the office closes at noon"),  # the model's reason is kept
        ("Pay rent", "due today"),  # the model left it out
        ("Buy rice", "an easy win"),
    ]
    assert "An idea for the talk" not in planner.prompts[0]


async def test_a_reason_in_a_language_the_person_never_writes_in_is_left_out(
    sessions: Sessions, keyring: Keyring
) -> None:
    """Report 45 I5: 16 of 31 plans in Maya's six weeks gave reasons in Spanish, German, Swedish
    or Chinese. The line keeps its title and loses only the reason."""
    user = await _user(sessions, keyring)
    rice = await _item(sessions, keyring, user, "Buy rice")
    sita = await _item(sessions, keyring, user, "Call Sita")
    planner = Planner(
        [
            {"item_id": str(sita), "title": "x", "why": "Vencido desde el 5 de octubre."},
            {"item_id": str(rice), "title": "x", "why": "an easy win"},
        ]
    )
    await run_ritual(
        _runtime(sessions, planner.model), sessions, keyring, user, "morning", DAY, _at("07:31")
    )
    ((_, plan),) = await _rituals(sessions, keyring, user)
    assert [(p.title, p.why) for p in plan.priorities] == [
        ("Call Sita", ""),
        ("Buy rice", "an easy win"),
    ]


async def test_a_long_list_never_hides_what_is_due_behind_what_is_old(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await _user(sessions, keyring)
    for n in range(PLAN_ITEMS + 5):
        await _item(sessions, keyring, user, f"Old chore {n}")
    await _item(sessions, keyring, user, "Submit the visa form", due_at=_at("16:00"))
    planner = Planner()
    await run_ritual(
        _runtime(sessions, planner.model), sessions, keyring, user, "morning", DAY, _at("07:31")
    )
    listed = planner.prompts[0].split("Open items:\n")[1].split("\n\nCalendar")[0].splitlines()
    assert len(listed) == PLAN_ITEMS and "Submit the visa form" in listed[0]
    ((_, plan),) = await _rituals(sessions, keyring, user)
    assert plan.priorities[0].title == "Submit the visa form"


async def test_the_plan_knows_which_goal_a_task_serves(
    sessions: Sessions, keyring: Keyring
) -> None:
    """A task under a goal outranks a loose one, the nearest date above it first, and the
    plan says which goal it is for (B5, ADR 0024)."""
    user = await _user(sessions, keyring)
    add = partial(_item, sessions, keyring, user)
    await add("Buy rice")
    fit = await add("Run 10 km", kind="goal")
    thesis = await add("Finish the thesis", kind="goal", target_at=_at("12:00") + timedelta(80))
    chapter = await add("Chapter 3 to the supervisor", kind="milestone", parent_id=thesis,
                        target_at=_at("12:00") + timedelta(20))  # fmt: skip
    await add("Stretch", parent_id=fit)
    await add("Format the references", parent_id=thesis)
    await add("Rerun the bootstrap", parent_id=chapter)
    planner = Planner()  # picks nothing, so the order alone decides
    await run_ritual(
        _runtime(sessions, planner.model), sessions, keyring, user, "morning", DAY, _at("07:31")
    )
    listed = planner.prompts[0].split("Open items:\n")[1].split("\n\nCalendar")[0].splitlines()
    assert [line.split("task: ")[1] for line in listed] == [
        "Rerun the bootstrap, for Finish the thesis (by 2026-10-16)",
        "Format the references, for Finish the thesis (by 2026-12-15)",
        "Stretch, for Run 10 km",
        "Buy rice",
    ]
    ((_, plan),) = await _rituals(sessions, keyring, user)
    assert [(p.title, p.why) for p in plan.priorities] == [
        ("Rerun the bootstrap", "for Finish the thesis"),
        ("Format the references", "for Finish the thesis"),
        ("Stretch", "for Run 10 km"),
    ]


async def test_money_owed_to_the_user_is_not_planned_as_their_own_payment(
    sessions: Sessions, keyring: Keyring
) -> None:
    """A promise says who owes whom, to the model and in the plan (Maya's run: "Pay for the
    logo" was planned for her, when the client owed it to her)."""
    user = await _user(sessions, keyring)
    add = partial(_item, sessions, keyring, user, kind="commitment", due_at=_at("18:00"))
    await add("450 dollars for the logo", direction="they_owe")
    await add("Send Ram the photos", direction="i_owe")
    planner = Planner()
    await run_ritual(
        _runtime(sessions, planner.model), sessions, keyring, user, "morning", DAY, _at("07:31")
    )
    listed = planner.prompts[0].split("Open items:\n")[1].split("\n\nCalendar")[0]
    # The amount goes to the model as a handle (ADR 0034) and comes back in the plan.
    assert "owed to the user: [m1 money] for the logo" in listed
    assert "promise the user made: Send Ram the photos" in listed
    ((_, plan),) = await _rituals(sessions, keyring, user)
    assert [p.title for p in plan.priorities] == [
        "Owed to you: 450 dollars for the logo",
        "Send Ram the photos",
    ]


async def test_concurrent_sweeps_make_one_ritual(sessions: Sessions, keyring: Keyring) -> None:
    user = await _user(sessions, keyring)
    await _item(sessions, keyring, user, "Pay rent")
    runtime = _runtime(sessions, Planner().model)
    made = await asyncio.gather(
        *(
            run_ritual(runtime, sessions, keyring, user, "morning", DAY, _at("07:31"))
            for _ in range(4)
        )
    )
    assert sum(m is not None for m in made) == 1
    assert len(await _rituals(sessions, keyring, user)) == 1
    assert await _messages(sessions, user) == ["ritual:morning"]


async def test_without_a_model_or_for_personal_items_the_plan_uses_due_dates(
    sessions: Sessions, keyring: Keyring
) -> None:
    def no_keys(endpoint: Endpoint) -> Model:
        raise MissingApiKeyError(endpoint.provider)

    user = await _user(sessions, keyring)
    await _item(sessions, keyring, user, "Buy rice")
    await _item(sessions, keyring, user, "File taxes", due_at=_at("09:00"))
    await _item(sessions, keyring, user, "An idea", kind="note")
    await run_ritual(
        _runtime(sessions, no_keys), sessions, keyring, user, "morning", DAY, _at("07:31")
    )
    ((_, plan),) = await _rituals(sessions, keyring, user)
    assert [p.title for p in plan.priorities] == ["File taxes", "Buy rice"]

    personal = await _user(sessions, keyring)
    await _item(sessions, keyring, personal, "Therapy notes about the divorce")
    planner = Planner()
    await run_ritual(
        _runtime(sessions, planner.model), sessions, keyring, personal, "morning", DAY, _at("07:31")
    )
    assert planner.calls == 0  # no ZDR route: the personal title never reached a model


def test_the_fallback_plan_puts_today_before_old_slips() -> None:
    def item(title: str, due: datetime | None, kind: str = "task") -> tuple[Item, ItemContent]:
        return Item(id=uuid7(), kind=kind, due_at=due), ItemContent(title=title, quote=title)

    today_end = datetime.combine(DAY + timedelta(days=1), time(), ZoneInfo(KTM))
    items = [
        item("Office, a month ago", _at("10:00") - timedelta(days=30)),
        item("Buy rice", None),
        item("Report, due in three days", _at("12:00") + timedelta(days=3)),
        item("Yesterday's call", _at("10:00") - timedelta(days=1)),
        item("File taxes", _at("09:00")),
        item("An idea", None, kind="note"),
    ]
    plan = fallback_plan(items, today_end)
    assert [(p.title, p.why) for p in plan] == [
        ("File taxes", "due today"),
        ("Yesterday's call", "overdue"),
        ("Report, due in three days", "due soon"),
    ]
    assert [p.title for p in fallback_plan(items[:2], today_end)] == [
        "Buy rice",
        "Office, a month ago",
    ]
    # More due today than the plan has places: the earliest three, whatever was chosen.
    crowded = [item(f"Due at {h}", _at(f"{h:02d}:00")) for h in (15, 9, 12, 18)] + items[1:2]
    chosen = [Priority(item_id=crowded[4][0].id, title="Buy rice", why="quick")]
    kept = keep_today(chosen, plannable(crowded, today_end))
    assert [p.title for p in kept] == ["Due at 9", "Due at 12", "Due at 15"]


async def test_evening_follows_up_on_the_morning_and_weekly_counts(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await _user(sessions, keyring)
    rent = await _item(sessions, keyring, user, "Pay rent", due_at=_at("18:00"))
    call = await _item(sessions, keyring, user, "Call Sita", due_at=_at("12:00"))
    runtime = _runtime(sessions, Planner().model)  # returns no picks: the fallback plan is used
    await run_ritual(runtime, sessions, keyring, user, "morning", DAY, _at("07:31"))
    async with user_session(sessions, user) as db:
        await db.execute(update(Item).where(Item.id == call).values(status="done"))
    await run_ritual(runtime, sessions, keyring, user, "evening", DAY, _at("21:01"))
    sunday = DAY + timedelta(days=1)
    await run_ritual(runtime, sessions, keyring, user, "weekly", sunday, _at("+1 21:01"))
    rituals = dict(await _rituals(sessions, keyring, user))
    assert [p.item_id for p in rituals["evening"].priorities] == [rent]
    assert "Did these get done?\n1. Pay rent" in rituals["evening"].text
    assert "finished 1 item(s); 1 are still open" in rituals["weekly"].text


async def test_reminders_fire_once_per_due_time(sessions: Sessions, keyring: Keyring) -> None:
    user = await _user(sessions, keyring)
    item = await _item(sessions, keyring, user, "Take the bus pass", remind_at=_at("08:00"))
    await _item(sessions, keyring, user, "Later", remind_at=datetime.now(UTC) + timedelta(days=9))
    (due,) = [d for d in await due_reminders(sessions) if d.user_id == user]
    assert due.item_id == item
    assert await deliver_reminder(sessions, keyring, due)
    assert not await deliver_reminder(sessions, keyring, due)
    assert [d for d in await due_reminders(sessions) if d.user_id == user] == []
    snoozed = _at("09:00")
    async with user_session(sessions, user) as db:
        await db.execute(update(Item).where(Item.id == item).values(remind_at=snoozed))
    assert not await deliver_reminder(sessions, keyring, due)  # the old time is stale
    (again,) = [d for d in await due_reminders(sessions) if d.user_id == user]
    assert again.remind_at == snoozed and await deliver_reminder(sessions, keyring, again)
    assert await _messages(sessions, user) == ["reminder", "reminder"]


def test_a_reminder_found_late_says_the_time_it_was_for() -> None:
    """Found after the host slept: "Reminder: call the bank" at 21:00 read as due now."""
    from uuid import uuid4

    from pa_sakha_core.rituals import DueReminder, _late  # pyright: ignore[reportPrivateUsage]

    due = DueReminder(uuid4(), uuid4(), _at("09:00"), "Asia/Kathmandu")
    assert _late(due, _at("09:10")) == ""
    assert _late(due, _at("21:00")) == ", for 09:00"
    assert _late(due, _at("+1 08:00")) == f", for {DAY.day} {DAY:%b} 09:00"


async def test_unsolicited_nudges_respect_budget_quiet_hours_and_mutes(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await _user(sessions, keyring, nudge_budget=3)
    async with user_session(sessions, user) as db:
        assert await may_nudge(db, user, "birthday", _at("10:00"))
        assert not await may_nudge(db, user, "birthday", _at("23:00"))
        assert not await may_nudge(db, user, "birthday", _at("+1 06:00"))
        for kind in ("birthday", "birthday", "reminder", "reminder"):
            db.add(Nudge(id=uuid7(), user_id=user, kind=kind, local_day=DAY))
        await db.flush()
        assert await may_nudge(db, user, "birthday", _at("10:00"))  # reminders do not count
        db.add(Nudge(id=uuid7(), user_id=user, kind="relationship", local_day=DAY))
        await db.flush()
        assert not await may_nudge(db, user, "birthday", _at("10:00"))
        assert await may_nudge(db, user, "birthday", _at("+1 10:00"))
        settings = await db.get(UserSettings, user)
        assert settings is not None
        settings.muted = ["birthday"]
        await db.flush()
        assert not await may_nudge(db, user, "birthday", _at("+1 10:00"))


async def test_users_without_settings_get_no_rituals(sessions: Sessions, keyring: Keyring) -> None:
    user = await create_account(sessions, keyring)
    made = await run_ritual(
        _runtime(sessions, Planner().model), sessions, keyring, user, "morning", DAY, _at("07:31")
    )
    assert made is None
    assert user not in {r.user_id for r in await roster(sessions)}
    async with user_session(sessions, user) as db:
        assert await db.scalar(select(func.count()).select_from(DailyRitual)) == 0


async def _pending(
    sessions: Sessions, keyring: Keyring, user: UUID, value: str, sensitivity: str = "medium"
) -> UUID:
    from pa_sakha_core.memory.gate import Candidate, FactContent
    from pa_sakha_core.memory.store import remember

    content = FactContent(subject=value, predicate="birthday", value=value,
                          sensitivity=sensitivity)  # pyright: ignore[reportArgumentType]  # fmt: skip
    async with user_session(sessions, user) as db:
        outcome = await remember(
            db, keyring, user,
            Candidate(kind="biographical", content=content, trust="inferred", confidence=0.95),
            actor="extractor",
        )  # fmt: skip
    assert outcome.fact_id is not None
    return outcome.fact_id


async def test_the_evening_asks_about_unconfirmed_facts_at_most_twice(
    sessions: Sessions, keyring: Keyring
) -> None:
    from pa_sakha_core.rituals import asked_to_confirm

    user = await _user(sessions, keyring)
    facts = [await _pending(sessions, keyring, user, f"Kartik {n}") for n in (1, 2, 3, 4)]
    await _pending(sessions, keyring, user, "a diagnosis", "high")
    runtime = _runtime(sessions, Planner().model)
    asked: list[list[UUID]] = []
    for n in range(3):
        day = DAY + timedelta(days=n)
        at = datetime.combine(day, time(21, 1), ZoneInfo(KTM)).astimezone(UTC)
        await run_ritual(runtime, sessions, keyring, user, "evening", day, at)
        evenings = [c for k, c in await _rituals(sessions, keyring, user) if k == "evening"]
        asked.append(evenings[-1].confirm)
    assert asked == [facts[:3], facts[:3], facts[3:]]  # never the diagnosis
    last = [c for k, c in await _rituals(sessions, keyring, user) if k == "evening"][-1]
    assert "Did I get these right?\n1. Kartik 4: birthday Kartik 4" in last.text
    async with user_session(sessions, user) as db:
        hits = await asked_to_confirm(db, keyring, user, _at("+1 21:30") + timedelta(days=1))
    assert [(h.fact_id, h.confirmed) for h in hits] == [(facts[3], False)]


async def test_the_evening_s_facts_come_as_a_card_kept_with_a_tap(
    sessions: Sessions, keyring: Keyring
) -> None:
    """#121: the facts the evening asks about come as one card; the chosen ones are kept as
    true by code, with no turn, the rest wait; a fact needing a second step is never on it
    (A-61); and the card is not one of the three questions that may wait (A-39)."""
    from pa_sakha_core.db.models import Fact
    from pa_sakha_core.memory.gate import Candidate, FactContent
    from pa_sakha_core.memory.store import remember
    from pa_sakha_core.questions import Answer, ask_tool, settle

    user = await _user(sessions, keyring)
    kartik = await _pending(sessions, keyring, user, "Kartik 4")
    saturday = await _pending(sessions, keyring, user, "Saturdays")
    knee = FactContent(subject="Aama", predicate="health", value="knee pain", domain="health")
    async with user_session(sessions, user) as db:
        health = await remember(
            db, keyring, user,
            Candidate(kind="biographical", content=knee, trust="inferred", confidence=0.5),
            actor="extractor",
        )  # fmt: skip
    assert health.fact_id is not None
    at = datetime.combine(DAY, time(21, 1), ZoneInfo(KTM)).astimezone(UTC)
    await run_ritual(
        _runtime(sessions, Planner().model), sessions, keyring, user, "evening", DAY, at
    )
    async with user_session(sessions, user) as db:
        (card,) = await open_questions(db, keyring, user, now=at)
    assert (card.ritual, card.multi) == (True, True)
    assert card.options == ["Kartik 4: birthday Kartik 4", "Saturdays: birthday Saturdays"]

    tool = ask_tool(sessions, keyring, user, now=at)  # the card does not count toward three
    for n in range(3):
        assert tool.check is not None
        asked = {"header": "Which", "question": f"Which one {n}?", "options": ["A", "B"]}
        assert await tool.check(tool.args.model_validate(asked)) is None
        await tool.run(tool.args.model_validate(asked))
        tool = ask_tool(sessions, keyring, user, now=at)
    assert tool.check is not None
    full = tool.args.model_validate({"header": "W", "question": "One more?", "options": ["A", "B"]})
    assert await tool.check(full) == "3 questions already wait for the user: ask no more for now"

    async with user_session(sessions, user) as db:
        said = await settle(db, keyring, user, [Answer(card.id, (card.options[0],))], now=at)
    assert said is None  # nothing for a model to read: code kept what was tapped
    async with user_session(sessions, user) as db:
        status = {f.id: f.status for f in await db.scalars(select(Fact))}
    assert (status[kartik], status[saturday], status[health.fact_id]) == (
        "active", "pending", "pending",
    )  # fmt: skip


async def test_the_evening_raises_no_second_card_for_facts_one_already_asks_about(
    sessions: Sessions, keyring: Keyring
) -> None:
    """A dump's card (report 53 section 4) still waits at evening: the evening names the same
    facts in its text and raises no card of its own; the one that waits is marked as a card
    of facts, whatever raised it."""
    from pa_sakha_core.memory.store import load_facts
    from pa_sakha_core.questions import ask_after_stretch

    user = await _user(sessions, keyring)
    await _pending(sessions, keyring, user, "Kartik 4")
    at = datetime.combine(DAY, time(21, 1), ZoneInfo(KTM)).astimezone(UTC)
    async with user_session(sessions, user) as db:
        left = await load_facts(Sealer(db, keyring, user), db, ("pending",))
        assert await ask_after_stretch(db, keyring, user, left, now=at - timedelta(hours=3))
    await run_ritual(
        _runtime(sessions, Planner().model), sessions, keyring, user, "evening", DAY, at
    )
    async with user_session(sessions, user) as db:
        (card,) = await open_questions(db, keyring, user, now=at)
    assert (card.ritual, card.confirms) == (False, True)
    assert card.options == ["Kartik 4: birthday Kartik 4"]


async def test_a_fact_put_off_until_the_weekly_review_is_not_asked_before(
    sessions: Sessions, keyring: Keyring
) -> None:
    """A-60: put off twice, a fact skips the ordinary evenings and comes back at the review."""
    from pa_sakha_core.later import put_off
    from pa_sakha_core.rituals import facts_to_confirm

    user = await _user(sessions, keyring)
    fact = await _pending(sessions, keyring, user, "Kartik 9")
    monday = DAY + timedelta(days=2)  # the review is on Sunday evenings
    tonight = datetime.combine(monday, time(21, 1), ZoneInfo(KTM)).astimezone(UTC)
    async with user_session(sessions, user) as db:
        await put_off(db, user, "fact", fact, tonight)
        back = await put_off(db, user, "fact", fact, tonight)
        assert await facts_to_confirm(db, keyring, user, tonight + timedelta(days=1)) == []
        assert [f.row.id for f in await facts_to_confirm(db, keyring, user, back)] == [fact]


async def test_an_item_the_model_names_twice_is_planned_once(
    sessions: Sessions, keyring: Keyring
) -> None:
    # Seen on a real plan (S6, 2026-10-04): the same overdue promise in two of three places.
    user = await _user(sessions, keyring)
    call = await _item(sessions, keyring, user, "Call Aama back", kind="commitment")
    build = await _item(sessions, keyring, user, "Upload the build")
    twice = [
        {"item_id": str(call), "title": "Call Aama back", "why": "Overdue since Saturday"},
        {"item_id": str(call), "title": "Call Aama back", "why": "Overdue since Sunday"},
        {"item_id": str(build), "title": "Upload the build", "why": "The pilot waits"},
    ]
    runtime = _runtime(sessions, Planner(twice).model)
    await run_ritual(runtime, sessions, keyring, user, "morning", DAY, _at("07:31"))
    [(_, content)] = await _rituals(sessions, keyring, user)
    assert [(p.item_id, p.why) for p in content.priorities] == [
        (call, "Overdue since Saturday"),
        (build, "The pilot waits"),
    ]


async def _asked_about(sessions: Sessions, user: UUID) -> list[str | None]:
    async with user_session(sessions, user) as db:
        return list(await db.scalars(select(Question.area).order_by(Question.created_at)))


async def test_the_morning_plan_brings_one_question_about_an_empty_life_area(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await _user(sessions, keyring)
    runtime = _runtime(sessions, Planner().model)
    assert await run_ritual(runtime, sessions, keyring, user, "evening", DAY, _at("21:00"))
    assert await _asked_about(sessions, user) == []  # only the morning asks
    assert await run_ritual(runtime, sessions, keyring, user, "morning", DAY, _at("07:31"))
    assert await _asked_about(sessions, user) == ["work"]
    # A second sweep of the same morning makes no second plan and no second card.
    assert await run_ritual(runtime, sessions, keyring, user, "morning", DAY, _at("07:36")) is None
    assert await _asked_about(sessions, user) == ["work"]
    tomorrow = DAY + timedelta(days=1)
    assert await run_ritual(runtime, sessions, keyring, user, "morning", tomorrow, _at("+1 07:31"))
    assert await _asked_about(sessions, user) == ["work", "home"]


async def test_no_question_comes_with_the_plan_within_a_day_of_a_crisis(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await _user(sessions, keyring)
    message_id = uuid7()
    async with user_session(sessions, user) as db:
        said = MessageContent(text="a crisis reply")
        sealed = await Sealer(db, keyring, user).seal("messages", message_id, said)
        db.add(
            Message(
                id=message_id,
                user_id=user,
                role="assistant",
                crisis=True,
                created_at=_at("07:31") - timedelta(hours=20),
                content=sealed,
            )
        )
    runtime = _runtime(sessions, Planner().model)
    assert await run_ritual(runtime, sessions, keyring, user, "morning", DAY, _at("07:31"))
    assert await _asked_about(sessions, user) == []
    tomorrow = DAY + timedelta(days=1)
    assert await run_ritual(runtime, sessions, keyring, user, "morning", tomorrow, _at("+1 07:31"))
    assert await _asked_about(sessions, user) == ["work"]


async def test_a_question_that_cannot_be_asked_does_not_cost_the_morning_its_plan(
    sessions: Sessions, keyring: Keyring, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fails(*args: object, **kwargs: object) -> None:
        raise RuntimeError("the card could not be sealed")

    monkeypatch.setattr(rituals, "ask_about_area", fails)
    user = await _user(sessions, keyring)
    runtime = _runtime(sessions, Planner().model)
    assert await run_ritual(runtime, sessions, keyring, user, "morning", DAY, _at("07:31"))
    assert await _messages(sessions, user) == ["ritual:morning"]
    assert await _asked_about(sessions, user) == []


async def test_the_mornings_question_is_in_the_way_the_person_last_wrote(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await _user(sessions, keyring)
    async with user_session(sessions, user) as db:
        sealer = Sealer(db, keyring, user)
        for minutes, said in ((30, "Remind me to pay rent"), (20, "Bholi bank jaanu parcha")):
            message_id = uuid7()
            sealed = await sealer.seal("messages", message_id, MessageContent(text=said))
            db.add(
                Message(
                    id=message_id,
                    user_id=user,
                    role="user",
                    created_at=_at("07:31") - timedelta(minutes=minutes),
                    content=sealed,
                )
            )
    runtime = _runtime(sessions, Planner().model)
    assert await run_ritual(runtime, sessions, keyring, user, "morning", DAY, _at("07:31"))
    async with user_session(sessions, user) as db:
        (card,) = await open_questions(db, keyring, user, now=_at("07:32"))
    assert (card.header, card.question) == ("Tapaiko kaam", "Ahile tapaiko kaam kasto chha?")


async def test_an_answer_after_midnight_completes_the_evening_check_in(
    sessions: Sessions, keyring: Keyring
) -> None:
    """The evening's check-in at nine, answered at half past twelve: it was answered. One
    from the evening before that was not."""
    user = await _user(sessions, keyring)
    rows = {
        DAY: uuid7(),
        DAY - timedelta(days=1): uuid7(),
    }
    async with user_session(sessions, user) as db:
        for day, row_id in rows.items():
            made = datetime.combine(day, time(21), ZoneInfo(KTM)).astimezone(UTC)
            db.add(
                DailyRitual(
                    id=row_id, user_id=user, kind="evening", local_day=day, created_at=made,
                    content=b"x",
                )
            )  # fmt: skip
    async with user_session(sessions, user) as db:
        await rituals.mark_engaged(db, user, _at("+1 00:30"))
    async with user_session(sessions, user) as db:
        done = {r.local_day: r.completed_at for r in await db.scalars(select(DailyRitual))}
    assert done[DAY] == _at("+1 00:30")
    assert done[DAY - timedelta(days=1)] is None
