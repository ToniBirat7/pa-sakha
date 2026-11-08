"""What a person deleted or withdrew, short of their account, that a restored database has
not heard of: a fact or an episode forgotten, a capture or a document deleted, sharing
stopped.

A backup taken before holds the row again, so each is written down outside the database, in
the blob store, as a name and nothing else: the time, the kind, the person's id and the
row's id. After a restore `erasures.replay_items` does each again
(docs/architecture/after-a-restore.md). The functions that delete write the note themselves,
so no caller can leave it out; a process says where notes are kept once, at its start
(`keep_in`), and one that never does (an eval, a test of something else) keeps none.
"""

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Literal, cast, get_args
from uuid import UUID

if TYPE_CHECKING:
    from pa_sakha_core.documents import BlobStore

PREFIX = "undone/"
# RDS keeps automated backups for at most 35 days; ADR 0017 caps ours at 30.
KEPT = timedelta(days=35)
STAMP = "%Y%m%dT%H%M%S%f"

Kind = Literal[
    "fact", "event", "document", "sharing", "episode", "report", "task_context", "connection"
]


@dataclass(frozen=True)
class Note:
    at: datetime
    kind: Kind
    user_id: UUID
    row_id: UUID  # for sharing, which is the person's as a whole, their own id


_kept_in: BlobStore | None = None


def keep_in(blobs: BlobStore | None) -> BlobStore | None:
    """Returns the store kept before, for an app that stops to hand back."""
    global _kept_in
    before, _kept_in = _kept_in, blobs
    return before


async def note(user_id: UUID, kind: Kind, row_id: UUID, now: datetime | None = None) -> None:
    """Written inside the deleting transaction, before its commit: a deletion that committed
    is always noted. One that then failed leaves a note of something its owner asked to have
    deleted, which a replay would delete."""
    if _kept_in is not None:
        new = Note(now or datetime.now(UTC), kind, user_id, row_id)
        await asyncio.to_thread(write, _kept_in, new)


def write(blobs: BlobStore, new: Note) -> None:
    """One write and nothing else: the deleting transaction waits on it, so old notes are
    pruned by the daily sweep (`prune`), not here, where listing every person's notes each
    time grew with everyone's deletions (hardening backlog B6)."""
    stamp = new.at.astimezone(UTC).strftime(STAMP)
    blobs.put(f"{PREFIX}{stamp}.{new.kind}.{new.user_id}.{new.row_id}", b"")


def prune(blobs: BlobStore, now: datetime) -> int:
    """Drops notes older than `KEPT`, longer than any backup is kept; how many. Daily, from
    the blob sweep; in S3 the bucket's lifecycle rule drops them as well."""
    gone = 0
    for key in blobs.keys(PREFIX):
        try:
            old = _read(key).at < now - KEPT
        except ValueError:
            continue  # not a note: `notes` will say so
        if old:
            blobs.delete(key)
            gone += 1
    return gone


def drop(blobs: BlobStore, user_id: UUID) -> None:
    """The person's account is deleted and on record as a whole: notes of what they deleted
    before have nothing left to say, and name them no longer."""
    for key in blobs.keys(PREFIX):
        try:
            theirs = _read(key).user_id == user_id
        except ValueError:
            continue
        if theirs:
            blobs.delete(key)


def notes(blobs: BlobStore) -> list[Note]:
    """Oldest first."""
    return [_read(key) for key in blobs.keys(PREFIX)]


def _read(key: str) -> Note:
    stamp, kind, user_id, row_id = key.removeprefix(PREFIX).split(".")
    if kind not in get_args(Kind):
        raise ValueError(f"not a kind of note: {kind}")
    at = datetime.strptime(stamp, STAMP).replace(tzinfo=UTC)
    return Note(at, cast("Kind", kind), UUID(user_id), UUID(row_id))
