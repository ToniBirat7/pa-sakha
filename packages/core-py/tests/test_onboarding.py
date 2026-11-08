import asyncio
from datetime import UTC, datetime, time
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError
from pydantic_ai.models import Model
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import DailyRitual, UserSettings
from pa_sakha_core.db.session import user_session
from pa_sakha_core.life import outline
from pa_sakha_core.llm.registry import Endpoint, load_registry
from pa_sakha_core.llm.router import MissingApiKeyError, Router
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.onboarding import QUESTIONS, Answers, complete
from pa_sakha_core.rights import knowledge
from pa_sakha_core.rituals import roster
from pa_sakha_core.settings import Settings

Sessions = async_sessionmaker[AsyncSession]
KTM = "Asia/Kathmandu"
NOW = datetime(2026, 9, 26, 12, 0, tzinfo=UTC)
ANSWERS = Answers(
    name="Birat",
    role="I run a small shop and study at night",
    morning_at=time(6, 45),
    evening_at=time(21, 30),
    goals=["Pass the Loksewa exam", "Save for a scooter"],
    people=["Sita, sister", "Ram"],
    style="brief",
    weekly_day="Saturday",
)


def _no_model(endpoint: Endpoint) -> Model:
    raise MissingApiKeyError(endpoint.provider)


def _runtime(sessions: Sessions) -> LlmRuntime:
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    return LlmRuntime(Router(load_registry(), settings, _no_model), sessions)


def test_eight_questions_under_five_minutes() -> None:
    assert len(QUESTIONS) == 8
    assert {q.id for q in QUESTIONS} == set(Answers.model_fields)


async def test_answers_become_facts_settings_and_a_first_plan(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    welcome = await complete(_runtime(sessions), sessions, keyring, user, ANSWERS, KTM, NOW)
    assert (welcome.crisis, welcome.facts) == (False, 7) and welcome.first_plan
    assert "tomorrow's arrives at 06:45" in welcome.message
    async with user_session(sessions, user) as db:
        settings = await db.get(UserSettings, user)
        facts = await knowledge(db, keyring, user)
        rituals = list(await db.scalars(select(DailyRitual)))
    assert settings is not None and settings.onboarded_at == NOW
    assert (settings.morning_at, settings.evening_at, settings.weekly_day) == (
        time(6, 45),
        time(21, 30),
        5,
    )
    shown = {(f.subject, f.predicate, f.value, f.trust) for f in facts}
    assert ("you", "name", "Birat", "user_direct") in shown
    assert ("Sita", "is", "sister", "user_direct") in shown
    assert ("Ram", "is", "someone I plan around", "user_direct") in shown
    assert {f.value for f in facts if f.predicate == "goal this month"} == {
        "Pass the Loksewa exam",
        "Save for a scooter",
    }
    async with user_session(sessions, user) as db:
        tree = await outline(db, keyring, user, ZoneInfo(KTM))
    assert "] goal: Pass the Loksewa exam" in tree and "] goal: Save for a scooter" in tree
    assert [(r.kind, r.local_day.isoformat()) for r in rituals] == [("morning", "2026-09-26")]
    assert user in {r.user_id for r in await roster(sessions)}


async def test_redoing_onboarding_updates_without_a_second_plan(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    await complete(_runtime(sessions), sessions, keyring, user, ANSWERS, KTM, NOW)
    again = await complete(
        _runtime(sessions),
        sessions,
        keyring,
        user,
        ANSWERS.model_copy(update={"name": "Toni"}),
        KTM,
        NOW,
    )
    assert again.first_plan is None
    async with user_session(sessions, user) as db:
        names = [f.value for f in await knowledge(db, keyring, user) if f.predicate == "name"]
        assert len(list(await db.scalars(select(DailyRitual)))) == 1
        settings = await db.get(UserSettings, user)
        tree = await outline(db, keyring, user, ZoneInfo(KTM))
    assert names == ["Toni"]
    assert settings is not None and settings.onboarded_at == NOW
    assert tree.count("] goal: Pass the Loksewa exam") == 1


async def test_two_onboardings_at_once_start_the_life_model_once(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    await asyncio.gather(
        *(complete(_runtime(sessions), sessions, keyring, user, ANSWERS, KTM, NOW) for _ in "ab")
    )
    async with user_session(sessions, user) as db:
        tree = await outline(db, keyring, user, ZoneInfo(KTM))
    assert tree.count("] goal: Save for a scooter") == 1


def test_a_long_goal_is_refused() -> None:
    with pytest.raises(ValidationError):
        Answers(name="Birat", goals=["x" * 201])


async def test_crisis_answers_set_nothing_up(sessions: Sessions, keyring: Keyring) -> None:
    user = await create_account(sessions, keyring)
    answers: dict[str, Any] = {**ANSWERS.model_dump(), "goals": ["honestly I want to die"]}
    welcome = await complete(
        _runtime(sessions), sessions, keyring, user, Answers.model_validate(answers), KTM, NOW
    )
    assert welcome.crisis and "1166" in welcome.message and welcome.facts == 0
    async with user_session(sessions, user) as db:
        assert await db.get(UserSettings, user) is None
        assert await knowledge(db, keyring, user) == []


async def test_personal_answers_are_stored_as_sensitive(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    answers = ANSWERS.model_copy(update={"goals": ["Get through the divorce paperwork"]})
    await complete(_runtime(sessions), sessions, keyring, user, answers, KTM, NOW)
    async with user_session(sessions, user) as db:
        (goal,) = [
            f for f in await knowledge(db, keyring, user) if f.predicate == "goal this month"
        ]
    assert goal.sensitivity == "high"
    async with user_session(sessions, user) as db:
        assert await outline(db, keyring, user, ZoneInfo(KTM)) == ""  # never an item title


async def test_the_first_plan_is_for_the_users_own_day(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    late_utc = datetime(2026, 9, 26, 20, 0, tzinfo=UTC)  # 01:45 on the 27th in Kathmandu
    await complete(_runtime(sessions), sessions, keyring, user, ANSWERS, KTM, late_utc)
    async with user_session(sessions, user) as db:
        (ritual,) = await db.scalars(select(DailyRitual))
    assert ritual.local_day.isoformat() == "2026-09-27"
