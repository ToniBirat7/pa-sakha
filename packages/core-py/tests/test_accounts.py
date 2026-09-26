import asyncio
from uuid import uuid7

import pytest
from sqlalchemy import select, text, update
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from pa_sakha_core.db.accounts import (
    account_for_identity,
    confirm_adult,
    delete_account,
    find_identity,
)
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Device, Identity, User
from pa_sakha_core.db.session import user_session

Sessions = async_sessionmaker[AsyncSession]


def _subject() -> str:
    return f"user_{uuid7().hex}"


async def test_first_sign_in_creates_the_account_and_later_ones_find_it(
    sessions: Sessions, keyring: Keyring
) -> None:
    subject = _subject()
    first = await account_for_identity(sessions, keyring, "workos", subject)
    again = await account_for_identity(sessions, keyring, "workos", subject)
    assert first.created and not again.created
    assert again.user_id == first.user_id
    async with user_session(sessions, first.user_id) as session:
        version, _ = await keyring.current(session, first.user_id)
    assert version == 1


async def test_concurrent_first_sign_ins_share_one_account(
    sessions: Sessions, keyring: Keyring, owner_engine: AsyncEngine
) -> None:
    async def user_count() -> int:
        async with owner_engine.connect() as connection:
            count = await connection.scalar(text("SELECT count(*) FROM users"))
        assert isinstance(count, int)
        return count

    before = await user_count()
    subject = _subject()
    accounts = await asyncio.gather(
        *(account_for_identity(sessions, keyring, "workos", subject) for _ in range(5))
    )
    assert len({a.user_id for a in accounts}) == 1
    assert sum(a.created for a in accounts) == 1
    # Losing sign-ins roll back whole: no orphan users or keys are left behind.
    assert await user_count() == before + 1


async def test_identity_lookup_is_exact_and_unknown_subjects_resolve_to_none(
    sessions: Sessions, keyring: Keyring
) -> None:
    subject = _subject()
    await account_for_identity(sessions, keyring, "workos", subject)
    assert await find_identity(sessions, "workos", _subject()) is None
    assert await find_identity(sessions, "other", subject) is None


async def test_users_cannot_list_each_others_identities_or_devices(
    sessions: Sessions, keyring: Keyring
) -> None:
    alice = await account_for_identity(sessions, keyring, "workos", _subject())
    bob = await account_for_identity(sessions, keyring, "workos", _subject())
    async with user_session(sessions, alice.user_id) as session:
        session.add(Device(id=uuid7(), user_id=alice.user_id, platform="android"))
    async with user_session(sessions, bob.user_id) as session:
        assert [i.user_id for i in await session.scalars(select(Identity))] == [bob.user_id]
        assert (await session.scalars(select(Device))).all() == []


async def test_adult_confirmation_is_set_once(sessions: Sessions, keyring: Keyring) -> None:
    account = await account_for_identity(sessions, keyring, "workos", _subject())
    await confirm_adult(sessions, account.user_id)
    async with user_session(sessions, account.user_id) as session:
        first = (await session.get_one(User, account.user_id)).adult_confirmed_at
    await confirm_adult(sessions, account.user_id)
    async with user_session(sessions, account.user_id) as session:
        assert (await session.get_one(User, account.user_id)).adult_confirmed_at == first
    assert first is not None


@pytest.mark.parametrize(
    "statement",
    [
        update(User).values(created_at=None),
        update(Device).values(platform="web"),
        update(Identity).values(subject="stolen"),
    ],
)
async def test_app_role_may_only_update_whitelisted_columns(
    sessions: Sessions, keyring: Keyring, statement: object
) -> None:
    account = await account_for_identity(sessions, keyring, "workos", _subject())
    with pytest.raises(ProgrammingError, match="permission denied"):
        async with user_session(sessions, account.user_id) as session:
            await session.execute(statement)  # pyright: ignore[reportCallIssue, reportArgumentType]


async def test_delete_account_removes_identities_and_devices(
    sessions: Sessions, keyring: Keyring, owner_engine: AsyncEngine
) -> None:
    subject = _subject()
    account = await account_for_identity(sessions, keyring, "workos", subject)
    async with user_session(sessions, account.user_id) as session:
        session.add(Device(id=uuid7(), user_id=account.user_id, platform="windows"))
    await delete_account(sessions, keyring, account.user_id)
    assert await find_identity(sessions, "workos", subject) is None
    async with owner_engine.connect() as connection:
        devices = await connection.scalar(
            text("SELECT count(*) FROM devices WHERE user_id = :id"), {"id": account.user_id}
        )
    assert devices == 0
