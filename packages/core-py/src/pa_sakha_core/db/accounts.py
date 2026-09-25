from uuid import UUID, uuid7

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import User
from pa_sakha_core.db.session import user_session


async def create_account(sessions: async_sessionmaker[AsyncSession], keyring: Keyring) -> UUID:
    """Create a user and their first data key in one transaction."""
    user_id = uuid7()
    async with user_session(sessions, user_id) as session:
        session.add(User(id=user_id))
        await session.flush()
        await keyring.create(session, user_id)
    return user_id


async def delete_account(
    sessions: async_sessionmaker[AsyncSession], keyring: Keyring, user_id: UUID
) -> None:
    """Shred the user's keys, then delete the user; foreign keys cascade to their rows."""
    async with user_session(sessions, user_id) as session:
        await keyring.shred(session, user_id)
        await session.execute(delete(User).where(User.id == user_id))
