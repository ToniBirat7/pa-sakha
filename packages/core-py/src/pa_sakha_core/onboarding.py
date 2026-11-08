"""The onboarding interview (#27): eight questions, under five minutes, a first plan at once.

Answers are the user's own words, so they become facts at `user_direct` trust with no model
in between, and ritual settings come from the times they chose. The first morning plan is
made as soon as the interview is done, so a new user never waits for tomorrow. The question
list is a first draft; the M1 interviews (#22) should revise it.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, time
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import FactKind, UserSettings
from pa_sakha_core.db.session import user_session
from pa_sakha_core.life import add_life_item
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.memory.gate import SELF, Candidate, FactContent
from pa_sakha_core.memory.store import remember
from pa_sakha_core.rituals import run_ritual
from pa_sakha_core.safety import crisis_message, is_crisis, is_minor_signal, is_personal
from pa_sakha_core.safety_log import MINOR_REPLY, record_crisis, restrict_minor

Style = Literal["brief", "detailed"]


@dataclass(frozen=True)
class Question:
    id: str
    prompt: str
    kind: Literal["text", "time", "list", "choice"]
    choices: tuple[str, ...] = ()


QUESTIONS = (
    Question("name", "What should I call you?", "text"),
    Question(
        "role", "What fills most of your days: work, study, a business, home, or a mix?", "text"
    ),
    Question("morning_at", "When would you like your morning plan?", "time"),
    Question("evening_at", "When should I check in in the evening?", "time"),
    Question("goals", "What are the one to three things that matter most this month?", "list"),
    Question("people", "Who do you plan around most? For example: Sita, sister.", "list"),
    Question("style", "How should I help?", "choice", ("brief", "detailed")),
    Question(
        "weekly_day",
        "Which day suits a short weekly review?",
        "choice",
        ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
    ),
)
DAYS = QUESTIONS[-1].choices


ANSWER_CHARS = 200


class Answers(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    role: str = Field(default="", max_length=300)
    morning_at: time = time(7, 30)
    evening_at: time = time(21, 0)
    # Each one becomes a fact, and a goal an item whose title is in every chat prompt.
    goals: list[Annotated[str, Field(max_length=ANSWER_CHARS)]] = Field(default=[], max_length=3)
    people: list[Annotated[str, Field(max_length=ANSWER_CHARS)]] = Field(default=[], max_length=5)
    style: Style = "brief"
    weekly_day: str = "Sunday"


@dataclass(frozen=True)
class Welcome:
    message: str
    crisis: bool
    facts: int
    first_plan: UUID | None


def _facts(answers: Answers) -> list[tuple[FactKind, str, str, str]]:
    """(kind, subject, predicate, value) from the answers; empty answers are skipped."""
    facts: list[tuple[FactKind, str, str, str]] = [("biographical", SELF, "name", answers.name)]
    if answers.role.strip():
        facts.append(("biographical", SELF, "days are mostly", answers.role.strip()))
    for goal in (g.strip() for g in answers.goals if g.strip()):
        facts.append(("goal_context", SELF, "goal this month", goal))
    for entry in (p.strip() for p in answers.people if p.strip()):
        name, _, who = entry.partition(",")
        facts.append(("relationship", name.strip(), "is", who.strip() or "someone I plan around"))
    facts.append(("stated_pref", SELF, "likes help that is", answers.style))
    return facts


async def complete(
    runtime: LlmRuntime,
    sessions: async_sessionmaker[AsyncSession],
    keyring: Keyring,
    user_id: UUID,
    answers: Answers,
    timezone: str,
    now: datetime | None = None,
) -> Welcome:
    now = now or datetime.now(UTC)
    said = " ".join([answers.name, answers.role, *answers.goals, *answers.people])
    if is_crisis(said):
        # Nothing is set up from an answer like that; the person comes first.
        async with user_session(sessions, user_id) as db:
            await record_crisis(db, "onboarding", "rules")
        return Welcome(crisis_message(None), True, 0, None)
    if is_minor_signal(said):
        async with user_session(sessions, user_id) as db:
            await restrict_minor(db, user_id)
        return Welcome(MINOR_REPLY, False, 0, None)
    weekly_day = DAYS.index(answers.weekly_day) if answers.weekly_day in DAYS else 6
    settings = {
        "timezone": timezone,
        "morning_at": answers.morning_at,
        "evening_at": answers.evening_at,
        "weekly_day": weekly_day,
        "onboarded_at": now,
    }
    async with user_session(sessions, user_id) as db:
        # One at a time: two posts at once (a retry after a lost answer, a second tap) each
        # read no goals yet and both started the life model.
        await db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended('onboarding:' || :u, 0))"),
            {"u": str(user_id)},
        )
        first = not await db.scalar(
            select(UserSettings.onboarded_at).where(UserSettings.user_id == user_id)
        )
        again = {k: v for k, v in settings.items() if first or k != "onboarded_at"}
        upsert = pg_insert(UserSettings).values(user_id=user_id, **settings)
        await db.execute(
            upsert.on_conflict_do_update(index_elements=[UserSettings.user_id], set_=again)
        )
        stored = 0
        for kind, subject, predicate, value in _facts(answers):
            content = FactContent(
                subject=subject,
                predicate=predicate,
                value=value,
                domain="onboarding",
                sensitivity="high" if is_personal(value) else "low",
            )
            candidate = Candidate(
                kind=kind,
                content=content,
                trust="user_direct",
                confidence=1.0,
                single_valued=kind != "goal_context",
            )
            outcome = await remember(db, keyring, user_id, candidate, actor="user")
            stored += outcome.action != "rejected"
        # The goals also start the life model (ADR 0024), except a personal one: item titles
        # reach every chat prompt, so it stays a high-sensitivity fact only. Redone, the
        # answers update the facts, and the goals already there are not added twice.
        for goal in (g.strip() for g in answers.goals if g.strip() and first):
            if not is_personal(goal):
                await add_life_item(db, keyring, user_id, "goal", goal, now=now)
    today = now.astimezone(ZoneInfo(timezone)).date()
    plan = await run_ritual(runtime, sessions, keyring, user_id, "morning", today, now)
    return Welcome(
        f"Thanks, {answers.name}. Your first plan is in your conversation; tomorrow's arrives "
        f"at {answers.morning_at:%H:%M}.",
        False,
        stored,
        plan,
    )
