from collections.abc import Iterator
from typing import Any
from uuid import uuid4

import boto3
import pytest
from botocore.exceptions import ClientError
from moto import mock_aws
from mypy_boto3_kms import KMSClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.crypto import DecryptionError, KeyShreddedError
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.events import append_event, read_event_text
from pa_sakha_core.db.keyring import CACHE_SECONDS, Keyring
from pa_sakha_core.db.models import UserKey
from pa_sakha_core.db.reseal import rewrap, start
from pa_sakha_core.db.session import user_session
from pa_sakha_core.keys import KmsKeyWrapper, RootKeyNotConfiguredError, create_key_wrapper
from pa_sakha_core.settings import Settings

Sessions = async_sessionmaker[AsyncSession]


@pytest.fixture
def kms(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[KMSClient, str]]:
    monkeypatch.setenv("AWS_DEFAULT_REGION", "ap-south-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    with mock_aws():
        client: KMSClient = boto3.client("kms")  # pyright: ignore[reportUnknownMemberType]
        key = client.create_key(Description="pa-sakha test root key")["KeyMetadata"]["KeyId"]
        yield client, key


class Counting(KmsKeyWrapper):
    unwraps = 0

    def unwrap(self, wrapped: bytes, *, aad: bytes, key_id: str) -> bytes:
        self.unwraps += 1
        return super().unwrap(wrapped, aad=aad, key_id=key_id)


def test_a_data_key_round_trips_bound_to_its_user(kms: tuple[KMSClient, str]) -> None:
    wrapper = KmsKeyWrapper(*kms)
    dek = bytes(range(32))
    wrapped = wrapper.wrap(dek, aad=b"user_keys|alice|1")
    assert dek not in wrapped and wrapper.remote
    assert wrapper.unwrap(wrapped, aad=b"user_keys|alice|1", key_id=kms[1]) == dek
    with pytest.raises(DecryptionError):  # copied onto another user's row
        wrapper.unwrap(wrapped, aad=b"user_keys|bob|1", key_id=kms[1])


def test_staging_needs_a_kms_key(kms: tuple[KMSClient, str]) -> None:
    def settings(**values: object) -> Settings:
        return Settings(
            _env_file=None,  # pyright: ignore[reportCallIssue]
            environment="staging",
            auth_mode="workos",
            workos_api_key="k",
            workos_client_id="c",
            cookie_secret="x" * 44,
            **values,  # pyright: ignore[reportArgumentType]
        )

    with pytest.raises(RootKeyNotConfiguredError, match="PA_SAKHA_KMS_KEY_ID"):
        create_key_wrapper(settings())
    wrapper = create_key_wrapper(settings(kms_key_id=kms[1]))
    assert isinstance(wrapper, KmsKeyWrapper) and wrapper.key_id == kms[1]
    # Not botocore's minute to connect and minute to read, inside a database session.
    config: Any = wrapper._client.meta.config  # pyright: ignore[reportPrivateUsage]
    assert (config.connect_timeout, config.read_timeout) == (2, 3)
    assert config.retries == {"total_max_attempts": 3, "mode": "standard"}


@pytest.mark.parametrize("code", ["ThrottlingException", "KMSInternalException", "AccessDenied"])
def test_a_fault_at_kms_is_not_read_as_a_key_that_is_gone(code: str) -> None:
    """A workflow stops for good on `DecryptionError` (the person's keys are shredded). KMS
    being busy for a moment must not look like that (report 29, L2)."""

    class Busy:
        def decrypt(self, **_: object) -> dict[str, bytes]:
            raise ClientError({"Error": {"Code": code, "Message": "later"}}, "Decrypt")

    wrapper = KmsKeyWrapper(Busy(), "key")  # pyright: ignore[reportArgumentType]
    with pytest.raises(ClientError):
        wrapper.unwrap(b"wrapped", aad=b"user_keys|alice|1", key_id="key")


async def test_the_keyring_caches_kms_unwraps_briefly_and_forgets_on_shred(
    kms: tuple[KMSClient, str], sessions: Sessions
) -> None:
    now = [1000.0]
    wrapper = Counting(*kms)
    keyring = Keyring(wrapper, clock=lambda: now[0])
    user = await create_account(sessions, keyring)
    async with user_session(sessions, user) as db:
        first = await keyring.current(db, user)
        again = await keyring.current(db, user)
        assert first == again and wrapper.unwraps == 1  # one KMS call for both
        now[0] += CACHE_SECONDS + 1
        await keyring.current(db, user)
        assert wrapper.unwraps == 2  # expired, asked KMS again
        await keyring.shred(db, user)
        with pytest.raises(KeyShreddedError):
            await keyring.current(db, user)
    stranger = uuid4()
    async with user_session(sessions, user) as db:
        with pytest.raises(KeyShreddedError):
            await keyring.get(db, stranger, 1)


async def test_a_new_root_key_still_reads_what_the_old_one_wrapped(
    kms: tuple[KMSClient, str], sessions: Sessions
) -> None:
    client, old = kms
    new = client.create_key(Description="the next root key")["KeyMetadata"]["KeyId"]
    before = Keyring(KmsKeyWrapper(client, old))
    user = await create_account(sessions, before)
    async with user_session(sessions, user) as db:
        version, dek = await before.current(db, user)

    after = Keyring(KmsKeyWrapper(client, new, frozenset({old})))
    async with user_session(sessions, user) as db:
        assert await after.current(db, user) == (version, dek)  # asked of the key the row names
    newcomer = await create_account(sessions, after)
    async with user_session(sessions, newcomer) as db:
        row = await db.get(UserKey, (newcomer, 1))
        assert row is not None and row.wrapper_key_id == new

    # A process that was not told about the old key refuses the row.
    async with user_session(sessions, user) as db:
        with pytest.raises(DecryptionError, match="does not accept"):
            await Keyring(KmsKeyWrapper(client, new)).current(db, user)
    # And KMS itself refuses the wrong key for it: IncorrectKeyException at AWS, which is a
    # key that will never open; the fake answers with a plain denial, which is passed on.
    with pytest.raises((DecryptionError, ClientError)):
        KmsKeyWrapper(client, new, frozenset({old})).unwrap(
            row.wrapped_dek, aad=f"user_keys|{newcomer}|1".encode(), key_id=old
        )


def test_old_root_keys_come_from_a_comma_separated_setting() -> None:
    settings = Settings(_env_file=None, kms_old_key_ids="a, b")  # pyright: ignore[reportCallIssue, reportArgumentType]
    assert settings.kms_old_key_ids == ["a", "b"]


async def test_data_keys_are_wrapped_again_under_a_new_root_key(
    kms: tuple[KMSClient, str], sessions: Sessions, rotator: Sessions
) -> None:
    client, old = kms
    new = client.create_key(Description="the next root key")["KeyMetadata"]["KeyId"]
    before = Keyring(KmsKeyWrapper(client, old))
    user, other = await create_account(sessions, before), await create_account(sessions, before)
    await start(rotator, before, user)  # two versions, so two keys to wrap again
    async with user_session(sessions, user) as db:
        said = await append_event(db, before, user, source="app", trust="user_direct", text="hi")
        keys = {v: await before.get(db, user, v) for v in (1, 2)}

    # Told about a root key that wrapped nothing here: the people under the old one are not
    # done, and their rows are as they were.
    stranger = client.create_key(Description="another")["KeyMetadata"]["KeyId"]
    lost = Keyring(KmsKeyWrapper(client, new, frozenset({stranger})))
    _, failed = await rewrap(rotator, lost, new)
    assert failed >= 2

    after = Keyring(KmsKeyWrapper(client, new, frozenset({old})))
    async with user_session(rotator, other) as db:  # one person at a time
        assert await after.rewrap(db, user) == 0
    done, _ = await rewrap(rotator, after, new)
    assert done >= 3  # two versions of one person and one of the other
    assert (await rewrap(rotator, after, new))[0] == 0

    # A process that knows only the new root key reads everything: same data keys, and the
    # content they sealed was not touched.
    only_new = Keyring(KmsKeyWrapper(client, new))
    async with user_session(sessions, user) as db:
        assert {v: await only_new.get(db, user, v) for v in (1, 2)} == keys
        rows = list(await db.scalars(select(UserKey).where(UserKey.user_id == user)))
        assert {row.wrapper_key_id for row in rows} == {new}
        assert await read_event_text(db, only_new, said) == "hi"


async def test_a_wrap_that_does_not_open_to_the_same_key_is_never_stored(
    kms: tuple[KMSClient, str], sessions: Sessions, rotator: Sessions
) -> None:
    client, old = kms
    new = client.create_key(Description="the next root key")["KeyMetadata"]["KeyId"]
    user = await create_account(sessions, Keyring(KmsKeyWrapper(client, old)))

    class Garbled(KmsKeyWrapper):
        def unwrap(self, wrapped: bytes, *, aad: bytes, key_id: str) -> bytes:
            opened = super().unwrap(wrapped, aad=aad, key_id=key_id)
            return bytes(32) if key_id == new else opened

    with pytest.raises(DecryptionError, match="did not unwrap to itself"):
        async with user_session(rotator, user) as db:
            await Keyring(Garbled(client, new, frozenset({old}))).rewrap(db, user)
    async with user_session(sessions, user) as db:
        row = await db.get(UserKey, (user, 1))
        assert row is not None and row.wrapper_key_id == old
