"""The API's timings against the platform's (hardening backlog B5, B11): read from the tofu
files, so a change on one side that breaks the other fails here."""

import re
from pathlib import Path

from pa_sakha_api.__main__ import GRACEFUL_S, KEEP_ALIVE_S, refused_host
from pa_sakha_api.turns import FINISH_WITHIN_S
from pa_sakha_core.chat import TURN_DEADLINE

TOFU = Path(__file__).parents[3] / "infra" / "tofu"


def _number(file: str, name: str) -> int:
    found = re.findall(rf"\b{name}\s*=\s*(\d+)", (TOFU / file).read_text(encoding="utf-8"))
    assert len(found) == 1, (file, name, found)
    return int(found[0])


def test_a_stop_ends_inside_the_platforms_stop_timeout() -> None:
    # The drain, the wait on turns whose client left, and 15 s to stop the workflows and send
    # the last spans: with 110 and 100 a stop ran to 210 s and was killed before either.
    assert GRACEFUL_S + FINISH_WITHIN_S + 15 <= _number("ecs.tf", "stopTimeout")


def test_the_balancer_never_holds_a_connection_the_api_has_closed() -> None:
    idle = _number("alb.tf", "idle_timeout")
    assert idle > TURN_DEADLINE.total_seconds()  # a quiet turn is not cut by the balancer
    assert KEEP_ALIVE_S > idle  # else a request down a connection just closed answers 502


def test_dev_sign_in_listens_only_where_nobody_else_reaches_it() -> None:
    """Dev sign-in makes whoever reaches the port whoever they say they are."""
    assert refused_host("dev", "127.0.0.1", contained=False) is None
    assert refused_host("dev", "100.78.70.49", contained=False) is None  # the tailnet
    assert refused_host("dev", "0.0.0.0", contained=False) is not None
    assert refused_host("dev", "192.168.1.5", contained=False) is not None
    # The production-shaped stack's API, reached only through its proxy on the host's loopback.
    assert refused_host("dev", "0.0.0.0", contained=True) is None
    assert refused_host("invite", "0.0.0.0", contained=False) is None
