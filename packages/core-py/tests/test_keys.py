import base64
import os

import pytest
from pydantic import SecretStr

from pa_sakha_core.keys import RootKeyNotConfiguredError, create_key_wrapper
from pa_sakha_core.settings import Settings


def _settings(**overrides: object) -> Settings:
    return Settings(_env_file=None, **overrides)  # pyright: ignore[reportCallIssue, reportArgumentType]


def test_local_root_key_builds_a_working_wrapper() -> None:
    key = SecretStr(base64.b64encode(os.urandom(32)).decode())
    wrapper = create_key_wrapper(_settings(environment="test", local_root_key=key))
    wrapped = wrapper.wrap(b"k" * 32, aad=b"a")
    assert wrapper.unwrap(wrapped, aad=b"a", key_id=wrapper.key_id) == b"k" * 32


def test_missing_local_root_key_explains_how_to_make_one(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PA_SAKHA_LOCAL_ROOT_KEY", raising=False)
    with pytest.raises(RootKeyNotConfiguredError, match=r"os\.urandom"):
        create_key_wrapper(_settings(environment="local"))


def test_wrong_size_root_key_is_rejected() -> None:
    key = SecretStr(base64.b64encode(b"short").decode())
    with pytest.raises(RootKeyNotConfiguredError, match="32 bytes"):
        create_key_wrapper(_settings(environment="local", local_root_key=key))


@pytest.mark.parametrize("environment", ["staging", "production"])
def test_deployed_environments_refuse_a_local_root_key(environment: str) -> None:
    key = SecretStr(base64.b64encode(os.urandom(32)).decode())
    workos = {
        "auth_mode": "workos",
        "workos_api_key": key,
        "workos_client_id": "client",
        "cookie_secret": key,
    }
    with pytest.raises(RootKeyNotConfiguredError, match="KMS"):
        create_key_wrapper(_settings(environment=environment, local_root_key=key, **workos))
