import os
from collections.abc import AsyncIterator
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
from pa_sakha_core.db.session import create_app_engine, create_sessionmaker
from pa_sakha_core.settings import Settings

# Shared database fixtures for all test suites. Needs Postgres:
# docker compose -f infra/docker-compose.yml up -d
ADMIN_URL = os.environ.get(
    "PA_SAKHA_TEST_ADMIN_URL", "postgresql+psycopg://pasakha:pasakha@127.0.0.1:5434/postgres"
)
TEST_DATABASE = "pasakha_test"
# No test may reach a real model provider; live checks use the smoke command (-m live).
models.ALLOW_MODEL_REQUESTS = False

ALEMBIC_INI = Path(__file__).parent / "packages" / "core-py" / "alembic.ini"


@pytest.fixture(scope="session")
def database_url() -> str:
    """A fresh database per test run, migrated to head."""
    admin = create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {TEST_DATABASE} WITH (FORCE)"))
        connection.execute(text(f"CREATE DATABASE {TEST_DATABASE}"))
    admin.dispose()
    url = make_url(ADMIN_URL).set(database=TEST_DATABASE).render_as_string(hide_password=False)
    config = Config(str(ALEMBIC_INI))
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")
    return url


@pytest.fixture(scope="session")
async def sessions(database_url: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Sessions as the restricted app role: row-level security applies."""
    engine = create_app_engine(Settings(database_url=database_url, environment="test"))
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
