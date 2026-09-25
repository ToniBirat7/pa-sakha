from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from pa_sakha_core.crypto import KeyShreddedError, KeyWrapper, new_dek
from pa_sakha_core.db.models import UserKey


def _wrap_aad(user_id: UUID, version: int) -> bytes:
    return f"user_keys|{user_id}|{version}".encode()


class Keyring:
    """Creates, unwraps and shreds per-user data keys (ADR 0017)."""

    def __init__(self, wrapper: KeyWrapper) -> None:
        self._wrapper = wrapper

    async def create(self, session: AsyncSession, user_id: UUID, version: int = 1) -> None:
        wrapped = self._wrapper.wrap(new_dek(), aad=_wrap_aad(user_id, version))
        session.add(
            UserKey(
                user_id=user_id,
                version=version,
                wrapped_dek=wrapped,
                wrapper_key_id=self._wrapper.key_id,
            )
        )
        await session.flush()

    async def current(self, session: AsyncSession, user_id: UUID) -> tuple[int, bytes]:
        key = await session.scalar(
            select(UserKey)
            .where(UserKey.user_id == user_id)
            .order_by(UserKey.version.desc())
            .limit(1)
        )
        if key is None:
            raise KeyShreddedError(f"no data key for user {user_id}")
        return key.version, self._unwrap(key)

    async def get(self, session: AsyncSession, user_id: UUID, version: int) -> bytes:
        key = await session.get(UserKey, (user_id, version))
        if key is None:
            raise KeyShreddedError(f"no data key v{version} for user {user_id}")
        return self._unwrap(key)

    async def shred(self, session: AsyncSession, user_id: UUID) -> None:
        await session.execute(delete(UserKey).where(UserKey.user_id == user_id))

    def _unwrap(self, key: UserKey) -> bytes:
        return self._wrapper.unwrap(key.wrapped_dek, aad=_wrap_aad(key.user_id, key.version))
