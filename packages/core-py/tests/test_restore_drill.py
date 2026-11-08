"""A restore drill on this machine: dump a database, delete an account, restore the dump
beside it, and replay the deletion (docs/architecture/after-a-restore.md). The RDS half, a
point-in-time restore to a new instance, waits for staging."""

import os
import shutil
import subprocess
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid7

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, make_url, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from pa_sakha_core import debug
from pa_sakha_core.crypto import LocalKeyWrapper
from pa_sakha_core.db import erasures, undone
from pa_sakha_core.db.accounts import account_for_identity
from pa_sakha_core.db.drill import ReadOnly
from pa_sakha_core.db.events import append_event, read_event_text
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Event, Fact, User
from pa_sakha_core.db.session import create_app_engine, create_sessionmaker, user_session
from pa_sakha_core.documents import LocalBlobStore
from pa_sakha_core.memory.gate import Candidate, FactContent
from pa_sakha_core.memory.store import forget, remember
from pa_sakha_core.rights import delete_event
from pa_sakha_core.settings import Settings

Sessions = async_sessionmaker[AsyncSession]

ADMIN = os.environ.get(
    "PA_SAKHA_TEST_ADMIN_URL", "postgresql+psycopg://pasakha:pasakha@127.0.0.1:5434/postgres"
)
LIVE, RESTORED = f"pasakha_drill_{os.getpid()}", f"pasakha_drill_{os.getpid()}_restored"
INI = Path(__file__).parents[1] / "alembic.ini"

pytestmark = pytest.mark.skipif(
    shutil.which("pg_dump") is None or shutil.which("pg_restore") is None,
    reason="needs pg_dump and pg_restore on this machine",
)


def _url(database: str) -> str:
    return make_url(ADMIN).set(database=database).render_as_string(hide_password=False)


def _tool(name: str, database: str, *args: str) -> None:
    url = make_url(ADMIN)
    connect = ["-h", str(url.host), "-p", str(url.port), "-U", str(url.username), "-d", database]
    env = {**os.environ, "PGPASSWORD": url.password or ""}
    done = subprocess.run(
        [name, *connect, *args], env=env, capture_output=True, text=True, timeout=120, check=False
    )
    assert done.returncode == 0, done.stderr[-2000:]


@pytest.fixture
def databases() -> Iterator[None]:
    admin = create_engine(ADMIN, isolation_level="AUTOCOMMIT")

    def drop() -> None:
        with admin.connect() as connection:
            for name in (LIVE, RESTORED):
                connection.execute(text(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)"))

    drop()
    with admin.connect() as connection:
        for name in (LIVE, RESTORED):
            connection.execute(text(f"CREATE DATABASE {name}"))
    config = Config(str(INI))
    config.set_main_option("sqlalchemy.url", _url(LIVE))
    command.upgrade(config, "head")
    yield
    drop()
    admin.dispose()


async def _has(sessions: Sessions, user_id: UUID) -> bool:
    async with user_session(sessions, user_id) as db:
        return await db.scalar(select(User.id).where(User.id == user_id)) is not None


async def test_a_dump_restored_beside_brings_a_deleted_account_back_until_the_replay(
    databases: None, tmp_path: Path
) -> None:
    keyring = Keyring(LocalKeyWrapper(os.urandom(32)))
    blobs = LocalBlobStore(tmp_path / "blobs")
    live_engine = create_app_engine(Settings(database_url=_url(LIVE), environment="test"))
    live = create_sessionmaker(live_engine)
    staying = (await account_for_identity(live, keyring, "workos", f"user_{uuid7().hex}")).user_id
    leaving = (await account_for_identity(live, keyring, "workos", f"user_{uuid7().hex}")).user_id
    words = {staying: "Aama's medicine is on the shelf.", leaving: "Delete me after this."}
    events: dict[UUID, UUID] = {}
    for user, said in words.items():
        async with user_session(live, user) as db:
            events[user] = await append_event(
                db, keyring, user, source="app", trust="user_direct", text=said
            )

    # The one who stays also has a fact, a second capture and sharing turned on.
    told = Candidate(
        kind="biographical",
        content=FactContent(subject="me", predicate="lives in", value="Patan"),
        trust="user_direct",
        confidence=1.0,
    )
    async with user_session(live, staying) as db:
        fact = (await remember(db, keyring, staying, told, actor="extractor")).fact_id
        regretted = await append_event(
            db, keyring, staying, source="app", trust="user_direct", text="Forget I said this."
        )
        await debug.grant(db, staying, 3, datetime.now(UTC))
    assert fact is not None

    # The backup is taken. Then one of them deletes their account, and the other forgets
    # the fact, deletes the capture and stops sharing.
    dump = tmp_path / "backup.dump"
    _tool("pg_dump", LIVE, "-Fc", "-f", str(dump))
    await erasures.erase(live, keyring, blobs, leaving)
    assert not await _has(live, leaving)
    undone.keep_in(blobs)
    try:
        async with user_session(live, staying) as db:
            assert await forget(db, staying, fact)
            assert await delete_event(db, staying, regretted) is not None
            await debug.revoke(db, staying, datetime.now(UTC))
    finally:
        undone.keep_in(None)
    await live_engine.dispose()

    _tool("pg_restore", RESTORED, "--exit-on-error", str(dump))
    engine = create_app_engine(Settings(database_url=_url(RESTORED), environment="test"))
    restored = create_sessionmaker(engine)
    owner = create_async_engine(_url(RESTORED))
    try:
        # The restored database is the schema the code expects, still closed row by row.
        async with owner.connect() as db:
            head = await db.scalar(text("SELECT version_num FROM alembic_version"))
            forced = await db.scalar(
                text("SELECT relforcerowsecurity FROM pg_class WHERE relname = 'events'")
            )
        config = Config(str(INI))
        assert head == ScriptDirectory.from_config(config).get_current_head() and forced

        # The deleted account is back, readable: what a restore alone would put in service.
        assert await _has(restored, leaving)
        async with user_session(restored, leaving) as db:
            assert await read_event_text(db, keyring, events[leaving]) == words[leaving]

        assert await erasures.replay(restored, keyring, blobs) == (1, 1)
        assert not await _has(restored, leaving)
        async with owner.connect() as db:
            left = await db.scalar(
                text("SELECT count(*) FROM user_keys WHERE user_id = :u"), {"u": leaving}
            )
        assert left == 0

        # So is what the other took back: the fact, the capture, the sharing.
        async def taken_back() -> tuple[bool, bool, bool]:
            async with user_session(restored, staying) as db:
                return (
                    await db.get(Fact, fact) is not None,
                    await db.get(Event, regretted) is not None,
                    await debug.active_consent(db, staying, datetime.now(UTC)) is not None,
                )

        assert await taken_back() == (True, True, True)
        assert await erasures.replay_items(restored, blobs) == (3, 3)
        assert await taken_back() == (False, False, False)
        assert await erasures.replay_items(restored, blobs) == (3, 0)
        # And the one who stayed reads what they did not delete.
        async with user_session(restored, staying) as db:
            assert await read_event_text(db, keyring, events[staying]) == words[staying]
    finally:
        await engine.dispose()
        await owner.dispose()


def test_a_drill_never_changes_the_blob_store_in_service(tmp_path: Path) -> None:
    """A drill replays against the store in service: what it would delete again may be held
    there still, so it reads and never writes."""
    live = LocalBlobStore(tmp_path)
    user = uuid7()
    live.put(f"{user}/a1", b"sealed")
    drill = ReadOnly(live)
    drill.delete(f"{user}/a1")
    drill.delete_user(user)
    drill.put("erased/x", b"")
    assert live.get(f"{user}/a1") == b"sealed"
    assert live.keys("erased/") == []
    assert drill.get(f"{user}/a1") == b"sealed" and drill.left_alone == 3
