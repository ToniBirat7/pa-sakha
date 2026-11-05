import asyncio
import hashlib
import os
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast
from uuid import UUID, uuid7

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core import blob_sweep
from pa_sakha_core.blob_sweep import SweepCounts, sweep
from pa_sakha_core.crypto import seal
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.session import user_session
from pa_sakha_core.documents import LocalBlobStore, blob_key, store_document

Sessions = async_sessionmaker[AsyncSession]
NOW = datetime(2026, 10, 19, tzinfo=UTC)
OLD = NOW - timedelta(hours=25)
YOUNG = NOW - timedelta(hours=23)


def _put_at(blobs: LocalBlobStore, key: str, when: datetime, data: bytes = b"orphan") -> None:
    blobs.put(key, data)
    stamp = when.timestamp()
    os.utime(blobs.root / key, (stamp, stamp))


@pytest.mark.real_clock  # file times are the disk's; libfaketime shifts what stat says
async def test_local_sweep_counts_then_deletes_only_old_unnamed_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    blobs = LocalBlobStore(tmp_path)
    owner, other, named_id, legacy_id = uuid7(), uuid7(), uuid7(), uuid7()
    named = blob_key(owner, named_id, "0" * 64)
    legacy = f"{owner}/{legacy_id}"
    old_copy = blob_key(owner, named_id, "1" * 64)
    ghost = blob_key(owner, named_id, "5" * 64)
    orphan = blob_key(owner, uuid7(), "2" * 64)
    young = blob_key(owner, uuid7(), "3" * 64)
    other_orphan = blob_key(other, named_id, "4" * 64)
    _put_at(blobs, named, OLD, seal(b"0" * 32, 1, b"named", aad=b""))
    _put_at(blobs, legacy, OLD)
    _put_at(blobs, old_copy, OLD - timedelta(seconds=1))
    _put_at(blobs, ghost, OLD + timedelta(seconds=1), seal(b"0" * 32, 2, b"new", aad=b""))
    for key in (orphan, other_orphan):
        _put_at(blobs, key, OLD)
    _put_at(blobs, young, YOUNG)
    blobs.put("erased/record", b"deletion")
    blobs.put("undone/record", b"deletion")

    class Rows:
        def __init__(self, user_id: UUID) -> None:
            self.user_id = user_id

        async def execute(self, statement: object) -> Rows:
            del statement
            return self

        def tuples(self) -> list[tuple[UUID, str]]:
            return [(named_id, "0" * 64), (legacy_id, "f" * 64)] if self.user_id == owner else []

    @asynccontextmanager
    async def scoped(_: object, user_id: UUID) -> AsyncGenerator[Rows]:
        yield Rows(user_id)

    monkeypatch.setattr(blob_sweep, "user_session", scoped)

    async def inline[T](call: Callable[..., T], *args: object) -> T:
        return call(*args)

    monkeypatch.setattr(asyncio, "to_thread", inline)
    sessions = cast(Sessions, object())
    assert await sweep(sessions, blobs, now=NOW) == SweepCounts(7, 3, 0)
    assert blobs.get(orphan) and blobs.get(other_orphan)
    assert await sweep(sessions, blobs, apply=True, now=NOW) == SweepCounts(7, 3, 3)
    assert blobs.keys(f"{owner}/") == sorted([named, legacy, old_copy, young])
    assert blobs.keys(f"{other}/") == []
    assert blobs.keys("erased/") == ["erased/record"]
    assert blobs.keys("undone/") == ["undone/record"]


@pytest.mark.real_clock  # file times are the disk's; libfaketime shifts what stat says
async def test_sweep_crash_window_keeps_named_young_and_restore_objects(
    sessions: Sessions, keyring: Keyring, tmp_path: Path
) -> None:
    blobs = LocalBlobStore(tmp_path)
    owner = await create_account(sessions, keyring)
    other = await create_account(sessions, keyring)
    async with user_session(sessions, owner) as db:
        stored = await store_document(
            db, keyring, blobs, owner, name="file.txt", mime="text/plain",
            data=b"kept", mine=False,
        )  # fmt: skip
    [named] = blobs.keys(f"{owner}/")
    os.utime(tmp_path / named, (OLD.timestamp(), OLD.timestamp()))

    # A reseal keeps an older copy for backups. The attachment owns its whole file family.
    older_copy = blob_key(owner, stored.attachment_id, "1" * 64)
    _put_at(blobs, older_copy, OLD - timedelta(seconds=1))
    ghost_bytes = seal(b"0" * 32, 2, b"unfinished reseal", aad=b"")
    ghost = blob_key(owner, stored.attachment_id, hashlib.sha256(ghost_bytes).hexdigest())
    _put_at(blobs, ghost, OLD + timedelta(seconds=1), ghost_bytes)
    orphan = blob_key(owner, uuid7(), "2" * 64)
    _put_at(blobs, orphan, OLD)
    young = blob_key(owner, uuid7(), "3" * 64)
    _put_at(blobs, young, YOUNG)
    # The same attachment ID under another user must be checked in that user's scope.
    other_orphan = blob_key(other, stored.attachment_id, "4" * 64)
    _put_at(blobs, other_orphan, OLD)
    blobs.put("erased/record", b"account deletion")
    blobs.put("undone/record", b"item deletion")

    assert await sweep(sessions, blobs, now=NOW) == SweepCounts(6, 3, 0)
    assert blobs.get(orphan) and blobs.get(other_orphan)
    assert await sweep(sessions, blobs, apply=True, now=NOW) == SweepCounts(6, 3, 3)
    assert blobs.keys(f"{owner}/") == sorted([named, older_copy, young])
    assert blobs.keys(f"{other}/") == []
    assert blobs.keys("erased/") == ["erased/record"]
    assert blobs.keys("undone/") == ["undone/record"]
