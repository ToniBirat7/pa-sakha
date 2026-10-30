import ast
import json
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode
from pydantic_ai import Agent
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.usage import RequestUsage
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import User
from pa_sakha_core.db.session import user_session
from pa_sakha_core.llm.registry import load_registry
from pa_sakha_core.llm.router import Router
from pa_sakha_core.llm.runtime import LlmRuntime, spent_today
from pa_sakha_core.settings import Settings
from pa_sakha_core.telemetry import (
    ALLOWED_KEYS,
    AllowlistSpanExporter,
    configure_tracing,
    instrument_agents,
    redact,
)

CANARY = "CANARY-7f3a-private-journal"
Sessions = async_sessionmaker[AsyncSession]
_REVIEWED_ATTRIBUTE_CALLS = {
    ("packages/core-py/src/pa_sakha_core/telemetry.py", 75): (
        "ReadableSpan receives the mapping filtered by is_allowed in redact."
    ),
}


def _dump(span: ReadableSpan) -> str:
    """Everything an exporter would send for this span, as one searchable string."""
    return json.dumps(
        {
            "name": span.name,
            "attributes": dict(span.attributes or {}),
            "events": [(e.name, dict(e.attributes or {})) for e in span.events],
            "status": span.status.description,
            "resource": dict(span.resource.attributes),
        },
        default=str,
    )


@pytest.fixture
def tracing() -> Iterator[tuple[InMemorySpanExporter, TracerProvider]]:
    memory = InMemorySpanExporter()
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    provider = configure_tracing(settings, memory)
    assert provider is not None
    yield memory, provider
    Agent.instrument_all(False)
    provider.shutdown()


def test_allowlist_drops_content_attributes_exception_messages_and_status_text() -> None:
    memory = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(AllowlistSpanExporter(memory)))
    tracer = provider.get_tracer("test")
    with tracer.start_as_current_span("chat gpt-6-luna") as span:
        span.set_attributes(
            {
                "gen_ai.request.model": "gpt-6-luna",
                "gen_ai.usage.input_tokens": 12,
                "pa_sakha.tier": "fast",
                "pa_sakha.unlisted": CANARY,
                "gen_ai.input.messages": CANARY,
                "gen_ai.tool.definitions": CANARY,
                "pydantic_ai.all_messages": CANARY,
                "url.path": f"/v1/events/{CANARY}",
                "user.id": CANARY,
            }
        )
        span.record_exception(ValueError(CANARY))
        span.set_status(StatusCode.ERROR, CANARY)
    [out] = memory.get_finished_spans()
    assert CANARY not in _dump(out)
    assert dict(out.attributes or {}) == {
        "gen_ai.request.model": "gpt-6-luna",
        "gen_ai.usage.input_tokens": 12,
        "pa_sakha.tier": "fast",
    }
    assert [dict(e.attributes or {}) for e in out.events] == [{"exception.type": "ValueError"}]
    assert out.status.status_code is StatusCode.ERROR


def test_redact_drops_unlisted_pa_sakha_attribute() -> None:
    memory = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(memory))
    with provider.get_tracer("test").start_as_current_span("test") as span:
        span.set_attribute("pa_sakha.unlisted", CANARY)
    [raw] = memory.get_finished_spans()
    assert "pa_sakha.unlisted" in (raw.attributes or {})
    assert "pa_sakha.unlisted" not in (redact(raw).attributes or {})


def _unreviewed_span_attributes(source: str, path: str) -> list[str]:
    unknown: list[str] = []
    for node in ast.walk(ast.parse(source, filename=path)):
        if not isinstance(node, ast.Call) or (path, node.lineno) in _REVIEWED_ATTRIBUTE_CALLS:
            continue
        if isinstance(node.func, ast.Attribute):
            method = node.func.attr
        elif isinstance(node.func, ast.Name):
            method = node.func.id
        else:
            method = None
        keys: list[ast.expr] = []
        mappings: list[ast.expr] = []
        if method == "set_attribute":
            keys.extend(node.args[:1])
            keys.extend(keyword.value for keyword in node.keywords if keyword.arg == "key")
        if method == "set_attributes":
            mappings.extend(node.args[:1])
        mappings.extend(keyword.value for keyword in node.keywords if keyword.arg == "attributes")
        if method in ("set_attribute", "set_attributes") or mappings:
            for arg in node.args:
                if isinstance(arg, ast.Starred):
                    unknown.append(f"{path}:{arg.lineno}: starred span arguments")
            for keyword in node.keywords:
                if keyword.arg is None:
                    unknown.append(f"{path}:{keyword.value.lineno}: spread span arguments")
        for mapping in mappings:
            if not isinstance(mapping, ast.Dict):
                unknown.append(f"{path}:{mapping.lineno}: non-dict span attributes mapping")
                continue
            for key, value in zip(mapping.keys, mapping.values, strict=True):
                if key is None:
                    unknown.append(f"{path}:{value.lineno}: spread span attributes mapping")
                else:
                    keys.append(key)
        for key in keys:
            if not isinstance(key, ast.Constant) or not isinstance(key.value, str):
                unknown.append(f"{path}:{key.lineno}: non-literal span attribute key")
            elif key.value.startswith("pa_sakha.") and key.value not in ALLOWED_KEYS:
                unknown.append(f"{path}:{key.lineno}: {key.value}")
    return unknown


@pytest.mark.parametrize(
    ("source", "problem"),
    [
        ('span.set_attribute(f"pa_sakha.{name}", 1)', "non-literal"),
        ('span.set_attribute(f"other.{name}", 1)', "non-literal"),
        ("span.set_attribute(key, 1)", "non-literal"),
        ("set_attribute(key, 1)", "non-literal"),
        ("span.set_attribute(holder.key, 1)", "non-literal"),
        ("span.set_attribute(make_key(), 1)", "non-literal"),
        ('span.set_attribute("pa_sakha.tier", "fast")', None),
        ('span.set_attribute("pa_sakha.unlisted", 1)', "pa_sakha.unlisted"),
        ("span.set_attributes({key: 1})", "non-literal"),
        ('tracer.start_span("test", attributes={key: 1})', "non-literal"),
        ("span.set_attributes(attrs)", "non-dict"),
        ("span.set_attributes({**attrs})", "spread span attributes mapping"),
        ("span.set_attribute(**attrs)", "spread span arguments"),
        ("span.set_attributes(*attrs)", "starred span arguments"),
        ('tracer.start_span("test", attributes=make_attrs())', "non-dict"),
    ],
)
def test_source_span_attribute_scanner(source: str, problem: str | None) -> None:
    issues = _unreviewed_span_attributes(source, "snippet.py")
    if problem is None:
        assert issues == []
    else:
        assert any(problem in issue for issue in issues), issues


def test_source_span_attributes_are_allowlisted() -> None:
    root = Path(__file__).resolve().parents[3]
    unknown: list[str] = []
    for directory in ("packages", "services", "evals"):
        for path in (root / directory).rglob("*.py"):
            if "tests" not in path.parts:
                unknown.extend(
                    _unreviewed_span_attributes(path.read_text(), path.relative_to(root).as_posix())
                )
    assert not unknown, "Unreviewed span attributes:\n" + "\n".join(unknown)


def test_no_endpoint_means_no_tracing() -> None:
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    assert configure_tracing(settings) is None


def _canary_agent() -> tuple[Agent[None, str], FunctionModel]:
    def model(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        usage = RequestUsage(input_tokens=40, output_tokens=10)
        if len(messages) == 1:
            return ModelResponse(
                parts=[ToolCallPart("recall", {"query": CANARY})],
                usage=usage,
                model_name="gpt-6-luna",
            )
        return ModelResponse(
            parts=[TextPart(f"You wrote: {CANARY}")], usage=usage, model_name="gpt-6-luna"
        )

    agent = Agent(instructions=f"Persona notes: {CANARY}")

    @agent.tool_plain
    def recall(query: str) -> str:  # pyright: ignore[reportUnusedFunction]
        return f"memory: {CANARY} {query}"

    return agent, FunctionModel(model, model_name="gpt-6-luna")


async def test_agent_instrumentation_alone_captures_no_content() -> None:
    """Layer one without the allowlist: Pydantic AI itself must not record content."""
    memory = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(memory))
    instrument_agents(provider)
    try:
        agent, model = _canary_agent()
        result = await agent.run(f"Dear diary {CANARY}", model=model)
    finally:
        Agent.instrument_all(False)
    assert CANARY in result.output
    spans = memory.get_finished_spans()
    assert spans and all(CANARY not in _dump(s) for s in spans)


async def test_a_metered_turn_exports_metadata_but_never_content(
    tracing: tuple[InMemorySpanExporter, TracerProvider], sessions: Sessions, keyring: Keyring
) -> None:
    exported, provider = tracing
    agent, model = _canary_agent()
    registry = load_registry()
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    router = Router(registry, settings, lambda e: model)
    runtime = LlmRuntime(router, sessions, tracer_provider=provider)
    user = await create_account(sessions, keyring)
    result = await runtime.run(agent, f"Dear diary {CANARY}", user_id=user, tier="fast")
    assert CANARY in result.output  # the canary really flowed through the run

    spans = exported.get_finished_spans()
    dumps = [_dump(s) for s in spans]
    assert all(CANARY not in d and str(user) not in d for d in dumps)

    [turn] = [s for s in spans if s.name == "pa_sakha.turn"]
    async with user_session(sessions, user) as session:
        subject = await session.scalar(select(User.telemetry_subject).where(User.id == user))
        spent = (await spent_today(session, user)).usd
    attrs: dict[str, Any] = dict(turn.attributes or {})
    assert attrs["pa_sakha.subject"] == str(subject)
    assert (attrs["pa_sakha.tier"], attrs["pa_sakha.calls"]) == ("fast", 2)
    assert Decimal(str(attrs["pa_sakha.cost_usd"])) == spent
    chats = [dict(s.attributes or {}) for s in spans if s.name.startswith("chat ")]
    assert chats and all(c["gen_ai.usage.input_tokens"] == 40 for c in chats)


async def test_usage_daily_is_cost_per_user_per_day_and_row_isolated(
    sessions: Sessions, keyring: Keyring
) -> None:
    registry = load_registry()
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    runtime = LlmRuntime(
        Router(
            registry,
            settings,
            lambda e: FunctionModel(
                lambda m, i: ModelResponse(
                    parts=[TextPart("ok")],
                    usage=RequestUsage(input_tokens=5, output_tokens=5),
                    model_name=e.model,
                ),
                model_name=e.model,
            ),
        ),
        sessions,
    )
    alice = await create_account(sessions, keyring)
    bob = await create_account(sessions, keyring)
    for _ in range(3):
        await runtime.run(Agent(), "hi", user_id=alice, tier="fast")
    async with user_session(sessions, alice) as session:
        rows = (
            await session.execute(text("SELECT user_id, calls, cost_usd FROM usage_daily"))
        ).all()
        spent = (await spent_today(session, alice)).usd
    assert [(r.user_id, r.calls) for r in rows] == [(alice, 3)]
    assert rows[0].cost_usd == spent
    async with user_session(sessions, bob) as session:
        assert (await session.execute(text("SELECT * FROM usage_daily"))).all() == []
