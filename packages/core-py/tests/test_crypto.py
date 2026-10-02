import os
from uuid import uuid7

import pytest

from pa_sakha_core.crypto import (
    DecryptionError,
    LocalKeyWrapper,
    field_aad,
    key_version_of,
    new_dek,
    open_sealed,
    seal,
)

USER = uuid7()
ROW = uuid7()
AAD = field_aad(USER, "events", "content", ROW)


def test_seal_round_trips_and_records_key_version() -> None:
    dek = new_dek()
    blob = seal(dek, 7, b"call mom on Sunday", aad=AAD)
    assert b"call mom" not in blob
    assert key_version_of(blob) == 7
    assert open_sealed(dek, blob, aad=AAD) == b"call mom on Sunday"


def test_open_fails_with_another_key() -> None:
    blob = seal(new_dek(), 1, b"secret", aad=AAD)
    with pytest.raises(DecryptionError):
        open_sealed(new_dek(), blob, aad=AAD)


def test_open_fails_when_bound_to_another_row_or_user() -> None:
    dek = new_dek()
    blob = seal(dek, 1, b"secret", aad=AAD)
    with pytest.raises(DecryptionError):
        open_sealed(dek, blob, aad=field_aad(USER, "events", "content", uuid7()))
    with pytest.raises(DecryptionError):
        open_sealed(dek, blob, aad=field_aad(uuid7(), "events", "content", ROW))


def test_open_fails_on_tampered_ciphertext_or_header() -> None:
    dek = new_dek()
    blob = bytearray(seal(dek, 1, b"secret", aad=AAD))
    tampered_body = bytes(blob[:-1]) + bytes([blob[-1] ^ 1])
    with pytest.raises(DecryptionError):
        open_sealed(dek, tampered_body, aad=AAD)
    blob[4] ^= 1  # key_version byte is authenticated too
    with pytest.raises(DecryptionError):
        open_sealed(dek, bytes(blob), aad=AAD)


def test_local_wrapper_round_trips_and_rejects_other_aad() -> None:
    wrapper = LocalKeyWrapper(os.urandom(32))
    dek = new_dek()
    wrapped = wrapper.wrap(dek, aad=b"user_keys|a|1")
    assert wrapper.unwrap(wrapped, aad=b"user_keys|a|1", key_id=wrapper.key_id) == dek
    with pytest.raises(DecryptionError):
        wrapper.unwrap(wrapped, aad=b"user_keys|b|1", key_id=wrapper.key_id)


def test_local_wrapper_requires_32_byte_root_key() -> None:
    with pytest.raises(ValueError, match="32 bytes"):
        LocalKeyWrapper(b"short")
