"""Model-free reproductions of the long-history memory misses."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import cast
from uuid import UUID

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Fact
from pa_sakha_core.memory import retrieve as retrieval
from pa_sakha_core.memory.gate import FactContent
from pa_sakha_core.memory.retrieve import Columns, Snapshot

NOW = datetime(2026, 12, 31, tzinfo=UTC)
USER = UUID(int=1)


@pytest.mark.parametrize(
    ("query", "facts", "wanted"),
    [
        (
            "Where do I work now?",
            [("works at", "Himal Pixel Labs", False), ("employer", "Phewa Analytics", True)],
            "Phewa Analytics",
        ),
        (
            "Ma aile kaha kaam garchu?",
            [("works at", "Vindhya Health Tech", True), ("employer", "Phewa Analytics", True)],
            "Phewa Analytics",
        ),
        (
            "Aajkal bihana ma ke piunchu?",
            [("drink preferences", "hot water in the morning instead of cola", False)],
            "hot water in the morning instead of cola",
        ),
    ],
)
async def test_current_values_are_retrievable_across_question_wording(
    monkeypatch: pytest.MonkeyPatch,
    query: str,
    facts: list[tuple[str, str, bool]],
    wanted: str,
) -> None:
    columns = Columns()
    for index, (predicate, value, pending) in enumerate(facts, start=1):
        content = FactContent(subject="me", predicate=predicate, value=value)
        row = cast(Fact, SimpleNamespace(
            id=UUID(int=index), kind="biographical", confidence=1.0, recorded_at=NOW,
            valid_to=None, status="pending" if pending else "active",
            subject_entity_id=None, object_entity_id=None,
        ))  # fmt: skip
        columns.add(row, content, {})
    memory = Snapshot(1, columns, {})

    async def loaded(*args: object, **kwargs: object) -> Snapshot:
        return memory

    monkeypatch.setattr(retrieval, "snapshot", loaded)
    hits = await retrieval.retrieve(
        cast(AsyncSession, None), cast(Keyring, None), USER, query, now=NOW,
        include_pending=True, mark_used=False,
    )  # fmt: skip
    assert wanted in [hit.content.value for hit in hits]


async def test_a_past_city_question_can_use_a_historical_candidate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    columns = Columns()
    for index, (value, valid_to) in enumerate(
        (("Kathmandu", NOW - timedelta(days=30)), ("Pokhara", None)), start=1
    ):
        content = FactContent(subject="me", predicate="lives in", value=value)
        row = cast(Fact, SimpleNamespace(
            id=UUID(int=index), kind="biographical", confidence=1.0, recorded_at=NOW,
            valid_to=valid_to, status="superseded" if valid_to else "active",
            subject_entity_id=None, object_entity_id=None,
        ))  # fmt: skip
        columns.add(row, content, {})

    async def loaded(*args: object, **kwargs: object) -> Snapshot:
        return Snapshot(1, columns, {})

    monkeypatch.setattr(retrieval, "snapshot", loaded)
    hits = await retrieval.retrieve(
        cast(AsyncSession, None), cast(Keyring, None), USER,
        "Which city did I live in before I moved?", now=NOW, mark_used=False,
    )  # fmt: skip
    assert "Kathmandu" in [hit.content.value for hit in hits]
