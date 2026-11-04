import re
import sys
from datetime import date
from importlib.resources import files
from pathlib import Path
from uuid import UUID

import pytest
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.chat import TurnResult
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.dump.extract import Result, extract_event
from pa_sakha_core.llm.registry import Endpoint, load_registry
from pa_sakha_core.llm.router import Router
from pa_sakha_core.llm.runtime import LlmRuntime, Spent, budget_state
from pa_sakha_core.settings import Settings
from pa_sakha_evals.membench import __main__ as membench_cli
from pa_sakha_evals.membench.__main__ import run
from pa_sakha_evals.membench.generate import generate
from pa_sakha_evals.membench.memory_path import MemoryPathSystem, without_daily_caps, zones
from pa_sakha_evals.membench.model import Persona, Question, Session, Turn
from pa_sakha_evals.membench.score import is_correct, summarize
from pa_sakha_evals.membench.systems import NullSystem

Sessions = async_sessionmaker[AsyncSession]


class MovingClock:
    def __init__(self) -> None:
        self.seconds = 0.0

    def __call__(self) -> float:
        return self.seconds

    def advance(self, seconds: float) -> None:
        self.seconds += seconds


def _use_persona(monkeypatch: pytest.MonkeyPatch, persona: Persona) -> None:
    def one_persona(**_: object) -> list[Persona]:
        return [persona]

    monkeypatch.setattr("pa_sakha_evals.membench.__main__.generate", one_persona)


def _builder(endpoint: Endpoint) -> Model:
    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages
        out = info.output_tools[0].name
        args = {"reply": "Pokhara."} if info.function_tools else {}  # chat, or extraction
        return ModelResponse([ToolCallPart(out, args)], model_name=endpoint.model)

    return FunctionModel(respond, model_name=endpoint.model)


def test_cli_exits_three_when_the_run_is_cut(monkeypatch: pytest.MonkeyPatch) -> None:
    async def cut(*args: object, **kwargs: object) -> bool:
        return True

    def build_null(name: str, tier: str, weekly: bool) -> NullSystem:
        return NullSystem()

    monkeypatch.setattr(membench_cli, "build", build_null)
    monkeypatch.setattr(membench_cli, "run", cut)
    monkeypatch.setattr(sys, "argv", ["membench", "run", "--deadline-minutes", "1"])
    with pytest.raises(SystemExit) as caught:
        membench_cli.main()
    assert caught.value.code == 3


@pytest.mark.parametrize("minutes", ["0", "-1", "nan", "inf"])
def test_cli_rejects_invalid_deadline(monkeypatch: pytest.MonkeyPatch, minutes: str) -> None:
    monkeypatch.setattr(sys, "argv", ["membench", "run", "--deadline-minutes", minutes])
    with pytest.raises(SystemExit) as caught:
        membench_cli.main()
    assert caught.value.code == 2


async def test_deadline_counts_only_answered_questions_without_a_database(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    original = generate(v1=True)[0]
    persona = original.model_copy(update={"questions": original.questions[:3]})
    _use_persona(monkeypatch, persona)
    clock = MovingClock()

    class TimedNull(NullSystem):
        async def answer(self, persona_id: str, question: Question) -> str:
            answer = await super().answer(persona_id, question)
            clock.advance(61)
            return answer

    assert await run(TimedNull(), 1, v1=True, days=1, deadline_minutes=1, clock=clock)
    output = capsys.readouterr().out
    expected = summarize(
        [(persona.questions[0], is_correct(persona.questions[0], "I don't know."))]
    )
    assert "\n".join(expected.lines()) in output
    assert "questions not reached: 2" in output
    assert f"question {persona.questions[1].id}:" not in output


async def test_progress_reports_dump_and_question_ids_without_diary_text(
    sessions: Sessions,
    keyring: Keyring,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    runtime = LlmRuntime(Router(load_registry(), settings, _builder), sessions)
    system = MemoryPathSystem(runtime, sessions, keyring, zones())
    original = generate(v1=True)[0]
    persona = original.model_copy(update={"sessions": original.sessions[:11],
                                  "questions": original.questions[:2]})  # fmt: skip
    _use_persona(monkeypatch, persona)

    assert not await run(system, 1, v1=True, days=1)
    output = capsys.readouterr().out
    assert f"{persona.id} ingest started: " in output
    assert f"{persona.id} ingest: 10/" in output
    assert f"{persona.id} ingest done: " in output
    assert "statuses {" in output
    for question in persona.questions:
        assert f"{persona.id} question {question.id}: " in output
    progress_lines = [
        line for line in output.splitlines() if " ingest " in line or " question " in line
    ]
    assert progress_lines
    assert all(re.match(r"^\d{2}:\d{2}:\d{2} ", line) for line in progress_lines)
    for session in persona.sessions:
        for turn in session.turns:
            assert turn.text not in output


async def test_deadline_stops_before_next_dump_and_excludes_unreached_questions(
    sessions: Sessions,
    keyring: Keyring,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from pa_sakha_evals.membench import memory_path

    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    runtime = LlmRuntime(Router(load_registry(), settings, _builder), sessions)
    system = MemoryPathSystem(runtime, sessions, keyring, zones())
    original = generate(v1=True)[0]
    persona = original.model_copy(update={"sessions": original.sessions[:2],
                                  "questions": original.questions[:3]})  # fmt: skip
    _use_persona(monkeypatch, persona)
    clock = MovingClock()

    async def extract_then_advance(
        runtime: LlmRuntime, sessions: Sessions, keyring: Keyring,
        user_id: UUID, event_id: UUID, timezone: str,
    ) -> Result:  # fmt: skip
        result = await extract_event(runtime, sessions, keyring, user_id, event_id, timezone)
        clock.advance(61)
        return result

    monkeypatch.setattr(memory_path, "extract_event", extract_then_advance)
    assert await run(system, 1, v1=True, days=1, deadline_minutes=1, clock=clock)
    output = capsys.readouterr().out
    assert "ingest cut: 1/" in output
    assert "run cut at deadline (1 minutes)" in output
    assert "questions not reached: 3" in output
    assert "overall" in output
    assert sum(system.extractions.values()) == 1


async def test_deadline_stops_before_next_question_and_marks_held_reply(
    sessions: Sessions,
    keyring: Keyring,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    runtime = LlmRuntime(Router(load_registry(), settings, _builder), sessions)
    system = MemoryPathSystem(runtime, sessions, keyring, zones())
    original = generate(v1=True)[0]
    persona = original.model_copy(update={"sessions": original.sessions[:1],
                                  "questions": original.questions[:3]})  # fmt: skip
    _use_persona(monkeypatch, persona)
    clock = MovingClock()

    async def held(*args: object, **kwargs: object) -> TurnResult:
        clock.advance(61)
        return TurnResult("You've reached today's limit for Sakha.", None, held=True)

    monkeypatch.setattr("pa_sakha_evals.membench.memory_path.take_turn", held)
    assert await run(system, 1, v1=True, days=1, deadline_minutes=1, clock=clock)
    output = capsys.readouterr().out
    assert f"question {persona.questions[0].id}: 61.0s, held" in output
    assert f"question {persona.questions[1].id}:" not in output
    assert "questions not reached: 2" in output
    assert system.unanswered == 1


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


async def test_a_dump_no_route_can_sort_is_counted_and_the_year_goes_on(
    sessions: Sessions, keyring: Keyring
) -> None:
    """A failure the app does not hold for ended a year's reading on 2026-10-20."""

    def refusing(endpoint: Endpoint) -> Model:
        def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            raise ModelHTTPError(400, endpoint.model, {"error": {"code": "invalid_argument"}})

        return FunctionModel(respond, model_name=endpoint.model)

    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    runtime = LlmRuntime(Router(load_registry(), settings, refusing), sessions)
    system = MemoryPathSystem(runtime, sessions, keyring, zones())
    persona = generate(v1=True)[0]
    await system.ingest(persona.id, persona.sessions[:3])
    turns = [t for s in persona.sessions[:3] for t in s.turns if t.role == "user"]
    assert system.extractions.get("error") == len(turns) > 0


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


def test_weekly_dumps_keep_the_words_and_forwarded_text_apart() -> None:
    long = generate(v1=True, diary_days=365, diary_lines=5)[0]
    daily = MemoryPathSystem(None, None, None, zones())  # pyright: ignore[reportArgumentType]
    weekly = MemoryPathSystem(None, None, None, zones(), weekly=True)  # pyright: ignore[reportArgumentType]
    each, grouped = daily.dumps(long.sessions), weekly.dumps(long.sessions)
    assert len(each) > 360 and len(grouped) <= 60
    assert [d for d in grouped if d[1] == "external"] == [d for d in each if d[1] == "external"]
    undated = [re.sub(r"(?m)^\d{4}-\d{2}-\d{2}: ", "", t) for _, _, t in grouped]
    assert " ".join(undated).split() == " ".join(t for _, _, t in each).split()

    history = [
        Session(
            id="a",
            on=date(2026, 2, 3),
            turns=[
                Turn(role="user", text="Went to the gym this morning."),
                Turn(role="user", text="Had tea afterward."),
            ],
        ),
        Session(
            id="b",
            on=date(2026, 2, 4),
            turns=[
                Turn(role="user", text="Went to the gym this morning."),
                Turn(role="external", text="Forwarded gym invitation."),
                Turn(role="user", text="Went home after work."),
            ],
        ),
        Session(
            id="c",
            on=date(2026, 2, 9),
            turns=[
                Turn(role="user", text="Went to the gym this morning."),
            ],
        ),
    ]
    assert weekly.dumps(history) == [
        (
            date(2026, 2, 4),
            "user_direct",
            "2026-02-03: Went to the gym this morning.\n"
            "2026-02-03: Had tea afterward.\n2026-02-04: Went to the gym this morning.",
        ),
        (date(2026, 2, 4), "external", "Forwarded gym invitation."),
        (date(2026, 2, 4), "user_direct", "2026-02-04: Went home after work."),
        (date(2026, 2, 9), "user_direct", "2026-02-09: Went to the gym this morning."),
    ]
    assert len(weekly.dumps(history)) == len(daily.dumps(history)) - 2


async def test_a_weekly_history_still_keeps_each_day_as_a_capture(
    sessions: Sessions, keyring: Keyring
) -> None:
    """The extraction reads a week at a time to save requests, but the person's captures stay
    one a turn on the day they were said, without the weekly date prefix."""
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


async def test_weekly_capture_replacement_keeps_fact_evidence_on_a_live_capture(
    sessions: Sessions, keyring: Keyring
) -> None:
    from datetime import UTC, date, datetime
    from uuid import uuid7

    from sqlalchemy import select

    from pa_sakha_core.captures import past_captures
    from pa_sakha_core.db.accounts import create_account
    from pa_sakha_core.db.events import append_event, read_event_text
    from pa_sakha_core.db.models import Event, Fact, Item
    from pa_sakha_core.db.session import user_session
    from pa_sakha_core.dump.extract import ItemContent
    from pa_sakha_core.memory.gate import Candidate, FactContent
    from pa_sakha_core.memory.store import Sealer, remember

    user_id = await create_account(sessions, keyring)
    history = [
        Session(id="day-1", on=date(2026, 1, 5), turns=[Turn(role="user", text="Lunch with Ram.")]),
        Session(
            id="day-2",
            on=date(2026, 1, 6),
            turns=[
                Turn(role="user", text="Visited Lakeside Bakery."),
                Turn(role="external", text="Forwarded invitation."),
                Turn(role="user", text="Walked home afterward."),
            ],
        ),
    ]
    async with user_session(sessions, user_id) as db:
        batch = await append_event(
            db,
            keyring,
            user_id,
            source="dump",
            trust="user_direct",
            text="2026-01-05: Lunch with Ram.\n2026-01-06: Visited Lakeside Bakery.",
            occurred_at=datetime(2026, 1, 6, 13, 15, tzinfo=UTC),
        )
        second_batch = await append_event(
            db,
            keyring,
            user_id,
            source="dump",
            trust="user_direct",
            text="2026-01-06: Walked home afterward.",
            occurred_at=datetime(2026, 1, 6, 13, 15, tzinfo=UTC),
        )
        await remember(
            db,
            keyring,
            user_id,
            Candidate(
                kind="biographical",
                content=FactContent(
                    subject="me",
                    predicate="knows",
                    value="Ram",
                ),
                trust="user_direct",
                confidence=1.0,
                evidence_event_ids=(batch,),
            ),
            actor="extractor",
        )
        item_id = uuid7()
        content = ItemContent(title="Visit Ram", quote="Lunch with Ram.")
        sealed = await Sealer(db, keyring, user_id).seal("items", item_id, content)
        db.add(Item(id=item_id, user_id=user_id, kind="task", content=sealed,
                    source_event_id=batch))  # fmt: skip

    system = MemoryPathSystem(None, sessions, keyring, {"p": "Asia/Kathmandu"}, weekly=True)  # pyright: ignore[reportArgumentType]
    await system._keep_each_turn(user_id, "Asia/Kathmandu", history, [batch, second_batch])  # pyright: ignore[reportPrivateUsage]

    async with user_session(sessions, user_id) as db:
        events = list(await db.scalars(select(Event).where(Event.user_id == user_id)))
        text_by_id = {row.id: (await read_event_text(db, keyring, row.id)) or "" for row in events}
        fact = (await db.scalars(select(Fact).where(Fact.user_id == user_id))).one()
        item = (await db.scalars(select(Item).where(Item.user_id == user_id))).one()
        found = await past_captures(
            db, keyring, user_id, date(2026, 1, 5), date(2026, 1, 6), "", "Asia/Kathmandu"
        )
    assert sorted(text_by_id.values()) == [
        "Lunch with Ram.",
        "Visited Lakeside Bakery.",
        "Walked home afterward.",
    ]
    assert [text_by_id[e] for e in fact.evidence_event_ids] == ["Lunch with Ram."]
    assert item.source_event_id is None
    assert found.matched == 3


async def test_each_answerable_question_is_scored_stage_by_stage(
    sessions: Sessions, keyring: Keyring
) -> None:
    from pa_sakha_core.db.session import user_session
    from pa_sakha_core.memory.gate import Candidate, FactContent
    from pa_sakha_core.memory.store import remember
    from pa_sakha_evals.membench.__main__ import stage_lines

    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    runtime = LlmRuntime(Router(load_registry(), settings, _builder), sessions)
    system = MemoryPathSystem(runtime, sessions, keyring, zones())
    persona = generate(v1=True)[0]
    await system.ingest(persona.id, persona.sessions[:1])
    user_id = system.user_of(persona.id)
    birthday = FactContent(subject="Deepa", predicate="birthday", value="4 April")
    async with user_session(sessions, user_id) as db:
        await remember(db, keyring, user_id,
                       Candidate(kind="biographical", content=birthday, trust="user_direct",
                                 confidence=1.0), actor="extractor")  # fmt: skip
    by_id = {q.id: q for q in persona.questions}
    asked = by_id[f"{persona.id}-q01"], by_id[f"{persona.id}-q04"]  # a birthday, a workplace
    for question in asked:
        assert await system.answer(persona.id, question) == "Pokhara."
    found, never = (system.stages[q.id] for q in asked)
    # Stored and found for the question, and still answered wrong: the model's part.
    assert (found.stored, found.retrieved, found.cited, found.correct) == (True, True, False, False)
    assert (found.lost, never.lost) == ("retrieved, answered wrong", "never stored")
    assert stage_lines(system.stages) == (
        "stages of 2 questions with an answer to keep: stored 1, retrieved 1, cited 0, "
        "correct 0; wrong ones lost: never stored 1, retrieved, answered wrong 1"
    )
    abstain = next(q for q in persona.questions if q.abstain or not q.accept)
    await system.answer(persona.id, abstain)
    assert abstain.id not in system.stages
