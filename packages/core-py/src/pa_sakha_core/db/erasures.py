"""Deletions that a restored database has not heard of.

A backup taken before an account was deleted still holds its rows and its wrapped keys, so
restoring one would bring the account back. Each deletion is therefore recorded outside the
database first, in the blob store, as the person's id and the time and nothing else; after a
restore, `replay` deletes every recorded account the restored database still holds, before
it takes traffic (docs/architecture/after-a-restore.md). A record is kept for `KEPT`, longer
than any backup is, and old ones are dropped whenever a new one is written.

    python -m pa_sakha_core.db.erasures replay
"""

import argparse
import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.accounts import delete_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import User
from pa_sakha_core.db.session import user_session
from pa_sakha_core.documents import BlobStore, LocalBlobStore

PREFIX = "erased/"
# RDS keeps automated backups for at most 35 days; ADR 0017 caps ours at 30.
KEPT = timedelta(days=35)


def record(blobs: BlobStore, user_id: UUID, now: datetime | None = None) -> None:
    """Write down that this account is being deleted. Called before the deletion, so a
    deletion that committed is always on record; `erase` takes the record back when the
    deletion failed."""
    now = now or datetime.now(UTC)
    for key in blobs.keys(PREFIX):
        try:
            old = _at(blobs, key) < now - KEPT
        except FileNotFoundError, ValueError:
            # Dropped by another deletion since the listing, or cut short when its process
            # ended: neither may stop this deletion, and the second is still a record.
            continue
        if old:
            blobs.delete(key)
    blobs.put(_key(user_id), now.isoformat().encode())


async def erase(
    sessions: async_sessionmaker[AsyncSession],
    keyring: Keyring,
    blobs: BlobStore,
    user_id: UUID,
    *,
    owed: tuple[str, str] | None = None,
) -> None:
    """Delete an account, on record first. Every deletion outside this module goes through
    here (a test holds it), so none is brought back by a restore."""
    await asyncio.to_thread(record, blobs, user_id)
    try:
        await delete_account(sessions, keyring, user_id, owed=owed)
    except Exception:
        # Not deleted, and the person, who saw an error, may keep the account: a record left
        # here would have a later replay delete an account in use. The row lock waits out
        # another deletion of the same account, and when this check fails too the record
        # stays, since the deletion may have committed.
        if await _held(sessions, user_id, lock=True):
            await asyncio.to_thread(blobs.delete, _key(user_id))
        raise


def recorded(blobs: BlobStore) -> list[UUID]:
    return [UUID(key.removeprefix(PREFIX)) for key in blobs.keys(PREFIX)]


def _key(user_id: UUID) -> str:
    return f"{PREFIX}{user_id}"


def _at(blobs: BlobStore, key: str) -> datetime:
    return datetime.fromisoformat(blobs.get(key).decode())


async def _held(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, *, lock: bool = False
) -> bool:
    """Whether this database holds the account."""
    there = select(User.id).where(User.id == user_id)
    async with user_session(sessions, user_id) as session:
        found = await session.scalar(there.with_for_update() if lock else there)
    return found is not None


async def replay(
    sessions: async_sessionmaker[AsyncSession], keyring: Keyring, blobs: BlobStore
) -> tuple[int, int]:
    """Delete every recorded account this database still holds: (records read, accounts
    deleted). Safe to run again, and on a database that was never restored."""
    people = recorded(blobs)
    deleted = 0
    for user_id in people:
        if not await _held(sessions, user_id):
            continue
        await delete_account(sessions, keyring, user_id)
        blobs.delete_user(user_id)
        deleted += 1
    return len(people), deleted


async def _cli() -> None:
    from pa_sakha_core.db.session import create_app_engine, create_sessionmaker
    from pa_sakha_core.keys import create_key_wrapper
    from pa_sakha_core.settings import Settings

    settings = Settings()
    engine = create_app_engine(settings)
    try:
        keyring = Keyring(create_key_wrapper(settings))
        blobs = LocalBlobStore(settings.blob_dir)
        read, deleted = await replay(create_sessionmaker(engine), keyring, blobs)
        print("deletions on record:", read, "accounts deleted again:", deleted)
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_core.db.erasures")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("replay", help="after a restore: delete again what was deleted since")
    parser.parse_args()
    asyncio.run(_cli())


if __name__ == "__main__":
    main()
