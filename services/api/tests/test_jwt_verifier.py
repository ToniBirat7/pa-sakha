import hashlib
import hmac
import json
import time

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.utils import base64url_encode
from workos_fake import ISSUER, KEY, LocalKeys, access_token

from pa_sakha_api.auth import JwtVerifier, KeysUnreachableError, TokenError

VERIFIER = JwtVerifier(LocalKeys(), ISSUER)


async def test_valid_token_yields_subject_session_and_expiry() -> None:
    claims = await VERIFIER.verify(access_token("user_a"))
    assert (claims.subject, claims.session_id) == ("user_a", "session_user_a")
    assert claims.expires_at.timestamp() > time.time()


@pytest.mark.parametrize(
    "token",
    [
        access_token("user_a", expires_in=-60),
        access_token("user_a", iss="https://evil.example/"),
        access_token("user_a", sid=None),
        access_token("user_a", sub=None),
        "not-a-jwt",
    ],
    ids=["expired", "wrong-issuer", "no-sid", "no-sub", "garbage"],
)
async def test_invalid_tokens_are_rejected(token: str) -> None:
    with pytest.raises(TokenError):
        await VERIFIER.verify(token)


async def test_token_signed_by_another_key_is_rejected() -> None:
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = int(time.time())
    claims = {"sub": "u", "sid": "s", "iss": ISSUER, "iat": now, "exp": now + 60}
    with pytest.raises(TokenError):
        await VERIFIER.verify(jwt.encode(claims, other, algorithm="RS256"))


def _forge(header: dict[str, str], claims: dict[str, object], secret: bytes | None) -> str:
    """Hand-built JWT; PyJWT refuses to create these, which is the point."""
    b64 = base64url_encode
    signing_input = b64(json.dumps(header).encode()) + b"." + b64(json.dumps(claims).encode())
    signature = hmac.new(secret, signing_input, hashlib.sha256).digest() if secret else b""
    return (signing_input + b"." + b64(signature)).decode()


async def test_algorithm_confusion_and_none_are_rejected() -> None:
    now = int(time.time())
    claims: dict[str, object] = {"sub": "u", "sid": "s", "iss": ISSUER, "iat": now, "exp": now + 60}
    public_pem = KEY.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    hs256_with_public_key = _forge({"alg": "HS256", "typ": "JWT"}, claims, public_pem)
    unsigned = _forge({"alg": "none", "typ": "JWT"}, claims, None)
    for token in (hs256_with_public_key, unsigned):
        with pytest.raises(TokenError):
            await VERIFIER.verify(token)


async def test_tampered_payload_is_rejected() -> None:
    header, _, signature = access_token("user_a").split(".")
    forged_payload = base64url_encode(b'{"sub":"user_b","sid":"s","iss":"x"}').decode()
    with pytest.raises(TokenError):
        await VERIFIER.verify(f"{header}.{forged_payload}.{signature}")


async def test_keys_that_cannot_be_fetched_are_not_an_invalid_token() -> None:
    """ "Invalid token" tells a client its session ended, and it signs the person out. An
    outage at the identity provider says nothing about the token (report 29, D3)."""

    class Unreachable:
        def get_signing_key_from_jwt(self, token: str) -> object:
            raise jwt.PyJWKClientConnectionError("timed out")

    with pytest.raises(KeysUnreachableError):
        await JwtVerifier(Unreachable(), ISSUER).verify(access_token("user_a"))
