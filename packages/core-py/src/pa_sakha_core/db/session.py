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
        connect_args={"options": f"-c role={role}"},
    )


def connections_taken(sessions: async_sessionmaker[AsyncSession]) -> int:
    """How many of the pool's connections are in use now; 0 for a pool that does not count."""
    pool = cast(AsyncEngine, sessions.kw["bind"]).pool
    return pool.checkedout() if isinstance(pool, QueuePool) else 0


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
        await session.execute(
            text("SELECT set_config('app.user_id', :user_id, true)"), {"user_id": str(user_id)}
        )
        yield session
