"""Envelope encryption primitives (ADR 0009, ADR 0017).

Content is sealed with AES-256-GCM under a per-user data key (DEK). The associated data binds
each blob to its user, table, column and row, so a blob copied elsewhere does not decrypt.
DEKs are stored wrapped by a root key; `KeyWrapper` hides whether that root key is local or KMS.
"""

import os
import struct
from typing import Protocol
from uuid import UUID

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

FORMAT_V1 = 1
_HEADER = struct.Struct(">BI")  # format, key_version
_NONCE_BYTES = 12
KEY_BYTES = 32


class DecryptionError(Exception):
    """The blob is malformed, tampered with, or bound to different associated data."""


class KeyShreddedError(Exception):
    """The user's data key no longer exists, so their content cannot be decrypted."""


class KeyWrapper(Protocol):
    """Wraps and unwraps per-user data keys with a root key."""

    @property
    def key_id(self) -> str: ...

    @property
    def remote(self) -> bool:
        """True when wrapping is a network call (KMS): the keyring runs it off the event loop
        and caches unwrapped keys briefly."""
        ...

    def wrap(self, dek: bytes, *, aad: bytes) -> bytes: ...

    def unwrap(self, wrapped: bytes, *, aad: bytes, key_id: str) -> bytes:
        """`key_id` is the root key the row says wrapped it (`user_keys.wrapper_key_id`), not
        the one this process wraps with: after the root key changes, old rows still name
        the old one (report 25 section 1.5)."""
        ...


class LocalKeyWrapper:
    """Root key held in process memory. For local development and tests only."""

    def __init__(self, root_key: bytes, key_id: str = "local-v1") -> None:
        if len(root_key) != KEY_BYTES:
            raise ValueError("root key must be 32 bytes")
        self._aead = AESGCM(root_key)
        self._key_id = key_id

    @property
    def key_id(self) -> str:
        return self._key_id

    @property
    def remote(self) -> bool:
        return False

    def wrap(self, dek: bytes, *, aad: bytes) -> bytes:
        nonce = os.urandom(_NONCE_BYTES)
        return nonce + self._aead.encrypt(nonce, dek, aad)

    def unwrap(self, wrapped: bytes, *, aad: bytes, key_id: str) -> bytes:
        del key_id  # one root key in memory: a key wrapped by another fails to decrypt
        try:
            return self._aead.decrypt(wrapped[:_NONCE_BYTES], wrapped[_NONCE_BYTES:], aad)
        except Exception as exc:
            raise DecryptionError("cannot unwrap data key") from exc


def new_dek() -> bytes:
    return AESGCM.generate_key(bit_length=KEY_BYTES * 8)


def field_aad(user_id: UUID, table: str, column: str, row_id: UUID) -> bytes:
    return f"{user_id}|{table}.{column}|{row_id}".encode()


def header(key_version: int) -> bytes:
    """The first bytes of everything sealed under `key_version`, in the clear: which rows are
    still under an older key is a comparison on them (report 25 section 4.4)."""
    return _HEADER.pack(FORMAT_V1, key_version)


def seal(dek: bytes, key_version: int, plaintext: bytes, *, aad: bytes) -> bytes:
    nonce = os.urandom(_NONCE_BYTES)
    header = _HEADER.pack(FORMAT_V1, key_version)
    return header + nonce + AESGCM(dek).encrypt(nonce, plaintext, header + aad)


def key_version_of(blob: bytes) -> int:
    return _parse_header(blob)[1]


def open_sealed(dek: bytes, blob: bytes, *, aad: bytes) -> bytes:
    _parse_header(blob)
    header = blob[: _HEADER.size]
    nonce = blob[_HEADER.size : _HEADER.size + _NONCE_BYTES]
    try:
        return AESGCM(dek).decrypt(nonce, blob[_HEADER.size + _NONCE_BYTES :], header + aad)
    except Exception as exc:
        raise DecryptionError("cannot decrypt sealed value") from exc


def _parse_header(blob: bytes) -> tuple[int, int]:
    if len(blob) < _HEADER.size + _NONCE_BYTES + 16:
        raise DecryptionError("sealed value is too short")
    fmt, key_version = _HEADER.unpack_from(blob)
    if fmt != FORMAT_V1:
        raise DecryptionError(f"unknown sealed format {fmt}")
    return fmt, key_version
