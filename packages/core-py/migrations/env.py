from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

from pa_sakha_core.db.models import Base
from pa_sakha_core.settings import Settings

config = context.config
if config.config_file_name:
    # Keep loggers that exist already: migrating in-process (tests, the e2e server) must not
    # silence the app's own warnings.
    fileConfig(config.config_file_name, disable_existing_loggers=False)
url = config.get_main_option("sqlalchemy.url") or Settings().database_url


def run() -> None:
    # Migrations run as the connecting (owner) role, never as the restricted app role.
    engine = create_engine(url)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


run()
