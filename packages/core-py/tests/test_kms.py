from collections.abc import Iterator
from uuid import uuid4

import boto3
import pytest
from moto import mock_aws
from mypy_boto3_kms import KMSClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.crypto import DecryptionError, KeyShreddedError
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import CACHE_SECONDS, Keyring
from pa_sakha_core.db.models import UserKey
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
    with pytest.raises(DecryptionError):  # and KMS itself refuses the wrong key for it
        KmsKeyWrapper(client, new, frozenset({old})).unwrap(
            row.wrapped_dek, aad=f"user_keys|{newcomer}|1".encode(), key_id=old
        )


def test_old_root_keys_come_from_a_comma_separated_setting() -> None:
    settings = Settings(_env_file=None, kms_old_key_ids="a, b")  # pyright: ignore[reportCallIssue, reportArgumentType]
    assert settings.kms_old_key_ids == ["a", "b"]
