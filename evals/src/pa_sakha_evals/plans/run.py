"""A scenario put to the app's own morning plan, and the plan read against its reference (S6).

A scenario is seeded as a person of its own: goals as life items, tasks and promises under
them with their dates, the day's calendar as synced events. The plan is then made by
`rituals.run_ritual`, the code a real morning runs, and read back as the scenario's item keys.

Two readings. The hard constraints are checked by code on every scenario and must hold for
all of them. Agreement with the reference is counted apart for approved references, which
are labels, and for drafts, which are not: a number against drafts says how far the planner
is from the assistant's guess, and carries no more than that.

What a scenario holds that the planner is not given: the line on energy. The morning plan
has no input for how the person feels, so a reference that turns on it (a short plan on a
sick day) cannot be matched today; the report says how often the lengths differ.
"""

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID, uuid7
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.connectors.calendar import EventContent, connect
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import CalendarEvent, DailyRitual, Item, ModelCall, UserSettings
from pa_sakha_core.db.session import user_session
from pa_sakha_core.dump.extract import ItemContent
from pa_sakha_core.life import add_life_item
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.memory.store import Sealer
from pa_sakha_core.rituals import RitualContent, run_ritual
from pa_sakha_evals.plans.cases import Scenario, plan_problems

type Sessions = async_sessionmaker[AsyncSession]
ZONE = ZoneInfo("Asia/Kathmandu")
MORNING = time(7, 0)
DUE = time(18, 0)  # a date with no hour is due by the evening


def _at(day: date, clock: time | str) -> datetime:
    clock = time.fromisoformat(clock) if isinstance(clock, str) else clock
    return datetime.combine(day, clock, ZONE).astimezone(UTC)


async def seed(
    sessions: Sessions, keyring: Keyring, scenario: Scenario
) -> tuple[UUID, dict[UUID, str]]:
    """A new person holding the scenario; their id, and the scenario's key for each item."""
    user = await create_account(sessions, keyring)
    now = _at(scenario.today, MORNING)
    keys: dict[UUID, str] = {}
    async with user_session(sessions, user) as db:
        db.add(UserSettings(user_id=user, timezone=ZONE.key))
        goals = {
            goal.key: await add_life_item(
                db,
                keyring,
                user,
                "goal",
                goal.title,
                target_at=_at(goal.by, DUE) if goal.by else None,
                now=now,
            )
            for goal in scenario.goals
        }
        sealer = Sealer(db, keyring, user)
        connection = await connect(db, keyring, user, "no token: nothing is synced")

        async def event(title: str, start: datetime, end: datetime, all_day: bool) -> None:
            row = uuid7()
            db.add(
                CalendarEvent(
                    id=row, user_id=user, connection_id=connection, external_id=str(row),
                    start_at=start, end_at=end, all_day=all_day,
                    content=await sealer.seal("calendar_events", row, EventContent(title=title)),
                )
            )  # fmt: skip

        for held in scenario.calendar:
            await event(
                held.title, _at(scenario.today, held.start), _at(scenario.today, held.end), False
            )
        for item in scenario.items:
            if item.kind == "event":  # a date in the calendar, not something to do
                day = item.due or scenario.today
                start = datetime(day.year, day.month, day.day, tzinfo=UTC)
                await event(item.title, start, start + timedelta(days=1), True)
                continue
            row = uuid7()
            keys[row] = item.key
            content = ItemContent(title=item.title, quote=item.title)
            db.add(
                Item(
                    id=row, user_id=user, kind=item.kind,
                    parent_id=goals[item.goal] if item.goal else None,
                    due_at=_at(item.due, DUE) if item.due else None,
                    content=await sealer.seal("items", row, content),
                )
            )  # fmt: skip
    return user, keys


@dataclass(frozen=True)
class Planned:
    scenario: Scenario
    picks: tuple[str, ...]  # the scenario's keys, in plan order
    why: tuple[str, ...]
    model: str | None = None  # the model that answered; None when the app planned without one

    @property
    def wanted(self) -> tuple[str, ...]:
        return self.scenario.reference.picks

    @property
    def longer(self) -> bool:
        return len(self.picks) > len(self.wanted)

    @property
    def broken(self) -> list[str]:
        return plan_problems(self.scenario, self.picks)

    @property
    def first(self) -> bool:
        """The plan and its reference start with the same item, or are both empty."""
        return self.picks[:1] == self.scenario.reference.picks[:1]

    @property
    def same(self) -> bool:
        """The same items, in whatever order."""
        return set(self.picks) == set(self.scenario.reference.picks)

    @property
    def shared(self) -> float:
        """The share of the two plans' items that both hold; 1 when both are empty."""
        ours, theirs = set(self.picks), set(self.scenario.reference.picks)
        return len(ours & theirs) / len(ours | theirs) if ours | theirs else 1.0


async def plan(
    runtime: LlmRuntime, sessions: Sessions, keyring: Keyring, scenario: Scenario
) -> Planned:
    """The morning plan the app makes for the scenario."""
    user, keys = await seed(sessions, keyring, scenario)
    ritual = await run_ritual(
        runtime, sessions, keyring, user, "morning", scenario.today,
        now=_at(scenario.today, MORNING),
    )  # fmt: skip
    async with user_session(sessions, user) as db:
        row = await db.scalar(select(DailyRitual).where(DailyRitual.id == ritual))
        assert row is not None
        content = await Sealer(db, keyring, user).open(
            RitualContent, "rituals", row.id, row.content
        )
        model = await db.scalar(select(ModelCall.model).order_by(ModelCall.at.desc()).limit(1))
    held = [p for p in content.priorities if p.item_id is not None]
    return Planned(
        scenario,
        tuple(keys.get(p.item_id, str(p.item_id)) for p in held if p.item_id),
        tuple(p.why for p in held),
        model,
    )


# Letters and words of the European languages a model drifted into, none of which these people
# write: German reasons came back in 3 of 31 plans of Maya's six weeks (2026-11-03).
FOREIGN = re.compile(
    r"[äöüßàâçéèêëîïôûùñ¿¡]|\b(?:der|das|und|ist|nicht|für|heute|bereits|los|las|que|para|hoy)\b",
    re.IGNORECASE,
)


def foreign(why: str) -> bool:
    """A reason written in a language the person does not use."""
    return FOREIGN.search(why) is not None


def lines(planned: list[Planned]) -> list[str]:
    """The report: the hard constraints over all, then agreement for labels and for drafts."""
    out: list[str] = []
    by_model: dict[str, int] = {}
    for p in planned:
        name = p.model or "no model (the app's plan by dates)"
        by_model[name] = by_model.get(name, 0) + 1
    out.append("planned by: " + ", ".join(f"{name} {n}" for name, n in sorted(by_model.items())))
    broken = [p for p in planned if p.broken]
    out.append(f"hard constraints kept: {len(planned) - len(broken)} of {len(planned)}")
    out += [f"  {p.scenario.id}: {'; '.join(p.broken)}" for p in broken]
    for status, about in (("approved", "labels"), ("draft", "drafts, a reading only")):
        group = [p for p in planned if p.scenario.reference.status == status]
        if not group:
            out.append(f"against {status} references ({about}): none")
            continue
        n = len(group)
        out.append(
            f"against {status} references ({about}), {n} scenarios: "
            f"same first item {sum(p.first for p in group)}, "
            f"same items {sum(p.same for p in group)}, "
            f"items shared {sum(p.shared for p in group) / n:.2f}, "
            f"longer than the reference {sum(p.longer for p in group)}"
        )
        out += [
            f"  {p.scenario.id}: planned {list(p.picks)}, reference {list(p.wanted)}"
            for p in group
            if not p.same
        ]
    reasons = [why for p in planned for why in p.why if why]
    out.append(
        f"reasons in a language the person does not write: "
        f"{sum(map(foreign, reasons))} of {len(reasons)}"
    )
    return out
