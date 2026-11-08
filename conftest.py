import atexit
import os
import shutil
import tempfile
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from pydantic_ai import models
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from pa_sakha_core.crypto import LocalKeyWrapper
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.reseal import create_rotator_engine
from pa_sakha_core.db.session import create_app_engine, create_sessionmaker
from pa_sakha_core.settings import Settings

# Shared database fixtures for all test suites. Needs Postgres:
# docker compose -f infra/docker-compose.yml up -d
ADMIN_URL = os.environ.get(
    "PA_SAKHA_TEST_ADMIN_URL", "postgresql+psycopg://pasakha:pasakha@127.0.0.1:5434/postgres"
)
# One database per process, so two test runs (or two agents) never drop each other's data.
TEST_DATABASE = f"pasakha_test_{os.getpid()}"
TEST_URL = make_url(ADMIN_URL).set(database=TEST_DATABASE).render_as_string(hide_password=False)
# Nor the founder's daily database: `Settings()` with no `database_url` named it, so an API
# test that ran workflows put them in the daily `dbos` schema, where the founder's running API
# took them up and failed on a workflow it did not know (2026-11-07, 17 times in 12 minutes).
# The environment outranks .env; a test that names a database still gets its own, and one that
# forgets gets this process's test database, which exists once the `database_url` fixture ran.
os.environ["PA_SAKHA_DATABASE_URL"] = TEST_URL
# No test may reach a real model provider; live checks use the smoke command (-m live).
models.ALLOW_MODEL_REQUESTS = False
# Nor the founder's blob store: an app built with the default settings wrote each deleted test
# account's erasure record into ~/.local/share/pa-sakha/blobs, three every run (found by the
# first restore drill, 2026-11-07). The environment outranks .env, and a test that names a
# folder of its own still gets it.
os.environ["PA_SAKHA_BLOB_DIR"] = tempfile.mkdtemp(prefix="pasakha-test-blobs-")
atexit.register(shutil.rmtree, os.environ["PA_SAKHA_BLOB_DIR"], ignore_errors=True)

ALEMBIC_INI = Path(__file__).parent / "packages" / "core-py" / "alembic.ini"


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    """A fresh database for this test process, migrated to head and dropped at the end; the
    databases of test processes that died are dropped too."""
    admin = create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        names = connection.scalars(
            text("SELECT datname FROM pg_database WHERE datname LIKE 'pasakha\\_test\\_%'")
        )
        for name in list(names):
            suffix = name.removeprefix("pasakha_test_")
            if suffix.isdigit() and not _alive(int(suffix)):
                connection.execute(text(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)"))
        connection.execute(text(f"DROP DATABASE IF EXISTS {TEST_DATABASE} WITH (FORCE)"))
        connection.execute(text(f"CREATE DATABASE {TEST_DATABASE}"))
    config = Config(str(ALEMBIC_INI))
    config.set_main_option("sqlalchemy.url", TEST_URL)
    command.upgrade(config, "head")
    yield TEST_URL
    with admin.connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {TEST_DATABASE} WITH (FORCE)"))
    admin.dispose()


@pytest.fixture(scope="session")
async def sessions(database_url: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Sessions as the restricted app role: row-level security applies."""
    engine = create_app_engine(Settings(database_url=database_url, environment="test"))
    yield create_sessionmaker(engine)
    await engine.dispose()


@pytest.fixture(scope="session")
async def rotator(database_url: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Sessions as the role that seals content again and wraps keys again (report 25)."""
    engine = create_rotator_engine(Settings(database_url=database_url, environment="test"))
    yield create_sessionmaker(engine)
    await engine.dispose()


@pytest.fixture(scope="session")
async def owner_engine(database_url: str) -> AsyncIterator[AsyncEngine]:
    """Connection as the database owner, to inspect what is physically stored."""
    engine = create_async_engine(database_url)
    yield engine
    await engine.dispose()


@pytest.fixture
def keyring() -> Keyring:
    return Keyring(LocalKeyWrapper(os.urandom(32)))
