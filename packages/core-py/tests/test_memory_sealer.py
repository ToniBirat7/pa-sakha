import json
from typing import cast
from unittest.mock import AsyncMock
from uuid import UUID

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from pa_sakha_core.crypto import field_aad, seal
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Fact
from pa_sakha_core.memory import gate
from pa_sakha_core.memory.gate import FactContent
from pa_sakha_core.memory.store import Sealer, load_facts


async def test_sealer_reuses_sensitivity_checks_without_changing_validation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id, key = UUID(int=1), bytes(range(32))
    keyring = AsyncMock(spec=Keyring)
    keyring.get.return_value = key
    sealer = Sealer(cast(AsyncSession, None), keyring, user_id)
    cases = (
        (2, "lives in", "Kathmandu", "low"),
        (3, "lives in", "Kathmandu", "low"),
        (4, "health", "knee pain", "high"),
        (5, "health", "knee pain", "high"),
    )
    payloads = [
        json.dumps(
            {"subject": "me", "predicate": predicate, "value": value, "sensitivity": "low"}
        ).encode()
        for _, predicate, value, _ in cases
    ]
    baseline = [FactContent.model_validate_json(raw).model_dump() for raw in payloads]
    original = gate.is_sensitive  # pyright: ignore[reportPrivateImportUsage]
    checked: list[str] = []

    def checking(text: str) -> bool:
        checked.append(text)
        return original(text)

    monkeypatch.setattr(gate, "is_sensitive", checking)
    for (number, _, _, expected), raw, before in zip(cases, payloads, baseline, strict=True):
        row_id = UUID(int=number)
        blob = seal(key, 1, raw, aad=field_aad(user_id, "facts", "content", row_id))
        opened = await sealer.open(FactContent, "facts", row_id, blob)
        assert opened.sensitivity == expected
        assert opened.model_dump() == before
    assert checked == ["lives in Kathmandu", "health knee pain"]
    keyring.get.assert_awaited_once()


async def test_slot_read_validates_only_matching_sealed_facts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id, key = UUID(int=1), bytes(range(32))
    rows: list[Fact] = []
    for number, predicate, value in (
        (2, "lives in", "Kathmandu"),
        (3, "works at", "a school"),
        (4, "lives in", "Pokhara"),
    ):
        row_id = UUID(int=number)
        raw = json.dumps({"subject": "me", "predicate": predicate, "value": value}).encode()
        rows.append(
            Fact(
                id=row_id,
                user_id=user_id,
                status="active",
                subject_entity_id=None,
                content=seal(key, 1, raw, aad=field_aad(user_id, "facts", "content", row_id)),
            )
        )
    mock_session = AsyncMock(spec=AsyncSession)
    mock_session.scalars.return_value = rows
    session = cast(AsyncSession, mock_session)
    keyring = AsyncMock(spec=Keyring)
    keyring.get.return_value = key
    all_facts = await load_facts(Sealer(session, keyring, user_id), session, about=None)
    checked: list[str] = []
    original = gate.is_sensitive  # pyright: ignore[reportPrivateImportUsage]

    def checking(text: str) -> bool:
        checked.append(text)
        return original(text)

    monkeypatch.setattr(gate, "is_sensitive", checking)
    matched = await load_facts(
        Sealer(session, keyring, user_id), session, about=None, predicate=" LIVES IN "
    )
    assert [(f.row.id, f.content.model_dump()) for f in matched] == [
        (f.row.id, f.content.model_dump()) for f in all_facts if f.content.predicate == "lives in"
    ]
    assert checked == ["lives in Kathmandu", "lives in Pokhara"]
