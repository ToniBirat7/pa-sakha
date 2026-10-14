"""Kinship queries should only follow the relation the user actually asked for."""

from datetime import UTC, datetime
from typing import cast
from uuid import UUID, uuid7

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.session import user_session
from pa_sakha_core.memory import retrieve as retrieval
from pa_sakha_core.memory.gate import Candidate, FactContent
from pa_sakha_core.memory.retrieve import Columns, Snapshot, retrieve
from pa_sakha_core.memory.store import remember

Sessions = async_sessionmaker[AsyncSession]
NOW = datetime(2026, 9, 26, tzinfo=UTC)


@pytest.mark.parametrize(
    ("facts", "query", "wanted", "unwanted"),
    [
        (
            [
                ("me", "dai", "Ram"),
                ("Ram", "lives in", "Pokhara"),
                ("me", "bhai", "Shyam"),
                ("Shyam", "lives in", "Butwal"),
            ],
            "mero dai kaha baschha?",
            "Pokhara",
            "Butwal",
        ),
        (
            [
                ("me", "sister", "Mina"),
                ("Mina", "lives in", "Ilam"),
                ("Srijana", "lives in", "Kathmandu"),
            ],
            "Where does Srijana didi live?",
            "Kathmandu",
            "Ilam",
        ),
        (
            [
                ("me", "mother", "Maya"),
                ("Maya", "lives in", "Kathmandu"),
                ("Rita", "wants to become", "mother"),
                ("Rita", "lives in", "Pokhara"),
            ],
            "Where does my mother live?",
            "Kathmandu",
            "Pokhara",
        ),
    ],
)
async def test_kin_terms_in_snapshot_without_database(
    monkeypatch: pytest.MonkeyPatch,
    facts: list[tuple[str, str, str]],
    query: str,
    wanted: str | None,
    unwanted: str,
) -> None:
    names = {person: str(uuid7()) for person in {s for s, _, _ in facts} - {"me"}}
    names.update({value: str(uuid7()) for s, _, value in facts if s == "me"})
    entity_names = {entity: [name.casefold()] for name, entity in names.items()}
    columns = Columns()
    for subject, predicate, value in facts:
        content = FactContent(subject=subject, predicate=predicate, value=value)
        entity = names.get(subject) or names.get(value)
        columns._append(  # pyright: ignore[reportPrivateUsage]
            str(uuid7()), "relationship", 1.0, NOW.timestamp(), None, False,
            [entity] if entity else [],
            [getattr(content, field) for field in retrieval.CONTENT_FIELDS], entity_names,
        )  # fmt: skip

    async def fake_snapshot(*args: object, **kwargs: object) -> Snapshot:
        return Snapshot(1, columns, entity_names)

    monkeypatch.setattr(retrieval, "snapshot", fake_snapshot)
    hits = await retrieve(
        cast(AsyncSession, None),
        cast(Keyring, None),
        UUID(int=1),
        query,
        now=NOW,
        mark_used=False,
    )
    values = [hit.content.value for hit in hits]
    if wanted is not None:
        assert wanted in values
    assert unwanted not in values


async def _ask(
    sessions: Sessions, keyring: Keyring, facts: list[FactContent], query: str
) -> list[str]:
    user = await create_account(sessions, keyring)
    for content in facts:
        async with user_session(sessions, user) as session:
            await remember(
                session,
                keyring,
                user,
                Candidate(kind="relationship", content=content, trust="user_direct", confidence=1),
                actor="extractor",
                now=NOW,
            )
    async with user_session(sessions, user) as session:
        hits = await retrieve(session, keyring, user, query, now=NOW, mark_used=False)
    return [hit.content.value for hit in hits]


async def test_dai_does_not_follow_bhai(sessions: Sessions, keyring: Keyring) -> None:
    values = await _ask(
        sessions,
        keyring,
        [
            FactContent(subject="me", predicate="dai", value="Ram"),
            FactContent(subject="Ram", predicate="lives in", value="Pokhara"),
            FactContent(subject="me", predicate="bhai", value="Shyam"),
            FactContent(subject="Shyam", predicate="lives in", value="Butwal"),
        ],
        "mero dai kaha baschha?",
    )
    assert "Pokhara" in values
    assert "Butwal" not in values


@pytest.mark.parametrize(
    ("facts", "query", "wanted", "unwanted"),
    [
        (
            [
                ("me", "sister", "Mina"),
                ("Mina", "lives in", "Ilam"),
                ("Srijana", "lives in", "Kathmandu"),
            ],
            "Where does Srijana didi live?",
            "Kathmandu",
            "Ilam",
        ),
        (
            [
                ("me", "mother", "Maya"),
                ("Maya", "lives in", "Kathmandu"),
                ("Rita", "wants to become", "mother"),
                ("Rita", "lives in", "Pokhara"),
            ],
            "Where does my mother live?",
            "Kathmandu",
            "Pokhara",
        ),
    ],
)
async def test_kin_hop_only_follows_named_relation(
    sessions: Sessions,
    keyring: Keyring,
    facts: list[tuple[str, str, str]],
    query: str,
    wanted: str,
    unwanted: str,
) -> None:
    values = await _ask(
        sessions,
        keyring,
        [FactContent(subject=s, predicate=p, value=v) for s, p, v in facts],
        query,
    )
    assert wanted in values
    assert unwanted not in values
