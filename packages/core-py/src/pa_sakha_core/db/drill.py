"""A restore drill on a scratch database (docs/architecture/after-a-restore.md, "For a drill").

`tools/stack.sh drill` restores the newest backup into its own database beside the one in
service and runs this against it:

    python -m pa_sakha_core.db.drill <scratch database>

Sections 2 and 3 of the procedure: the schema brought to head and checked, the deletions on
record replayed, and every sealed row and file of every person opened with the key version its
header names, which proves the wrapped keys unwrap under the root key in service. It prints
counts and times only, never content; the scratch database is dropped by the caller.
"""

import argparse
import asyncio
import time
from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID

from alembic import command
from alembic.config import Config
from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from pa_sakha_core.crypto import field_aad, key_version_of, open_sealed
from pa_sakha_core.db import erasures
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.sealed import BLOB, SEALED
from pa_sakha_core.db.session import user_session
from pa_sakha_core.documents import BlobObject, BlobStore, sealed_bytes

INI = Path(__file__).parents[3] / "alembic.ini"
SERVING = "pasakha"  # the database in service, never the target of a drill


@dataclass
class Opened:
    people: int = 0
    rows: dict[str, int] = field(default_factory=dict[str, int])
    files: int = 0


async def everyone(reporting: AsyncEngine) -> list[UUID]:
    async with reporting.connect() as db:
        return list(await db.scalars(text("SELECT id FROM users ORDER BY created_at")))


async def open_everything(
    people: list[UUID],
    sessions: async_sessionmaker[AsyncSession],
    keyring: Keyring,
    blobs: BlobStore,
) -> Opened:
    """Opens every sealed row and file of these people with the key version each names;
    raises at the first that does not open."""
    out = Opened()
    table, column = BLOB.split(".")
    for user_id in people:
        out.people += 1
        async with user_session(sessions, user_id) as db:
            for place in SEALED:
                rows = await db.stream(
                    text(
                        f"SELECT {place.row_id}, {place.column} FROM {place.table} "
                        f"WHERE user_id = :user AND {place.column} IS NOT NULL"
                    ),
                    {"user": user_id},
                )
                name = place.table if place.column == "content" else f"{place.table}.{place.column}"
                async for row_id, sealed in rows:
                    key = await keyring.get(db, user_id, key_version_of(sealed))
                    open_sealed(
                        key, sealed, aad=field_aad(user_id, place.table, place.column, row_id)
                    )
                    out.rows[name] = out.rows.get(name, 0) + 1
            files = await db.execute(
                text("SELECT id, blob_sha256 FROM attachments WHERE user_id = :user"),
                {"user": user_id},
            )
            for attachment_id, sha256 in files.all():
                sealed = sealed_bytes(blobs, user_id, attachment_id, sha256)
                key = await keyring.get(db, user_id, key_version_of(sealed))
                open_sealed(key, sealed, aad=field_aad(user_id, table, column, attachment_id))
                out.files += 1
    return out


class ReadOnly:
    """The blob store in service, read and never changed: a drill's replay reads its records
    and opens its files, but a deletion it would do again may be of something the service
    still holds (a record left by a deletion whose process died before its commit), and the
    drill's database is dropped after."""

    def __init__(self, blobs: BlobStore) -> None:
        self._blobs = blobs
        self.left_alone = 0  # writes and deletions the drill would have made

    def put(self, key: str, data: bytes) -> None:
        del key, data
        self.left_alone += 1

    def get(self, key: str) -> bytes:
        return self._blobs.get(key)

    def delete(self, key: str) -> None:
        del key
        self.left_alone += 1

    def keys(self, prefix: str) -> list[str]:
        return self._blobs.keys(prefix)

    def file_users(self) -> list[UUID]:
        return self._blobs.file_users()

    def objects(self, prefix: str) -> list[BlobObject]:
        return self._blobs.objects(prefix)

    def delete_user(self, user_id: UUID) -> None:
        del user_id
        self.left_alone += 1


async def _drill(database: str) -> None:
    from pa_sakha_core.blobs import create_blob_store
    from pa_sakha_core.db.session import create_app_engine, create_sessionmaker
    from pa_sakha_core.keys import create_key_wrapper
    from pa_sakha_core.kpi import reporting_engine
    from pa_sakha_core.settings import Settings

    if database == SERVING:
        raise SystemExit("a drill never runs against the database in service")
    serving = Settings()
    url = make_url(serving.database_url).set(database=database)
    settings = Settings(database_url=url.render_as_string(hide_password=False))
    started = time.monotonic()
    config = Config(str(INI))
    config.set_main_option("sqlalchemy.url", settings.database_url.replace("%", "%%"))
    command.upgrade(config, "head")
    command.check(config)
    print(f"schema at head and as the code expects ({time.monotonic() - started:.1f} s)")

    engine = create_app_engine(settings)
    try:
        sessions = create_sessionmaker(engine)
        keyring = Keyring(create_key_wrapper(settings))
        blobs = ReadOnly(create_blob_store(settings))
        read, deleted = await erasures.replay(sessions, keyring, blobs)
        print(f"deletions on record: {read}, accounts deleted again: {deleted}")
        read, deleted = await erasures.replay_items(sessions, blobs)
        print(f"items and sharing on record: {read}, deleted or stopped again: {deleted}")
        reporting = reporting_engine(settings)
        try:
            people = await everyone(reporting)
        finally:
            await reporting.dispose()
        opened = await open_everything(people, sessions, keyring, blobs)
        print(f"changes to the blob store in service left undone: {blobs.left_alone}")
    finally:
        await engine.dispose()
    rows = sum(opened.rows.values())
    print(
        f"opened {rows} sealed rows and {opened.files} files of {opened.people} people "
        f"({time.monotonic() - started:.1f} s in all)"
    )
    for name, count in sorted(opened.rows.items()):
        print(f"  {name}: {count}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_core.db.drill")
    parser.add_argument("database", help="the scratch database the backup was restored into")
    asyncio.run(_drill(parser.parse_args().database))


if __name__ == "__main__":
    main()
