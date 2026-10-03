"""A person's sealed content, sealed again under a new data key (report 25 section 4, A-47).

This is the rotation that answers a data key that may have been seen: a new key, and every
row the old one sealed rewritten under the new one. Rows are rewritten as bytes: opened with
the key their header names, sealed with the same associated data, never parsed.

It runs as its own database role, `pa_sakha_rotator`, which may change `content` in the
sealed tables and nothing else. The app role's grants stay as they are: the audit log, events,
messages and fact versions stay append-only for it. Row-level security binds the rotator as it
binds the app, so a run sees one person.

Safe to stop anywhere and to run again. Which rows are left is read from the rows themselves
(the key version is in the first bytes of each, in the clear), each batch is one transaction,
and a row is replaced only if it still holds the bytes that were read, so a row a writer
changed meanwhile is left to that writer.

An uploaded file's bytes are outside Postgres, so a row and its file cannot change together.
The file is sealed again into a new object beside the old one, and then the row is moved to
name it; a stop in between leaves the row naming the old object, which still opens. The old
object is left in place: a database restored to before the rotation still names it.

Not here yet: destroying the old key version (and the old objects with it), and the queue
that runs this for a person. Until then an old version is kept, and stays readable.
"""

import hashlib
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from pa_sakha_core.crypto import (
    DecryptionError,
    field_aad,
    header,
    key_version_of,
    open_sealed,
    seal,
)
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.sealed import BLOB, SEALED, Sealed
from pa_sakha_core.db.session import user_session
from pa_sakha_core.documents import BlobStore, blob_key, sealed_bytes
from pa_sakha_core.memory.store import one_writer
from pa_sakha_core.settings import Settings

ROTATOR_ROLE = "pa_sakha_rotator"
BATCH = 200  # rows in one transaction; a stop loses one batch at most
# Memory's writers take the person's row lock before they touch these, and a change to them
# takes it by trigger; a batch here takes it first too, and holds it for that batch only.
MEMORY = ("entities", "facts", "fact_versions")
# Never sealed again in place: dropped when the rotation starts, and built again by its one
# writer, `retrieve.store_index` (ADR 0026). Until then retrieval decrypts the facts.
REBUILT = "memory_index_segments"
# Memory first; pages last, since a change to a fact, an entity or an item drops the pages
# that cite it, and what is left is sealed again.
ORDER = (
    *(p for p in SEALED if p.table in MEMORY),
    *(p for p in SEALED if p.table not in (*MEMORY, REBUILT, "pages")),
    *(p for p in SEALED if p.table == "pages"),
)

Sessions = async_sessionmaker[AsyncSession]


def create_rotator_engine(settings: Settings) -> AsyncEngine:
    """Connections as the rotator role. The login role must be a member of it."""
    return create_async_engine(
        settings.database_url, connect_args={"options": f"-c role={ROTATOR_ROLE}"}
    )


async def start(sessions: Sessions, keyring: Keyring, user_id: UUID) -> int:
    """Gives the person a new data key and drops their index segment; returns the new key's
    version. From here everything new is sealed under it; `reseal` does the rest."""
    async with user_session(sessions, user_id) as db:
        await one_writer(db, user_id)
        version = await keyring.rotate(db, user_id)
        await db.execute(text(f"DELETE FROM {REBUILT} WHERE user_id = :user"), {"user": user_id})
    return version


async def swap(
    db: AsyncSession, place: Sealed, user_id: UUID, row_id: UUID, old: bytes, new: bytes
) -> bool:
    """Replaces `old` with `new` in one row, if the row still holds `old`."""
    changed = await db.scalars(
        text(
            f"UPDATE {place.table} SET {place.column} = :new "
            f"WHERE user_id = :user AND {place.row_id} = :row AND {place.column} = :old "
            "RETURNING 1"
        ),
        {"new": new, "user": user_id, "row": row_id, "old": old},
    )
    return len(changed.all()) == 1


async def _batch(
    sessions: Sessions, keyring: Keyring, user_id: UUID, place: Sealed, size: int
) -> tuple[int, int]:
    """One transaction's worth of one table: how many rows were under an older key, and how
    many of them are now under the current one."""
    async with user_session(sessions, user_id) as db:
        if place.table in MEMORY:
            await one_writer(db, user_id)
        target, key = await keyring.current(db, user_id)
        rows = await db.execute(
            text(
                f"SELECT {place.row_id}, {place.column} FROM {place.table} "
                f"WHERE user_id = :user AND substring({place.column} from 1 for 5) <> :header "
                "LIMIT :size"
            ),
            {"user": user_id, "header": header(target), "size": size},
        )
        old_rows, done = rows.all(), 0
        for row_id, old in old_rows:
            aad = field_aad(user_id, place.table, place.column, row_id)
            plain = open_sealed(await keyring.get(db, user_id, key_version_of(old)), old, aad=aad)
            new = seal(key, target, plain, aad=aad)
            if open_sealed(key, new, aad=aad) != plain:
                raise DecryptionError("a row sealed again did not open to what it held")
            done += await swap(db, place, user_id, row_id, old, new)
    return len(old_rows), done


async def reseal(sessions: Sessions, keyring: Keyring, user_id: UUID, *, batch: int = BATCH) -> int:
    """Seals every row still under an older key again under the person's current one; how
    many rows were rewritten. A row that does not open under the key and binding it names
    stops the run before that batch writes anything."""
    total = 0
    for place in ORDER:
        while True:
            old, done = await _batch(sessions, keyring, user_id, place, batch)
            total += done
            if old < batch or not done:  # the table is through, or its writers are ahead
                break
    return total


async def _files(db: AsyncSession, user_id: UUID) -> list[tuple[UUID, str]]:
    rows = await db.execute(
        text("SELECT id, blob_sha256 FROM attachments WHERE user_id = :user ORDER BY id"),
        {"user": user_id},
    )
    return [(row_id, sha256) for row_id, sha256 in rows]


async def reseal_files(
    sessions: Sessions, keyring: Keyring, blobs: BlobStore, user_id: UUID
) -> int:
    """Seals the bytes of every uploaded file still under an older key again under the
    person's current one; how many files were rewritten. One transaction a file."""
    async with user_session(sessions, user_id) as db:
        files = await _files(db, user_id)
    table, column = BLOB.split(".")
    done = 0
    for attachment_id, sha256 in files:
        async with user_session(sessions, user_id) as db:
            target, key = await keyring.current(db, user_id)
            old = sealed_bytes(blobs, user_id, attachment_id, sha256)
            if key_version_of(old) == target:
                continue
            aad = field_aad(user_id, table, column, attachment_id)
            plain = open_sealed(await keyring.get(db, user_id, key_version_of(old)), old, aad=aad)
            new = seal(key, target, plain, aad=aad)
            if open_sealed(key, new, aad=aad) != plain:
                raise DecryptionError("a file sealed again did not open to what it held")
            new_sha256 = hashlib.sha256(new).hexdigest()
            blobs.put(blob_key(user_id, attachment_id, new_sha256), new)
            moved = await db.scalars(
                text(
                    "UPDATE attachments SET blob_sha256 = :new WHERE user_id = :user "
                    "AND id = :id AND blob_sha256 = :old RETURNING 1"
                ),
                {"new": new_sha256, "user": user_id, "id": attachment_id, "old": sha256},
            )
            done += len(moved.all())
    return done


async def remaining(
    sessions: Sessions, keyring: Keyring, user_id: UUID, blobs: BlobStore | None = None
) -> dict[str, int]:
    """Per table, the rows not yet under the person's current key, and with `blobs` the
    uploaded files whose bytes are not (under `attachments.blob`); empty when none is left."""
    left: dict[str, int] = {}
    async with user_session(sessions, user_id) as db:
        target, _ = await keyring.current(db, user_id)
        if blobs is not None:
            old = [
                key_version_of(sealed_bytes(blobs, user_id, attachment_id, sha256)) != target
                for attachment_id, sha256 in await _files(db, user_id)
            ]
            if any(old):
                left[BLOB] = sum(old)
        for place in SEALED:
            count = await db.scalar(
                text(
                    f"SELECT count(*) FROM {place.table} WHERE user_id = :user "
                    f"AND substring({place.column} from 1 for 5) <> :header"
                ),
                {"user": user_id, "header": header(target)},
            )
            if count:
                left[place.table] = count
    return left
