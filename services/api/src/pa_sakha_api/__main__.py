import argparse
import copy
import ipaddress
import logging
from typing import Any

import uvicorn
import uvicorn.config

from pa_sakha_core.settings import Settings

# The app's own loggers, whose lines are metadata only (CLAUDE.md): never a person's words.
OURS = ("pa_sakha_core", "pa_sakha_api")

# Tailscale's addresses (https://tailscale.com/kb/1015/100.x-addresses and
# https://tailscale.com/kb/1033/ip-and-dns-addresses, checked 2026-10-30):
# never exposed to the public internet.
TAILNET = (ipaddress.ip_network("100.64.0.0/10"), ipaddress.ip_network("fd7a:115c:a1e0::/48"))


GRACEFUL_S = 80
KEEP_ALIVE_S = 250


def only_this_machine_or_tailnet(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return address.is_loopback or any(address in network for network in TAILNET)


def configure_logging() -> None:
    """Our INFO lines reach the journal. Uvicorn configures only its own loggers and leaves
    the root at WARNING, so what Talk and the turns log at INFO ("talk: the front answered
    in ...", "questions in prose: ...") was never written, and the founder's live test of
    2026-11-07 could not be read back from the logs."""
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    for name in OURS:
        logging.getLogger(name).setLevel(logging.INFO)


class NoQuery(logging.Filter):
    """Drops the query string from the paths uvicorn writes: its access line and its
    WebSocket lines carry `get_path_with_query_string`, and a query can hold a person's words
    (`/v1/memory/search?q=...`) or a one-use ticket, while the journal holds metadata only."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(
                arg.split("?", 1)[0] if isinstance(arg, str) and arg.startswith("/") else arg
                for arg in record.args
            )
        return True


def log_config() -> dict[str, Any]:
    """Uvicorn's own logging, with every handler behind `NoQuery`."""
    config = copy.deepcopy(uvicorn.config.LOGGING_CONFIG)
    config["filters"] = {"no_query": {"()": NoQuery}}
    for handler in config["handlers"].values():
        handler["filters"] = ["no_query"]
    return config


def refused_host(auth_mode: str, host: str, *, contained: bool) -> str | None:
    """Why the API may not listen on `host`, or None. Dev sign-in takes any "dev:<subject>"
    token, so whoever reaches the port is whoever they say: it listens only where nobody else
    can reach it, on loopback, a Tailscale address, or (`contained`) inside the
    production-shaped stack's own network, where only its web proxy reaches it and the proxy is
    published on the host's loopback alone (`infra/compose.stack.yml`)."""
    if auth_mode != "dev" or contained or only_this_machine_or_tailnet(host):
        return None
    return f"dev sign-in listens on loopback or a Tailscale address, not {host}"


def main() -> None:
    configure_logging()
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_api")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true")
    # Seconds to finish in-flight requests after SIGTERM; then the lifespan waits up to
    # `turns.FINISH_WITHIN_S` (25) for turns whose client left, and stops DBOS, which resumes
    # unfinished workflows on the next start. Together they stay under the platform's stop
    # timeout (ECS allows 120 s at most): with 110 here and 100 there a stop ran to 210 s and
    # was killed before DBOS stopped or the last spans were sent. A turn may run for 180 s, so
    # one still going is cut and answered late by the sweep (ADR 0030); an idle process stops
    # at once.
    parser.add_argument("--graceful-timeout", type=int, default=GRACEFUL_S)
    # Only the production-shaped stack passes it: see `refused_host`.
    parser.add_argument("--contained", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if why := refused_host(Settings().auth_mode, args.host, contained=args.contained):
        parser.error(why)
    uvicorn.run(
        "pa_sakha_api.app:create_app",
        factory=True,
        host=args.host,
        port=args.port,
        reload=args.reload,
        timeout_graceful_shutdown=args.graceful_timeout,
        # An idle connection is kept longer than the load balancer keeps its side (240 s,
        # infra/tofu/alb.tf), or the balancer may send a request down a connection this side
        # has just closed and answer 502 (report 28 section 3.4).
        timeout_keep_alive=KEEP_ALIVE_S,
        log_config=log_config(),
        proxy_headers=True,
        forwarded_allow_ips="*",  # behind the load balancer or the web proxy only
    )


if __name__ == "__main__":
    main()
