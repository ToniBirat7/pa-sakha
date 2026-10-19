"""Remove uploaded files left behind when a process dies before its row commits.

Only UUID user prefixes contain row-owned files. Restore records under `erased/` and
`undone/` have no row by design and are never listed here. A live attachment owns all its
stored copies, including older copies kept for backup restore during key rotation.
"""

import argparse
import asyncio
import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.crypto import DecryptionError, key_version_of
from pa_sakha_core.db.models import Attachment
from pa_sakha_core.db.session import create_app_engine, create_sessionmaker, user_session
from pa_sakha_core.documents import BlobObject, BlobStore, blob_key, blob_prefix
from pa_sakha_core.settings import Settings

DEFAULT_GRACE = timedelta(hours=24)
_FILE = re.compile(r"([0-9a-f-]{36})(?:\.([0-9a-f]{64}))?")
log = logging.getLogger(__name__)


@dataclass(frozen=True)
class SweepCounts:
    scanned: int = 0
    orphaned: int = 0
    deleted: int = 0


def _attachment_id(key: str, user_id: UUID) -> UUID | None:
    prefix = f"{user_id}/"
    if not key.startswith(prefix):
        return None
    match = _FILE.fullmatch(key[len(prefix) :])
    if match is None:
        return None
    try:
        attachment_id = UUID(match.group(1))
    except ValueError:
        return None
    return attachment_id if str(attachment_id) == match.group(1) else None


async def _newer_copy(
    blobs: BlobStore,
    item: BlobObject,
    user_id: UUID,
    attachment_id: UUID,
    sha256: str,
    by_key: dict[str, BlobObject],
) -> bool:
    """An uncommitted reseal is newer than the row's copy and uses its key or a later one.

    Older copies may be needed by a database backup, so uncertainty keeps the file.
    """
    current = by_key.get(blob_key(user_id, attachment_id, sha256)) or by_key.get(
        blob_prefix(user_id, attachment_id)
    )
    if current is None or item.key == current.key or item.modified_at < current.modified_at:
        return False
    try:
        current_version = key_version_of(await asyncio.to_thread(blobs.get, current.key))
        item_version = key_version_of(await asyncio.to_thread(blobs.get, item.key))
    except FileNotFoundError, DecryptionError:
        return False
    return item_version >= current_version


async def sweep(
    sessions: async_sessionmaker[AsyncSession],
    blobs: BlobStore,
    *,
    apply: bool = False,
    grace: timedelta = DEFAULT_GRACE,
    now: datetime | None = None,
) -> SweepCounts:
    """Check each file under its owner's RLS scope, then count or remove old orphans."""
    if grace < timedelta(0):
        raise ValueError("grace must not be negative")
    cutoff = (now or datetime.now(UTC)) - grace
    scanned = orphaned = deleted = 0
    for user_id in await asyncio.to_thread(blobs.file_users):
        objects = await asyncio.to_thread(blobs.objects, f"{user_id}/")
        scanned += len(objects)
        by_key = {item.key: item for item in objects}
        old = [
            (item, attachment_id)
            for item in objects
            if item.modified_at <= cutoff
            if (attachment_id := _attachment_id(item.key, user_id)) is not None
        ]
        if not old:
            continue
        async with user_session(sessions, user_id) as db:
            rows = await db.execute(
                select(Attachment.id, Attachment.blob_sha256).where(Attachment.user_id == user_id)
            )
            named = {attachment_id: sha256 for attachment_id, sha256 in rows.tuples()}
        for item, attachment_id in old:
            sha256 = named.get(attachment_id)
            if sha256 is not None and not await _newer_copy(
                blobs, item, user_id, attachment_id, sha256, by_key
            ):
                continue
            orphaned += 1
            if apply:
                await asyncio.to_thread(blobs.delete, item.key)
                deleted += 1
    counts = SweepCounts(scanned, orphaned, deleted)
    log.info("blob sweep: scanned=%d orphaned=%d deleted=%d", scanned, orphaned, deleted)
    return counts


async def _cli(apply: bool, grace_hours: int) -> None:
    from pa_sakha_core.blobs import create_blob_store

    settings = Settings()
    engine = create_app_engine(settings)
    try:
        counts = await sweep(
            create_sessionmaker(engine),
            create_blob_store(settings),
            apply=apply,
            grace=timedelta(hours=grace_hours),
        )
        print(f"scanned={counts.scanned} orphaned={counts.orphaned} deleted={counts.deleted}")
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_core.blob_sweep")
    parser.add_argument("--apply", action="store_true", help="delete old orphaned files")
    parser.add_argument("--grace-hours", type=int, default=24)
    args = parser.parse_args()
    if args.grace_hours < 0:
        parser.error("--grace-hours must not be negative")
    asyncio.run(_cli(args.apply, args.grace_hours))


if __name__ == "__main__":
    main()
