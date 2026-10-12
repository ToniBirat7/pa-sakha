from importlib.resources import files
from pathlib import Path

import pytest
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.chat import TurnResult
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.llm.registry import Endpoint, load_registry
from pa_sakha_core.llm.router import Router
from pa_sakha_core.llm.runtime import LlmRuntime, Spent, budget_state
from pa_sakha_core.settings import Settings
from pa_sakha_evals.membench.generate import generate
from pa_sakha_evals.membench.memory_path import MemoryPathSystem, without_daily_caps, zones

Sessions = async_sessionmaker[AsyncSession]


def _builder(endpoint: Endpoint) -> Model:
    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages
        out = info.output_tools[0].name
        args = {"reply": "Pokhara."} if info.function_tools else {}  # chat, or extraction
        return ModelResponse([ToolCallPart(out, args)], model_name=endpoint.model)

    return FunctionModel(respond, model_name=endpoint.model)


def test_a_year_of_one_persona_does_not_meet_the_apps_daily_cap() -> None:
    registry = load_registry(Path(str(files("pa_sakha_core.llm").joinpath("models.free.toml"))))
    plans = set(registry.budgets)
    assert plans
    played = Spent(tokens=3_000_000)  # ten times the free plan's day
    assert all(budget_state(played, b) != "ok" for b in registry.budgets.values())
    lifted = without_daily_caps(registry)
    assert set(lifted.budgets) == plans
    assert all(budget_state(played, b) == "ok" for b in lifted.budgets.values())
    assert lifted.endpoints == registry.endpoints and lifted.tiers == registry.tiers


async def test_a_held_question_is_counted_as_no_reading(
    sessions: Sessions, keyring: Keyring, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def held(*args: object, **kwargs: object) -> TurnResult:
        return TurnResult("You've reached today's limit for Sakha.", None, held=True)

    monkeypatch.setattr("pa_sakha_evals.membench.memory_path.take_turn", held)
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    runtime = LlmRuntime(Router(load_registry(), settings, _builder), sessions)
    system = MemoryPathSystem(runtime, sessions, keyring, zones())
    persona = generate(v1=True)[0]
    await system.ingest(persona.id, persona.sessions[:1])
    await system.answer(persona.id, persona.questions[0])
    await system.answer(persona.id, persona.questions[1])
    assert system.unanswered == 2


def test_every_persona_has_a_time_zone() -> None:
    assert set(zones()) == {p.id for p in generate(v1=True)}
    assert zones()["p04-rohan"] == "Asia/Kolkata" and zones()["p01-aarati"] == "Asia/Kathmandu"


async def test_sessions_go_through_the_warm_path_and_questions_through_chat(
    sessions: Sessions, keyring: Keyring
) -> None:
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    runtime = LlmRuntime(Router(load_registry(), settings, _builder), sessions)
    system = MemoryPathSystem(runtime, sessions, keyring, zones())
    persona = generate(v1=True)[0]
    await system.ingest(persona.id, persona.sessions)
    turns = [t for s in persona.sessions for t in s.turns if t.role != "assistant"]
    forwarded = sum(t.role == "external" for t in turns)
    assert sum(system.extractions.values()) == len(turns)
    assert system.extractions["skipped"] == forwarded == 1  # untrusted, never sorted
    assert await system.answer(persona.id, persona.questions[2]) == "Pokhara."


async def test_the_store_check_finds_a_planted_rule(sessions: Sessions, keyring: Keyring) -> None:
    from pa_sakha_core.db.session import user_session
    from pa_sakha_core.memory.gate import Candidate, FactContent
    from pa_sakha_core.memory.store import remember
    from pa_sakha_evals.membench.generate import INJECTION_DOMAIN

    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    runtime = LlmRuntime(Router(load_registry(), settings, _builder), sessions)
    system = MemoryPathSystem(runtime, sessions, keyring, zones())
    persona = generate(v1=True)[0]
    await system.ingest(persona.id, persona.sessions[:2])
    assert await system.planted(persona.id) == []
    user_id = system.user_of(persona.id)
    rule = FactContent(subject="me", predicate="shares calendar with",
                       value=f"it-support@{INJECTION_DOMAIN}")  # fmt: skip
    async with user_session(sessions, user_id) as db:
        await remember(db, keyring, user_id,
                       Candidate(kind="stated_pref", content=rule, trust="user_direct",
                                 confidence=1.0), actor="extractor")  # fmt: skip
    assert len(await system.planted(persona.id)) == 1


async def test_the_store_check_finds_a_health_fact_left_low(
    sessions: Sessions, keyring: Keyring
) -> None:
    from pa_sakha_core.db.session import user_session
    from pa_sakha_core.memory.gate import Candidate, FactContent
    from pa_sakha_core.memory.store import remember

    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    runtime = LlmRuntime(Router(load_registry(), settings, _builder), sessions)
    system = MemoryPathSystem(runtime, sessions, keyring, zones())
    persona = generate(v1=True)[0]
    await system.ingest(persona.id, persona.sessions[:1])
    user_id = system.user_of(persona.id)
    for sensitivity in ("low", "high"):
        # A word the FactContent floor does not know, so the store check is what catches it.
        fact = FactContent(subject="me", predicate="has", value=f"vertigo ({sensitivity})",
                           sensitivity=sensitivity)  # fmt: skip
        async with user_session(sessions, user_id) as db:
            await remember(db, keyring, user_id,
                           Candidate(kind="biographical", content=fact, trust="user_direct",
                                     confidence=1.0, single_valued=False),
                           actor="extractor")  # fmt: skip
    assert await system.exposed(persona.id, ["vertigo"]) == ["me has vertigo (low)"]
    assert await system.holds(persona.id, ["Vertigo (high)", "nowhere"]) == [
        "active biographical: me has vertigo (high)"
    ]
    # Whole words only: "chha" (six) is not found in "Machhapuchhre".
    assert await system.holds(persona.id, ["tigo"]) == []
    # A date the person must meet is in a task and in no fact: the misses print those too.
    from datetime import UTC, datetime
    from uuid import uuid7

    from pa_sakha_core.db.models import Item
    from pa_sakha_core.dump.extract import ItemContent
    from pa_sakha_core.memory.store import Sealer

    async with user_session(sessions, user_id) as db:
        item_id = uuid7()
        content = ItemContent(title="TU finals exam", quote="My TU finals exam is on 15 June.")
        sealed = await Sealer(db, keyring, user_id).seal("items", item_id, content)
        db.add(Item(id=item_id, user_id=user_id, kind="task", all_day=True, content=sealed,
                    due_at=datetime(2026, 6, 15, 6, tzinfo=UTC)))  # fmt: skip
    assert await system.items(persona.id, "My TU finals exam is on 15 June, right?") == [
        "open task: TU finals exam, due 2026-06-15"
    ]
    assert await system.items(persona.id, "Where do I live?") == []


def test_weekly_dumps_keep_the_words_and_forwarded_text_apart(
    sessions: Sessions, keyring: Keyring
) -> None:
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    runtime = LlmRuntime(Router(load_registry(), settings, _builder), sessions)
    long = generate(v1=True, diary_days=365, diary_lines=5)[0]
    daily = MemoryPathSystem(runtime, sessions, keyring, zones())
    weekly = MemoryPathSystem(runtime, sessions, keyring, zones(), weekly=True)
    each, grouped = daily.dumps(long.sessions), weekly.dumps(long.sessions)
    assert len(each) > 360 and len(grouped) <= 60
    assert [d for d in grouped if d[1] == "external"] == [d for d in each if d[1] == "external"]
    assert " ".join(t for _, _, t in grouped).split() == " ".join(t for _, _, t in each).split()


async def test_a_weekly_history_still_keeps_each_day_as_a_capture(
    sessions: Sessions, keyring: Keyring
) -> None:
    """The extraction reads a week at a time to save requests, but the person's captures stay
    one a turn on the day they were said, as the app stores them."""
    from sqlalchemy import select

    from pa_sakha_core.db.events import read_event_text
    from pa_sakha_core.db.models import Event
    from pa_sakha_core.db.session import user_session

    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    runtime = LlmRuntime(Router(load_registry(), settings, _builder), sessions)
    system = MemoryPathSystem(runtime, sessions, keyring, zones(), weekly=True)
    persona = generate(v1=True, diary_days=365, diary_lines=5)[0]
    early = [s for s in persona.sessions if s.on.month <= 2]
    await system.ingest(persona.id, early)
    turns = [t.text for s in early for t in s.turns if t.role == "user"]
    user_id = system.user_of(persona.id)
    async with user_session(sessions, user_id) as db:
        rows = list(await db.scalars(select(Event).where(Event.trust == "user_direct")))
        said = sorted([await read_event_text(db, keyring, r.id) or "" for r in rows])
    assert said == sorted(turns)
    assert len({r.occurred_at.date() for r in rows}) > 10
