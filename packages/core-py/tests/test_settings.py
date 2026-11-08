import pytest
from pydantic import SecretStr, ValidationError

from pa_sakha_core.settings import Settings

WORKOS = {
    "auth_mode": "workos",
    "workos_api_key": SecretStr("sk"),
    "workos_client_id": "client",
    "cookie_secret": SecretStr("c" * 43 + "="),
}


def _settings(**overrides: object) -> Settings:
    return Settings(_env_file=None, **overrides)  # pyright: ignore[reportCallIssue, reportArgumentType]


def test_a_test_that_names_no_database_gets_its_own_and_never_the_daily_one(
    database_url: str,
) -> None:
    # The root conftest's guard: a forgotten `database_url` once put a test's workflows in the
    # daily database, where the founder's running API took them up (2026-11-07).
    assert Settings().database_url == database_url
    assert not database_url.endswith("/pasakha")


def test_environment_defaults_to_local(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PA_SAKHA_ENVIRONMENT", raising=False)
    assert _settings().environment == "local"


def test_environment_reads_prefixed_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PA_SAKHA_ENVIRONMENT", "test")
    assert _settings().environment == "test"


@pytest.mark.parametrize("environment", ["staging", "production"])
def test_dev_auth_is_refused_outside_local_and_test(environment: str) -> None:
    with pytest.raises(ValidationError, match="AUTH_MODE=dev is not allowed"):
        _settings(environment=environment, auth_mode="dev")
    assert _settings(environment=environment, **WORKOS).auth_mode == "workos"


def test_workos_auth_needs_credentials() -> None:
    with pytest.raises(ValidationError, match="needs WORKOS_API_KEY"):
        _settings(auth_mode="workos")


def test_deployed_environments_need_a_cookie_secret() -> None:
    no_secret = {k: v for k, v in WORKOS.items() if k != "cookie_secret"}
    with pytest.raises(ValidationError, match="COOKIE_SECRET is required in production"):
        _settings(environment="production", **no_secret)
