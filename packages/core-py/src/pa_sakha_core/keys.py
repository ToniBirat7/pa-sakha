import base64
from typing import TYPE_CHECKING

import boto3
from botocore.exceptions import ClientError

from pa_sakha_core.crypto import KEY_BYTES, DecryptionError, KeyWrapper, LocalKeyWrapper
from pa_sakha_core.settings import Settings

if TYPE_CHECKING:  # stubs are a development dependency; the image does not have them
    from mypy_boto3_kms import KMSClient


class RootKeyNotConfiguredError(RuntimeError):
    pass


def create_key_wrapper(settings: Settings) -> KeyWrapper:
    """Root key wrapper for data keys: local key in dev and test, AWS KMS elsewhere."""
    if settings.environment in ("staging", "production"):
        if settings.kms_key_id is None:
            raise RootKeyNotConfiguredError(
                f"{settings.environment} needs PA_SAKHA_KMS_KEY_ID (an AWS KMS key); a local root "
                "key is only for local and test environments"
            )
        # Region and credentials come from the standard AWS chain (the task role on ECS).
        client: KMSClient = boto3.client("kms")  # pyright: ignore[reportUnknownMemberType]
        return KmsKeyWrapper(client, settings.kms_key_id, frozenset(settings.kms_old_key_ids))
    if settings.local_root_key is None:
        raise RootKeyNotConfiguredError(
            "PA_SAKHA_LOCAL_ROOT_KEY is not set. Generate one with: "
            'python -c "import base64, os; print(base64.b64encode(os.urandom(32)).decode())"'
        )
    root_key = base64.b64decode(settings.local_root_key.get_secret_value(), validate=True)
    if len(root_key) != KEY_BYTES:
        raise RootKeyNotConfiguredError("PA_SAKHA_LOCAL_ROOT_KEY must decode to 32 bytes")
    return LocalKeyWrapper(root_key)


class KmsKeyWrapper:
    """Data keys wrapped by an AWS KMS key (staging and production, ADR 0017, ADR 0022).

    The root key never leaves KMS. Each wrap is bound to its user and key version through KMS
    encryption context, so a wrapped key copied onto another user's row does not unwrap.

    New keys are wrapped by `key_id`. A stored key is unwrapped by the KMS key its row names,
    which must be `key_id` or one of `old_key_ids`: with a `KeyId` given, KMS refuses
    ciphertext made under another key, so asking with the configured one would make every
    user unreadable the day the root key changes (report 25 section 1.5). A row naming a key
    outside the set is refused without a call: the table is not what chooses the key.
    """

    def __init__(
        self, client: KMSClient, key_id: str, old_key_ids: frozenset[str] = frozenset()
    ) -> None:
        self._client, self._key_id = client, key_id
        self._accepted = old_key_ids | {key_id}

    @property
    def key_id(self) -> str:
        return self._key_id

    @property
    def remote(self) -> bool:
        return True

    def wrap(self, dek: bytes, *, aad: bytes) -> bytes:
        response = self._client.encrypt(
            KeyId=self._key_id, Plaintext=dek, EncryptionContext=_context(aad)
        )
        return response["CiphertextBlob"]

    def unwrap(self, wrapped: bytes, *, aad: bytes, key_id: str) -> bytes:
        if key_id not in self._accepted:
            raise DecryptionError("data key wrapped by a root key this process does not accept")
        try:
            response = self._client.decrypt(
                KeyId=key_id, CiphertextBlob=wrapped, EncryptionContext=_context(aad)
            )
        except ClientError as exc:
            raise DecryptionError("cannot unwrap data key") from exc
        return response["Plaintext"]


def _context(aad: bytes) -> dict[str, str]:
    return {"pa_sakha": aad.decode()}
