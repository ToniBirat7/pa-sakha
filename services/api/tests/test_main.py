import sys
from typing import Any

import pytest

from pa_sakha_api import __main__ as entry


def _start(monkeypatch: pytest.MonkeyPatch, *argv: str) -> list[dict[str, Any]]:
    runs: list[dict[str, Any]] = []

    def run(*_args: object, **kwargs: Any) -> None:
        runs.append(kwargs)

    monkeypatch.setattr(entry.uvicorn, "run", run)
    monkeypatch.setattr(sys, "argv", ["pa_sakha_api", *argv])
    entry.main()
    return runs


@pytest.mark.parametrize(
    "host", ["127.0.0.1", "localhost", "::1", "100.101.102.103", "fd7a:115c:a1e0::1"]
)
def test_dev_sign_in_listens_on_this_machine_or_the_tailnet(
    monkeypatch: pytest.MonkeyPatch, host: str
) -> None:
    monkeypatch.setenv("PA_SAKHA_AUTH_MODE", "dev")
    assert _start(monkeypatch, "--host", host)[0]["host"] == host


@pytest.mark.parametrize("host", ["0.0.0.0", "::", "192.168.1.20", "example.org"])
def test_dev_sign_in_never_listens_where_others_reach_it(
    monkeypatch: pytest.MonkeyPatch, host: str
) -> None:
    # Dev sign-in takes any "dev:<subject>" token, so anyone who reaches the port is anyone.
    monkeypatch.setenv("PA_SAKHA_AUTH_MODE", "dev")
    with pytest.raises(SystemExit):
        _start(monkeypatch, "--host", host)
