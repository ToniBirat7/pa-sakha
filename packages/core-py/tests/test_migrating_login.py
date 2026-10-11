"""The migrations and the app's first connection work for a login that is not a superuser.

RDS's master user is not one, and since PostgreSQL 16 a login that creates a role may administer
it but not `SET ROLE` to it, which is how the app, the rotator and reporting connect
(migration 0051). Locally the test login is a superuser, so this makes a plain one.
"""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, make_url, text

ADMIN = os.environ.get(
    "PA_SAKHA_TEST_ADMIN_URL", "postgresql+psycopg://pasakha:pasakha@127.0.0.1:5434/postgres"
)
LOGIN, DATABASE = f"migrator_{os.getpid()}", f"pasakha_migrator_{os.getpid()}"
ROLES = ("pa_sakha_app", "pa_sakha_reporting", "pa_sakha_rotator")
INI = Path(__file__).parents[1] / "alembic.ini"


def _url(database: str, login: str | None = None) -> str:
    url = make_url(ADMIN).set(database=database)
    if login is not None:
        url = url.set(username=login, password="pw")
    return url.render_as_string(hide_password=False)


@pytest.fixture
def plain_login() -> Iterator[None]:
    admin = create_engine(ADMIN, isolation_level="AUTOCOMMIT")

    def drop() -> None:
        with admin.connect() as connection:
            connection.execute(text(f"DROP DATABASE IF EXISTS {DATABASE} WITH (FORCE)"))
            exists = connection.scalar(text(f"SELECT 1 FROM pg_roles WHERE rolname = '{LOGIN}'"))
            if exists:
                connection.execute(text(f"DROP OWNED BY {LOGIN}"))
                connection.execute(text(f"DROP ROLE {LOGIN}"))

    drop()
    with admin.connect() as connection:
        connection.execute(text(f"CREATE ROLE {LOGIN} LOGIN CREATEROLE PASSWORD 'pw'"))
        connection.execute(text(f"CREATE DATABASE {DATABASE} OWNER {LOGIN}"))
        # The roles may be there already from other test databases on this server; a login
        # that had created them holds the right to administer them and nothing more.
        for role in ROLES:
            if connection.scalar(text(f"SELECT 1 FROM pg_roles WHERE rolname = '{role}'")):
                connection.execute(
                    text(f"GRANT {role} TO {LOGIN} WITH ADMIN TRUE, INHERIT FALSE, SET FALSE")
                )
    yield
    drop()
    admin.dispose()


def test_a_login_that_is_no_superuser_migrates_and_connects_as_each_role(plain_login: None) -> None:
    config = Config(str(INI))
    config.set_main_option("sqlalchemy.url", _url(DATABASE, LOGIN))
    command.upgrade(config, "head")

    engine = create_engine(_url(DATABASE, LOGIN))
    with engine.connect() as connection:
        superuser = connection.scalar(
            text("SELECT rolsuper FROM pg_roles WHERE rolname = current_user")
        )
        assert superuser is False
    for role in ROLES:
        with create_engine(
            _url(DATABASE, LOGIN), connect_args={"options": f"-c role={role}"}
        ).connect() as connection:
            assert connection.scalar(text("SELECT current_user")) == role
    engine.dispose()
