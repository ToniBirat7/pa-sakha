import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from pa_sakha_core.crypto import DecryptionError, KeyShreddedError, KeyWrapper, new_dek
from pa_sakha_core.db.models import UserKey


def _wrap_aad(user_id: UUID, version: int) -> bytes:
    return f"user_keys|{user_id}|{version}".encode()


# Unwrapped keys from a remote wrapper (KMS) are kept this long, so a request does not pay a
# KMS round trip for every sealed row. A shred evicts them here at once; another process keeps
# its copy at most this long, and by then the account's ciphertext rows are gone as well.
CACHE_SECONDS = 60.0
CACHE_LIMIT = 10_000


class Keyring:
    """Creates, unwraps and shreds per-user data keys (ADR 0017)."""

    def __init__(self, wrapper: KeyWrapper, clock: Callable[[], float] = time.monotonic) -> None:
        self._wrapper = wrapper
        self._clock = clock
        self._cache: dict[tuple[UUID, int], tuple[float, bytes]] = {}

    async def create(self, session: AsyncSession, user_id: UUID, version: int = 1) -> None:
        aad = _wrap_aad(user_id, version)
        if self._wrapper.remote:
            wrapped = await asyncio.to_thread(self._wrapper.wrap, new_dek(), aad=aad)
        else:
            wrapped = self._wrapper.wrap(new_dek(), aad=aad)
        session.add(
            UserKey(
                user_id=user_id,
                version=version,
                wrapped_dek=wrapped,
                wrapper_key_id=self._wrapper.key_id,
            )
        )
        await session.flush()

    async def rotate(self, session: AsyncSession, user_id: UUID) -> int:
        """A new data key for the user, one version above the highest; returns its version.
        From the commit on, everything new is sealed under it. What the older version sealed
        stays readable and is sealed again by `db.reseal` (report 25 section 4, A-47).

        The wrapped key is unwrapped and compared before it is stored: a key that cannot be
        unwrapped again would lose everything sealed under it. Two rotations at once collide
        on the primary key and one fails. Needs a role that may update `user_keys`."""
        latest = await session.scalar(
            select(UserKey)
            .where(UserKey.user_id == user_id)
            .order_by(UserKey.version.desc())
            .limit(1)
        )
        if latest is None:
            raise KeyShreddedError(f"no data key for user {user_id}")
        version, dek = latest.version + 1, new_dek()
        aad, key_id = _wrap_aad(user_id, version), self._wrapper.key_id
        if self._wrapper.remote:
            wrapped = await asyncio.to_thread(self._wrapper.wrap, dek, aad=aad)
            again = await asyncio.to_thread(self._wrapper.unwrap, wrapped, aad=aad, key_id=key_id)
        else:
            wrapped = self._wrapper.wrap(dek, aad=aad)
            again = self._wrapper.unwrap(wrapped, aad=aad, key_id=key_id)
        if again != dek:
            raise DecryptionError("a new data key did not unwrap to itself")
        session.add(
            UserKey(user_id=user_id, version=version, wrapped_dek=wrapped, wrapper_key_id=key_id)
        )
        latest.superseded_at = func.now()
        await session.flush()
        return version

    async def rewrap(self, session: AsyncSession, user_id: UUID) -> int:
        """Wraps the user's data keys that another root key wrapped again under this
        process's root key; how many were. The data keys stay the same, so nothing they
        sealed is touched (report 25 section 4.3). The old root key must be one the wrapper
        still accepts. As in `rotate`, a wrap is opened and compared before it is stored, and
        a row is replaced only if it still holds what was read. Needs a role that may update
        `user_keys`."""
        target, done = self._wrapper.key_id, 0
        keys = await session.scalars(
            select(UserKey).where(UserKey.user_id == user_id, UserKey.wrapper_key_id != target)
        )
        for key in keys.all():
            aad = _wrap_aad(user_id, key.version)
            if self._wrapper.remote:
                dek = await asyncio.to_thread(
                    self._wrapper.unwrap, key.wrapped_dek, aad=aad, key_id=key.wrapper_key_id
                )
                wrapped = await asyncio.to_thread(self._wrapper.wrap, dek, aad=aad)
                again = await asyncio.to_thread(
                    self._wrapper.unwrap, wrapped, aad=aad, key_id=target
                )
            else:
                dek = self._wrapper.unwrap(key.wrapped_dek, aad=aad, key_id=key.wrapper_key_id)
                wrapped = self._wrapper.wrap(dek, aad=aad)
                again = self._wrapper.unwrap(wrapped, aad=aad, key_id=target)
            if again != dek:
                raise DecryptionError("a data key wrapped again did not unwrap to itself")
            moved = await session.scalars(
                update(UserKey)
                .where(
                    UserKey.user_id == user_id,
                    UserKey.version == key.version,
                    UserKey.wrapped_dek == key.wrapped_dek,
                )
                .values(wrapped_dek=wrapped, wrapper_key_id=target)
                .returning(UserKey.version)
                .execution_options(synchronize_session=False)
            )
            done += len(moved.all())
        return done

    async def current(self, session: AsyncSession, user_id: UUID) -> tuple[int, bytes]:
        key = await session.scalar(
            select(UserKey)
            .where(UserKey.user_id == user_id)
            .order_by(UserKey.version.desc())
            .limit(1)
        )
        if key is None:
            raise KeyShreddedError(f"no data key for user {user_id}")
        return key.version, await self._unwrap(key)

    async def get(self, session: AsyncSession, user_id: UUID, version: int) -> bytes:
        key = await session.get(UserKey, (user_id, version))
        if key is None:
            raise KeyShreddedError(f"no data key v{version} for user {user_id}")
        return await self._unwrap(key)

    async def shred(self, session: AsyncSession, user_id: UUID) -> None:
        await session.execute(delete(UserKey).where(UserKey.user_id == user_id))
        for cached in [k for k in self._cache if k[0] == user_id]:
            del self._cache[cached]

    def forget(self, user_id: UUID, version: int) -> None:
        """Drops this process's copy of a key version that was destroyed."""
        self._cache.pop((user_id, version), None)

    async def _unwrap(self, key: UserKey) -> bytes:
        aad = _wrap_aad(key.user_id, key.version)
        if not self._wrapper.remote:
            return self._wrapper.unwrap(key.wrapped_dek, aad=aad, key_id=key.wrapper_key_id)
        now = self._clock()
        hit = self._cache.get((key.user_id, key.version))
        if hit is not None and hit[0] > now:
            return hit[1]
        dek = await asyncio.to_thread(
            self._wrapper.unwrap, key.wrapped_dek, aad=aad, key_id=key.wrapper_key_id
        )
        if len(self._cache) >= CACHE_LIMIT:
            self._cache = {k: v for k, v in self._cache.items() if v[0] > now}
            if len(self._cache) >= CACHE_LIMIT:
                self._cache.clear()
        self._cache[(key.user_id, key.version)] = (now + CACHE_SECONDS, dek)
        return dek


@dataclass(frozen=True)
class Rotation:
    """One change of a person's data key, as that person may see it (A-55)."""

    at: datetime  # when the new key was made; everything new is sealed under it from then
    finished: bool  # everything older has been sealed again under it


async def rotations(session: AsyncSession, user_id: UUID) -> list[Rotation]:
    """The person's key rotations, newest first, read from their own key rows: a key with a
    version above 1 was made by a rotation. It is finished once no older version is still
    waiting for its content to be sealed again; an older version that is gone was destroyed
    after that check. Nothing of a key itself is returned."""
    rows = (
        await session.execute(
            select(UserKey.version, UserKey.created_at, UserKey.resealed_at)
            .where(UserKey.user_id == user_id)
            .order_by(UserKey.version)
        )
    ).all()
    waiting = [version for version, _, resealed_at in rows[:-1] if resealed_at is None]
    return [
        Rotation(created_at, finished=not any(older < version for older in waiting))
        for version, created_at, _ in reversed(rows)
        if version > 1
    ]
