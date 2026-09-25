import pytest

from pa_sakha_core.settings import Settings


def test_environment_defaults_to_local(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PA_SAKHA_ENVIRONMENT", raising=False)
    assert Settings(_env_file=None).environment == "local"  # pyright: ignore[reportCallIssue]


def test_environment_reads_prefixed_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PA_SAKHA_ENVIRONMENT", "staging")
    assert Settings(_env_file=None).environment == "staging"  # pyright: ignore[reportCallIssue]
