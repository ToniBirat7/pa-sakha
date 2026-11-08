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

An old key version is destroyed late (`destroy`): 30 days after `verify` found nothing left
under it and opened everything with the current key alone (A-47). Report 25 section 4.10
proposed a lock on the key row, taken by everything that seals, so that the last count waits
for writers in flight. With 30 days between the check and the destroying, a transaction that
read the old version as the current one cannot still be open, so nothing that seals pays for
a lock; `destroy` counts and opens everything again in the transaction that deletes the key,
and a version with anything left under it is not destroyed and waits its 30 days again.

It runs as a job of its own, not in the API (`python -m pa_sakha_core.db.reseal`): `start`
for one person, on an event, and `sweep` each day, which finishes what a stop left and
destroys what has had its days. Report 25 section 4.6 proposed a workflow on the memory
queue; the job does not need it, since a batch on the memory tables takes the person's row
lock as every writer does, and this way the API's database login is never a member of the
rotator role (A-47: a role the re-seal job alone uses).

A new root key is the other kind of rotation, and far cheaper: `rewrap` wraps each person's
data keys again under it and rewrites no content (report 25 section 4.3).
"""

import argparse
import asyncio
import hashlib
import logging
from datetime import timedelta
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
    KeyShreddedError,
    field_aad,
    header,
    key_version_of,
    open_sealed,
    seal,
)
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.sealed import BLOB, SEALED, Sealed
from pa_sakha_core.db.session import user_session
from pa_sakha_core.documents import (
    BlobStore,
    blob_key,
    blob_prefix,
    sealed_bytes,
)
from pa_sakha_core.memory.store import one_writer
from pa_sakha_core.settings import Settings

ROTATOR_ROLE = "pa_sakha_rotator"
BATCH = 200  # rows in one transaction; a stop loses one batch at most
# How long an old key version is kept after everything it sealed was sealed again (A-47).
# It must stay far longer than any transaction lives: see the note on `destroy` above.
KEEP = timedelta(days=30)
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
log = logging.getLogger(__name__)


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
    async with user_session(sessions, user_id) as db:
        # A segment written by a build that began before the rotation: dropped, like the one
        # `start` dropped, and built again by its one writer.
        target, _ = await keyring.current(db, user_id)
        await db.execute(
            text(
                f"DELETE FROM {REBUILT} WHERE user_id = :user "
                "AND substring(content from 1 for 5) <> :header"
            ),
            {"user": user_id, "header": header(target)},
        )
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
            new_key = blob_key(user_id, attachment_id, new_sha256)
            blobs.put(new_key, new)
            moved = await db.scalars(
                text(
                    "UPDATE attachments SET blob_sha256 = :new WHERE user_id = :user "
                    "AND id = :id AND blob_sha256 = :old RETURNING 1"
                ),
                {"new": new_sha256, "user": user_id, "id": attachment_id, "old": sha256},
            )
            if not moved.all():
                # The file was deleted (or moved) since it was listed: nothing names the new
                # copy, and the deletion listed the copies before it was written, so the
                # person's deleted file stayed in the store under their live key.
                blobs.delete(new_key)
                continue
            done += 1
    return done


async def _remaining(
    db: AsyncSession, keyring: Keyring, user_id: UUID, blobs: BlobStore | None
) -> dict[str, int]:
    left: dict[str, int] = {}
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


async def remaining(
    sessions: Sessions, keyring: Keyring, user_id: UUID, blobs: BlobStore | None = None
) -> dict[str, int]:
    """Per table, the rows not yet under the person's current key, and with `blobs` the
    uploaded files whose bytes are not (under `attachments.blob`); empty when none is left."""
    async with user_session(sessions, user_id) as db:
        return await _remaining(db, keyring, user_id, blobs)


async def _opens(db: AsyncSession, keyring: Keyring, blobs: BlobStore, user_id: UUID) -> None:
    """Opens every sealed row and file of the person with their current key and nothing
    else; raises DecryptionError at the first that does not. A count of headers cannot see a
    row whose header names the current key and whose bytes that key does not open."""
    _, key = await keyring.current(db, user_id)
    for place in SEALED:
        rows = await db.stream(
            text(
                f"SELECT {place.row_id}, {place.column} FROM {place.table} "
                f"WHERE user_id = :user AND {place.column} IS NOT NULL"
            ),
            {"user": user_id},
        )
        async for row_id, sealed in rows:
            open_sealed(key, sealed, aad=field_aad(user_id, place.table, place.column, row_id))
    table, column = BLOB.split(".")
    for attachment_id, sha256 in await _files(db, user_id):
        sealed = sealed_bytes(blobs, user_id, attachment_id, sha256)
        open_sealed(key, sealed, aad=field_aad(user_id, table, column, attachment_id))


async def _unmark(db: AsyncSession, user_id: UUID) -> None:
    await db.execute(
        text("UPDATE user_keys SET resealed_at = NULL WHERE user_id = :user"), {"user": user_id}
    )


async def verify(
    sessions: Sessions, keyring: Keyring, blobs: BlobStore, user_id: UUID
) -> dict[str, int]:
    """Whether everything of the person is under their current key. What is not, per table,
    as `remaining` gives it; when nothing is left and every row and file opens with the
    current key alone, the older versions are marked as sealed again, which starts the days
    they are kept. Anything left takes the mark away again."""
    async with user_session(sessions, user_id) as db:
        left = await _remaining(db, keyring, user_id, blobs)
        if left:
            await _unmark(db, user_id)
            return left
        await _opens(db, keyring, blobs, user_id)
        await db.execute(
            text(
                "UPDATE user_keys SET resealed_at = now() WHERE user_id = :user "
                "AND superseded_at IS NOT NULL AND resealed_at IS NULL"
            ),
            {"user": user_id},
        )
    return {}


async def destroy(
    sessions: Sessions,
    keyring: Keyring,
    blobs: BlobStore,
    user_id: UUID,
    *,
    keep: timedelta = KEEP,
) -> list[int]:
    """Destroys the person's key versions that were marked as sealed again at least `keep`
    ago, and the stored files sealed under them; the versions destroyed. Nothing sealed under
    such a version can be read again, from the database or from a backup of it.

    In one transaction: the key rows are locked, everything is counted and opened once more,
    the old files are deleted and then the keys. A stop after the files and before the commit
    leaves keys whose files are gone and that no row names, and the next run deletes them.
    When something is still under an older key, nothing is destroyed and the mark is taken
    away, so the days start again once that is sealed again."""
    async with user_session(sessions, user_id) as db:
        versions = list(
            await db.scalars(
                text(
                    "SELECT version FROM user_keys WHERE user_id = :user "
                    "AND superseded_at IS NOT NULL AND resealed_at <= now() - :keep "
                    "ORDER BY version FOR UPDATE"
                ),
                {"user": user_id, "keep": keep},
            )
        )
        if not versions:
            return []
        if await _remaining(db, keyring, user_id, blobs):
            await _unmark(db, user_id)
            return []
        await _opens(db, keyring, blobs, user_id)
        for attachment_id, sha256 in await _files(db, user_id):
            named = blob_key(user_id, attachment_id, sha256)
            for key in blobs.keys(blob_prefix(user_id, attachment_id)):
                if key != named and key_version_of(blobs.get(key)) in versions:
                    blobs.delete(key)
        await db.execute(
            text("DELETE FROM user_keys WHERE user_id = :user AND version = ANY(:versions)"),
            {"user": user_id, "versions": versions},
        )
    for version in versions:
        keyring.forget(user_id, version)
    return versions


async def roster(sessions: Sessions) -> list[UUID]:
    """The people with a superseded key version: a rotation to finish, or a key to destroy."""
    async with sessions() as db:
        return list(await db.scalars(text("SELECT user_id FROM rotation_roster()")))


async def finish(
    sessions: Sessions,
    keyring: Keyring,
    blobs: BlobStore,
    user_id: UUID,
    *,
    keep: timedelta = KEEP,
) -> tuple[dict[str, int], list[int]]:
    """Everything a started rotation still needs, each part safe to run again: rows, files,
    the check, and the destroying of what has had its days. What is still left under an older
    key (a writer was ahead; the next run takes it), and the versions destroyed."""
    await reseal(sessions, keyring, user_id)
    await reseal_files(sessions, keyring, blobs, user_id)
    left = await verify(sessions, keyring, blobs, user_id)
    return left, await destroy(sessions, keyring, blobs, user_id, keep=keep)


async def _has_a_key(sessions: Sessions, keyring: Keyring, user_id: UUID) -> bool:
    try:
        async with user_session(sessions, user_id) as db:
            await keyring.current(db, user_id)
    except KeyShreddedError:
        return False
    return True


async def sweep(
    sessions: Sessions, keyring: Keyring, blobs: BlobStore, *, keep: timedelta = KEEP
) -> dict[UUID, str]:
    """`finish` for everyone on the roster; one person's failure does not stop the others.
    Per person what happened, with no content: "done", "left", "destroyed" or the name of
    the error (an account deleted meanwhile has no key, and is not an error)."""
    outcomes: dict[UUID, str] = {}
    for user_id in await roster(sessions):
        try:
            left, destroyed = await finish(sessions, keyring, blobs, user_id, keep=keep)
        except KeyShreddedError:
            if not await _has_a_key(sessions, keyring, user_id):
                outcomes[user_id] = "deleted"
                continue
            # A row or file names a key version the account does not hold: the rotation
            # can never finish, and was called "deleted" with no word to anyone.
            log.error("a rotation did not finish: %s", "KeyShreddedError")
            outcomes[user_id] = "KeyShreddedError"
        except Exception as exc:
            log.error("a rotation did not finish: %s", type(exc).__name__)
            outcomes[user_id] = type(exc).__name__
        else:
            outcomes[user_id] = "left" if left else "destroyed" if destroyed else "done"
    return outcomes


async def rewrap(sessions: Sessions, keyring: Keyring, key_id: str) -> tuple[int, int]:
    """Wraps every data key that names another root key than `key_id` (the one the keyring
    wraps with) again under it: how many keys were, and how many people could not be done
    (their keys name a root key this process does not accept, or cannot reach). Safe to stop
    and to run again; no content is rewritten."""
    async with sessions() as db:
        people = list(
            await db.scalars(text("SELECT user_id FROM rewrap_roster(:key)"), {"key": key_id})
        )
    done = failed = 0
    for user_id in people:
        try:
            async with user_session(sessions, user_id) as db:
                done += await keyring.rewrap(db, user_id)
        except Exception as exc:
            log.error("data keys were not wrapped again: %s", type(exc).__name__)
            failed += 1
    return done, failed


async def _cli(command: str, user_id: UUID | None) -> None:
    from pa_sakha_core.blobs import create_blob_store
    from pa_sakha_core.keys import create_key_wrapper

    settings = Settings()
    engine = create_rotator_engine(settings)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    wrapper = create_key_wrapper(settings)
    keyring, blobs = Keyring(wrapper), create_blob_store(settings)
    try:
        if command == "rewrap":
            done, failed = await rewrap(sessions, keyring, wrapper.key_id)
            print("data keys wrapped again:", done, "people not done:", failed)
        elif command == "sweep":
            outcomes = await sweep(sessions, keyring, blobs)
            print({name: list(outcomes.values()).count(name) for name in set(outcomes.values())})
        elif user_id is not None:
            if command == "start":
                print("new key version", await start(sessions, keyring, user_id))
            left, destroyed = await finish(sessions, keyring, blobs, user_id)
            print("left under an older key:", left or "nothing", "destroyed:", destroyed)
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_core.db.reseal")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, about in (
        ("start", "a new data key for one person, and their content sealed again under it"),
        ("finish", "what a started rotation of one person still needs"),
    ):
        commands.add_parser(name, help=about).add_argument("user_id", type=UUID)
    commands.add_parser("sweep", help="finish every started rotation; destroy keys after 30 days")
    commands.add_parser("rewrap", help="after a new root key: wrap every data key under it")
    args = parser.parse_args()
    asyncio.run(_cli(args.command, getattr(args, "user_id", None)))


if __name__ == "__main__":
    main()
