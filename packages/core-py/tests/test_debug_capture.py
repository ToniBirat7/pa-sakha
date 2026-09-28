"""Consented debug capture (#70): kept only while the user shares, sealed, never in a span,
never for crisis turns, read only through a recorded break-glass, gone on revoke or expiry."""

import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from pydantic_ai import Agent
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from pa_sakha_core.chat import take_turn
from pa_sakha_core.db.accounts import create_account, delete_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import DebugCapture, DebugRead
from pa_sakha_core.db.session import user_session
from pa_sakha_core.debug import grant, purge, read_capture, revoke, sharing
from pa_sakha_core.llm.registry import load_registry
from pa_sakha_core.llm.router import Router
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.settings import Settings
from pa_sakha_core.telemetry import configure_tracing

CANARY = "CANARY-debug-9c1e-private"
KTM = "Asia/Kathmandu"
Sessions = async_sessionmaker[AsyncSession]


@pytest.fixture
def tracing() -> Iterator[tuple[InMemorySpanExporter, TracerProvider]]:
    memory = InMemorySpanExporter()
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    provider = configure_tracing(settings, memory)
    assert provider is not None
    yield memory, provider
    Agent.instrument_all(False)
    provider.shutdown()


def _echo(risk: str = "none") -> FunctionModel:
    """Answers text agents with the canary, and chat agents with a reply at `risk`."""

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages
        if info.output_tools:
            reply = {"reply": f"Noted {CANARY}", "risk": risk}
            return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, reply)])
        return ModelResponse(parts=[TextPart(f"You wrote: {CANARY}")], model_name="gpt-6-luna")

    return FunctionModel(respond, model_name="gpt-6-luna")


def _runtime(
    sessions: Sessions, keyring: Keyring, model: FunctionModel, tracer: TracerProvider | None = None
) -> LlmRuntime:
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    router = Router(load_registry(), settings, lambda endpoint: model)
    return LlmRuntime(router, sessions, tracer, keyring)


async def _captures(sessions: Sessions, user: Any) -> int:
    async with user_session(sessions, user) as db:
        return await db.scalar(select(func.count()).select_from(DebugCapture)) or 0


async def _share(sessions: Sessions, user: Any, days: int = 7) -> None:
    async with user_session(sessions, user) as db:
        await grant(db, user, days, datetime.now(UTC))


async def test_nothing_is_kept_unless_the_user_shares(sessions: Sessions, keyring: Keyring) -> None:
    user = await create_account(sessions, keyring)
    runtime = _runtime(sessions, keyring, _echo())
    await runtime.run(Agent(), f"Dear diary {CANARY}", user_id=user, tier="fast")
    assert await _captures(sessions, user) == 0
    await _share(sessions, user)
    await runtime.run(Agent(), f"Dear diary {CANARY}", user_id=user, tier="fast")
    await runtime.run(Agent(), "Kept?", user_id=user, tier="fast", capture=False)
    assert await _captures(sessions, user) == 1


async def test_a_capture_is_sealed_and_only_its_id_reaches_the_trace(
    tracing: tuple[InMemorySpanExporter, TracerProvider],
    sessions: Sessions,
    keyring: Keyring,
    owner_engine: AsyncEngine,
) -> None:
    exported, provider = tracing
    user = await create_account(sessions, keyring)
    await _share(sessions, user)
    runtime = _runtime(sessions, keyring, _echo(), provider)
    await runtime.run(Agent(), f"Dear diary {CANARY}", user_id=user, tier="fast")
    provider.force_flush()
    spans = exported.get_finished_spans()
    everything = json.dumps([dict(s.attributes or {}) for s in spans], default=str)
    assert CANARY not in everything
    (turn,) = [s for s in spans if s.name == "pa_sakha.turn"]
    capture_id = (turn.attributes or {})["pa_sakha.debug_capture_id"]
    async with owner_engine.connect() as connection:
        stored = await connection.scalar(
            text("SELECT content FROM debug_captures WHERE id = :id"), {"id": capture_id}
        )
    assert stored is not None and CANARY.encode() not in bytes(stored)


async def test_crisis_turns_are_never_kept(sessions: Sessions, keyring: Keyring) -> None:
    user = await create_account(sessions, keyring)
    await _share(sessions, user)
    now = datetime(2026, 9, 28, 6, 0, tzinfo=UTC)
    calm = _runtime(sessions, keyring, _echo("none"))
    await take_turn(calm, sessions, keyring, user, "Plan my morning", KTM, now=now)
    assert await _captures(sessions, user) == 1
    flagged = _runtime(sessions, keyring, _echo("crisis"))
    result = await take_turn(flagged, sessions, keyring, user, "Plan it all", KTM, now=now)
    assert result.crisis and await _captures(sessions, user) == 1
    # In crisis mode (a day after that), even calm turns are not kept.
    later = now + timedelta(hours=2)
    await take_turn(calm, sessions, keyring, user, "Thanks", KTM, now=later)
    assert await _captures(sessions, user) == 1


async def test_forwarded_content_is_never_kept(sessions: Sessions, keyring: Keyring) -> None:
    user = await create_account(sessions, keyring)
    await _share(sessions, user)

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        del messages
        output = {"summary": "an invoice"} if not info.function_tools else {"reply": "Seen."}
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, output)])

    runtime = _runtime(sessions, keyring, FunctionModel(respond, model_name="gpt-6-luna"))
    await take_turn(
        runtime, sessions, keyring, user, "What is this?", KTM, forwarded=f"Invoice {CANARY}"
    )
    async with user_session(sessions, user) as db:
        kept = list(await db.scalars(select(DebugCapture)))
    assert len(kept) == 1  # the planner's turn, which saw only handles
    reader = await read_capture(sessions, keyring, kept[0].id, "ops", "test: forwarded turn")
    assert reader is not None and CANARY not in reader


async def test_a_read_is_break_glass_recorded_first_and_shown_to_the_user(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    await _share(sessions, user)
    await _runtime(sessions, keyring, _echo()).run(
        Agent(), f"Dear diary {CANARY}", user_id=user, tier="fast"
    )
    async with user_session(sessions, user) as db:
        capture_id = await db.scalar(select(DebugCapture.id))
    assert capture_id is not None
    with pytest.raises(ValueError, match="reason"):
        await read_capture(sessions, keyring, capture_id, "ops", " ")
    messages = await read_capture(sessions, keyring, capture_id, "asha-ops", "wrong plan, #999")
    assert messages is not None and CANARY in messages
    async with user_session(sessions, user) as db:
        state = await sharing(db, user, datetime.now(UTC))
    assert [(r.operator, r.reason) for r in state.reads] == [("asha-ops", "wrong plan, #999")]
    assert state.captures == 1 and state.expires_at is not None
    stranger = await create_account(sessions, keyring)
    async with user_session(sessions, stranger) as db:
        assert await db.scalar(select(func.count()).select_from(DebugRead)) == 0
        assert await db.scalar(select(func.count()).select_from(DebugCapture)) == 0


async def test_revoking_deletes_what_was_shared_and_stops_capture(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    runtime = _runtime(sessions, keyring, _echo())
    await _share(sessions, user)
    await runtime.run(Agent(), "one", user_id=user, tier="fast")
    async with user_session(sessions, user) as db:
        assert await revoke(db, user, datetime.now(UTC)) == 1
    await runtime.run(Agent(), "two", user_id=user, tier="fast")
    assert await _captures(sessions, user) == 0
    async with user_session(sessions, user) as db:
        with pytest.raises(ValueError, match="1 to 7"):
            await grant(db, user, 8, datetime.now(UTC))


async def test_expired_consent_and_captures_end_on_their_own(
    sessions: Sessions, keyring: Keyring, owner_engine: AsyncEngine
) -> None:
    user = await create_account(sessions, keyring)
    runtime = _runtime(sessions, keyring, _echo())
    await _share(sessions, user, days=1)
    await runtime.run(Agent(), "kept", user_id=user, tier="fast")
    # Time passes; the app role itself may not move an expiry.
    async with owner_engine.begin() as connection:
        for table in ("debug_captures", "debug_consents"):
            await connection.execute(
                text(
                    f"UPDATE {table} SET expires_at = now() - interval '1 second' "
                    "WHERE user_id = :u"
                ),
                {"u": user},
            )
    await runtime.run(Agent(), "not kept", user_id=user, tier="fast")
    assert await purge(sessions) >= 1
    assert await _captures(sessions, user) == 0


async def test_deleting_the_account_takes_the_captures(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    await _share(sessions, user)
    await _runtime(sessions, keyring, _echo()).run(Agent(), "kept", user_id=user, tier="fast")
    async with user_session(sessions, user) as db:
        capture_id = await db.scalar(select(DebugCapture.id))
    assert capture_id is not None
    await delete_account(sessions, keyring, user)
    assert await read_capture(sessions, keyring, capture_id, "ops", "after deletion") is None
