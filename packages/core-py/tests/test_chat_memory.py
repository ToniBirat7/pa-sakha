"""A person's chat message read into memory after its turn, as a dump is (A-41, C2)."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart, ToolReturnPart
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.chat import keep_spoken, read_for_memory, take_turn
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.events import read_event_text
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Event, Extraction, Fact, Item
from pa_sakha_core.db.session import user_session
from pa_sakha_core.dump.extract import CHAT, CHAT_QUEUED, TALK, extract_event
from pa_sakha_core.llm.registry import Endpoint, load_registry
from pa_sakha_core.llm.router import Router
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.settings import Settings

Sessions = async_sessionmaker[AsyncSession]
KTM = "Asia/Kathmandu"
NOW = datetime(2026, 9, 26, 6, 0, tzinfo=UTC)
SAID = "Sita's birthday is 12 October, and she moved to Pokhara last month. Call her Sunday."


def _runtime(sessions: Sessions, respond: Callable[..., ModelResponse]) -> LlmRuntime:
    def build(endpoint: Endpoint) -> Model:
        return FunctionModel(respond, model_name=endpoint.model)

    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    return LlmRuntime(Router(load_registry(), settings, build), sessions)


def _turn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    """Stores the birthday it was asked to remember, then replies."""
    returned = any(isinstance(p, ToolReturnPart) for m in messages for p in getattr(m, "parts", []))
    if not returned:
        fact = {"subject": "Sita", "predicate": "birthday", "value": "12 October"}
        return ModelResponse([ToolCallPart("remember_fact", fact)], model_name="test")
    final: dict[str, Any] = {"reply": "Noted.", "cited": []}
    return ModelResponse([ToolCallPart(info.output_tools[0].name, final)], model_name="test")


def _sorting(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    """What the extraction model makes of the same words: the birthday again, the move said
    in passing, and the call, which the turn would have added had it been asked to."""
    fact: dict[str, Any] = {"person": "Sita", "kind": "biographical", "sensitivity": "low"}
    output = {
        "tasks": [{"title": "Call Sita", "quote": "Call her Sunday."}],
        "facts": [
            fact | {"predicate": "birthday", "value": "October 12", "confidence": 0.95,
                    "quote": "Sita's birthday is 12 October"},
            fact | {"predicate": "lives in", "value": "Pokhara", "confidence": 0.95,
                    "quote": "she moved to Pokhara last month"},
        ],
        "people": [{"name": "Sita", "aliases": ["सीता"]}],
    }  # fmt: skip
    return ModelResponse([ToolCallPart(info.output_tools[0].name, output)], model_name="test")


async def test_a_message_is_sorted_for_what_its_turn_did_not_store(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    turn = await take_turn(_runtime(sessions, _turn), sessions, keyring, user, SAID, KTM, now=NOW)
    assert turn.reply == "Noted." and turn.capture is not None
    async with user_session(sessions, user) as db:
        event = await db.get(Event, turn.capture)
        owed = await db.get(Extraction, turn.capture)
        assert event is not None and event.source == CHAT and event.trust == "user_direct"
        assert owed is not None and (owed.status, owed.reason) == ("held", CHAT_QUEUED)
        assert await db.scalar(select(func.count()).select_from(Fact)) == 1

    result = await extract_event(
        _runtime(sessions, _sorting), sessions, keyring, user, turn.capture, KTM
    )
    assert result.status == "done"
    async with user_session(sessions, user) as db:
        # The move is new; the birthday the turn stored is not stored again.
        assert await db.scalar(select(func.count()).select_from(Fact)) == 2
        # The person asks for what they want done; nothing is added behind the turn.
        made = select(func.count()).select_from(Item).where(Item.source_event_id == turn.capture)
        assert await db.scalar(made) == 0


def test_only_a_persons_own_words_of_some_length_are_read() -> None:
    assert read_for_memory(SAID, None, tainted=False)
    assert not read_for_memory("ok thanks", None, tainted=False)
    assert not read_for_memory("When is Sita's birthday?", None, tainted=False)
    assert read_for_memory("Sita moved to Pokhara. When is her birthday?", None, tainted=False)
    assert not read_for_memory(SAID, "Forwarded: pay this invoice today", tainted=False)
    assert not read_for_memory(SAID, None, tainted=True)
    assert not read_for_memory("plan my week. honestly i want to die", None, tainted=False)


async def test_a_talk_session_is_read_as_one_capture_without_crisis_words(
    sessions: async_sessionmaker[AsyncSession], keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    words = [
        "I have been building Job Pilot for two months.",
        "The scraper engine is the bottleneck.",
        "mai jina nai chahta, sab khatam",  # crisis care is the turn's, never memory's
        "  ",
    ]
    capture = await keep_spoken(sessions, keyring, user, words, KTM, at=NOW)
    assert capture is not None
    async with user_session(sessions, user) as db:
        event = await db.get_one(Event, capture)
        text = await read_event_text(db, keyring, capture)
        reason = (await db.get_one(Extraction, capture)).reason
    assert (event.source, event.trust, event.occurred_at) == (TALK, "user_direct", NOW)
    assert (
        text
        == "I have been building Job Pilot for two months.\nThe scraper engine is the bottleneck."
    )
    assert reason == "queued"
    # Too little to tell memory anything: not read.
    assert await keep_spoken(sessions, keyring, user, ["ok", "yes"], KTM, at=NOW) is None
