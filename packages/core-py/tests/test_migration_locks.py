"""A migration waits a short time for a lock and fails (hardening backlog B8): one that waited
behind a long query held every request that came after it in the lock's queue."""

import os
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.exc import OperationalError

ADMIN = os.environ.get(
    "PA_SAKHA_TEST_ADMIN_URL", "postgresql+psycopg://pasakha:pasakha@127.0.0.1:5434/postgres"
)
DATABASE = f"pasakha_locks_{os.getpid()}"
INI = Path(__file__).parents[1] / "alembic.ini"


@pytest.fixture
def database() -> Iterator[str]:
    admin = create_engine(ADMIN, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {DATABASE} WITH (FORCE)"))
        connection.execute(text(f"CREATE DATABASE {DATABASE}"))
    yield make_url(ADMIN).set(database=DATABASE).render_as_string(hide_password=False)
    with admin.connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {DATABASE} WITH (FORCE)"))
    admin.dispose()


def test_a_migration_behind_a_held_lock_gives_up_and_runs_again_later(database: str) -> None:
    config = Config(str(INI))
    config.set_main_option("sqlalchemy.url", database)
    command.upgrade(config, "0058")
    reader = create_engine(database)
    with reader.connect() as held:
        # A long read of the table the next migration alters, as a busy request holds it.
        held.execute(text("LOCK TABLE voice_timings IN ACCESS SHARE MODE"))
        started = time.monotonic()
        with pytest.raises(OperationalError, match="lock timeout"):
            command.upgrade(
                config, "0059"
            )  # alters voice_timings; named, so later ones don't move it
        assert time.monotonic() - started < 15
    command.upgrade(config, "0059")  # the lock let go: the same migration runs
    with reader.connect() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "0059"
    reader.dispose()
