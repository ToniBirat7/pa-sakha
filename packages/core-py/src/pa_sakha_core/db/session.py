import re
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import cast
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import QueuePool

from pa_sakha_core.settings import Settings

_ROLE_NAME = re.compile(r"[a-z_][a-z0-9_]*")


def create_app_engine(settings: Settings) -> AsyncEngine:
    """Engine whose connections run as the restricted app role, so row-level security applies."""
    role = settings.database_app_role
    if not _ROLE_NAME.fullmatch(role):
        raise ValueError(f"invalid database role name: {role!r}")
    return create_async_engine(
        settings.database_url,
        pool_pre_ping=True,
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_pool_overflow,
        connect_args={
            "connect_timeout": settings.database_connect_timeout_s,
            "options": " ".join(
                (
                    f"-c role={role}",
                    f"-c lock_timeout={_ms(settings.database_lock_timeout_s)}",
                    f"-c statement_timeout={_ms(settings.database_statement_timeout_s)}",
                    "-c idle_in_transaction_session_timeout="
                    + _ms(settings.database_idle_in_transaction_s),
                )
            ),
        },
    )


def _ms(seconds: float) -> str:
    return f"{round(seconds * 1000)}ms"


# What Postgres says when one of those deadlines ends a statement: a lock that did not come
# free, and a statement that ran too long.
LOCK_NOT_AVAILABLE, QUERY_CANCELED = "55P03", "57014"


def timed_out(error: BaseException) -> bool:
    """Whether a database error is one of our own deadlines, so the caller may come back."""
    return getattr(getattr(error, "orig", None), "sqlstate", None) in (
        LOCK_NOT_AVAILABLE,
        QUERY_CANCELED,
    )


def connections_taken(sessions: async_sessionmaker[AsyncSession]) -> int:
    """How many of the pool's connections are in use now; 0 for a pool that does not count."""
    pool = cast(AsyncEngine, sessions.kw["bind"]).pool
    return pool.checkedout() if isinstance(pool, QueuePool) else 0


def connections_per_task(settings: Settings) -> int:
    """The most database connections one API process opens: the app's pool with its overflow,
    DBOS's pool and its one listening connection, and the connection holding the process's
    lock (`pa_sakha_api.alive`). Tasks times this, plus a migration and an operator or two, stays
    under the database's `max_connections` (infra/tofu/README.md, hardening backlog B12)."""
    app = settings.database_pool_size + settings.database_pool_overflow
    return app + settings.database_dbos_pool_size + 1 + 1


def create_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


@asynccontextmanager
async def user_session(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID
) -> AsyncGenerator[AsyncSession]:
    """One transaction scoped to `user_id`; row-level security hides every other user's rows.

    The setting is transaction-local, so it never leaks to the next checkout of a pooled
    connection. Without it, policies match nothing (fail closed).
    """
    async with sessions() as session, session.begin():
        await scope(session, user_id)
        yield session


async def scope(session: AsyncSession, user_id: UUID) -> None:
    """Scope the open transaction to `user_id`. For a caller that learns whose it is inside
    the transaction (a sign-in looked up by its subject); everything else opens a
    `user_session`."""
    await session.execute(
        text("SELECT set_config('app.user_id', :user_id, true)"), {"user_id": str(user_id)}
    )
