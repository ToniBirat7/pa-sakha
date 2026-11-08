"""Deletions that a restored database has not heard of.

A backup taken before an account was deleted still holds its rows and its wrapped keys, so
restoring one would bring the account back. Each deletion is therefore recorded outside the
database first, in the blob store, as the person's id and the time and nothing else; after a
restore, `replay` deletes every recorded account the restored database still holds, before
it takes traffic (docs/architecture/after-a-restore.md). A record is kept for `KEPT`, longer
than any backup is, and old ones are dropped by the daily blob sweep (`prune`).

    python -m pa_sakha_core.db.erasures replay
"""

import argparse
import asyncio
import logging
from datetime import UTC, datetime
from uuid import UUID, uuid7

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db import undone
from pa_sakha_core.db.accounts import delete_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Connection, DebugConsent, ReplyReport, TaskContext, User
from pa_sakha_core.db.session import user_session
from pa_sakha_core.db.undone import KEPT, Note, notes
from pa_sakha_core.debug import revoke
from pa_sakha_core.documents import BlobStore, delete_document
from pa_sakha_core.memory.store import forget
from pa_sakha_core.rights import delete_event, forget_episode

PREFIX = "erased/"
log = logging.getLogger(__name__)


def record(blobs: BlobStore, user_id: UUID, now: datetime | None = None) -> str:
    """Write down that this account is being deleted, under a key of this attempt's own; the
    key. Called before the deletion, so a deletion that committed is always on record;
    `erase` takes its own record back when the deletion failed, and never another attempt's,
    which may have committed. One write and nothing else, since the deletion waits on it."""
    now = now or datetime.now(UTC)
    key = f"{_key(user_id)}.{uuid7()}"
    blobs.put(key, now.isoformat().encode())
    return key


def prune(blobs: BlobStore, now: datetime) -> int:
    """Drops records older than `KEPT`; how many. Daily, from the blob sweep; in S3 the
    bucket's lifecycle rule drops them as well."""
    gone = 0
    for key in blobs.keys(PREFIX):
        try:
            old = _at(blobs, key) < now - KEPT
        except FileNotFoundError, ValueError:
            # Dropped by another process since the listing, or cut short when its process
            # ended: the second is still a record, and kept.
            continue
        if old:
            blobs.delete(key)
            gone += 1
    return gone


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
    mine = await asyncio.to_thread(record, blobs, user_id)
    try:
        await delete_account(sessions, keyring, user_id, owed=owed)
    except Exception:
        # Not deleted, and the person, who saw an error, may keep the account: a record left
        # here would have a later replay delete an account in use. The row lock waits out
        # another deletion of the same account, and when this check fails too the record
        # stays, since the deletion may have committed.
        if await _held(sessions, user_id, lock=True):
            await asyncio.to_thread(blobs.delete, mine)
        raise
    try:
        await asyncio.to_thread(undone.drop, blobs, user_id)
    except Exception as exc:
        # The account is deleted and on record: its notes say nothing a replay would act on
        # (it deletes the account first), and the daily sweep prunes them. The rest of the
        # deletion (the files, the sign-in provider) must still run.
        log.warning("the deleted account's notes were not dropped: %s", type(exc).__name__)


def recorded(blobs: BlobStore) -> list[UUID]:
    """Each account on record once, however many attempts recorded it (a key is
    `erased/<user id>.<attempt>`, or `erased/<user id>` as written before 2026-11-10)."""
    found = (UUID(key.removeprefix(PREFIX).split(".", 1)[0]) for key in blobs.keys(PREFIX))
    return list(dict.fromkeys(found))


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


async def replay_items(
    sessions: async_sessionmaker[AsyncSession], blobs: BlobStore
) -> tuple[int, int]:
    """Do again what people deleted short of their account, where this database holds it
    again: (notes read, deletions done again). Run after `replay`, which leaves nothing to
    do for an account that is gone."""
    noted = notes(blobs)
    done = 0
    for one in noted:
        if not await _held(sessions, one.user_id):
            continue
        stored: list[str] = []
        async with user_session(sessions, one.user_id) as session:
            if one.kind == "fact":
                again = await forget(session, one.user_id, one.row_id)
            elif one.kind == "event":
                again = await delete_event(session, one.user_id, one.row_id) is not None
            elif one.kind == "episode":
                again = await forget_episode(session, one.user_id, one.row_id)
            elif one.kind == "document":
                found = await delete_document(session, blobs, one.user_id, one.row_id)
                again, stored = found is not None, found or []
            elif one.kind == "report":
                gone = await session.execute(
                    delete(ReplyReport)
                    .where(ReplyReport.user_id == one.user_id, ReplyReport.id == one.row_id)
                    .returning(ReplyReport.id)
                )
                again = gone.scalar_one_or_none() is not None
            elif one.kind == "task_context":  # "Drop it" on a plan, dropped again
                dropped = await session.execute(
                    update(TaskContext)
                    .where(TaskContext.id == one.row_id, TaskContext.status != "dropped")
                    .values(status="dropped")
                    .returning(TaskContext.id)
                )
                again = dropped.scalar_one_or_none() is not None
            elif one.kind == "connection":  # a calendar the person disconnected, and its events
                gone = await session.execute(
                    delete(Connection)
                    .where(Connection.user_id == one.user_id, Connection.id == one.row_id)
                    .returning(Connection.id)
                )
                again = gone.scalar_one_or_none() is not None
            else:
                again = await _stop_sharing(session, one)
        for key in stored:  # after the commit, as the route does
            blobs.delete(key)
        done += again
    return len(noted), done


async def _stop_sharing(session: AsyncSession, one: Note) -> bool:
    """Sharing the person stopped is stopped again. Sharing they started afterwards, which a
    newer backup holds, is theirs to keep: starting it ended any sharing before it."""
    running = await session.scalar(
        select(DebugConsent.id).where(
            DebugConsent.user_id == one.user_id,
            DebugConsent.revoked_at.is_(None),
            DebugConsent.granted_at < one.at,
        )
    )
    if running is None:
        return False
    await revoke(session, one.user_id, one.at)
    return True


async def _cli() -> None:
    from pa_sakha_core.blobs import create_blob_store
    from pa_sakha_core.db.session import create_app_engine, create_sessionmaker
    from pa_sakha_core.keys import create_key_wrapper
    from pa_sakha_core.settings import Settings

    settings = Settings()
    engine = create_app_engine(settings)
    try:
        keyring = Keyring(create_key_wrapper(settings))
        blobs = create_blob_store(settings)
        sessions = create_sessionmaker(engine)
        read, deleted = await replay(sessions, keyring, blobs)
        print("deletions on record:", read, "accounts deleted again:", deleted)
        read, deleted = await replay_items(sessions, blobs)
        print("items and sharing on record:", read, "deleted or stopped again:", deleted)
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
