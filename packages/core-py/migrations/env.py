from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, text

from pa_sakha_core.db.models import Base
from pa_sakha_core.settings import Settings

config = context.config
if config.config_file_name:
    # Keep loggers that exist already: migrating in-process (tests, the e2e server) must not
    # silence the app's own warnings.
    fileConfig(config.config_file_name, disable_existing_loggers=False)
url = config.get_main_option("sqlalchemy.url") or Settings().database_url
# A migration waits this long for a lock and then fails, to be run again: one that waited
# behind a long query held every request that came after it in the lock's queue, the whole
# time (hardening backlog B8). Postgres: https://www.postgresql.org/docs/18/runtime-config-client.html
LOCK_TIMEOUT = "5s"


def run() -> None:
    # Migrations run as the connecting (owner) role, never as the restricted app role.
    engine = create_engine(url)
    with engine.connect() as connection:
        connection.execute(text(f"SET lock_timeout = '{LOCK_TIMEOUT}'"))
        connection.commit()  # for the session, not one transaction
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


run()
