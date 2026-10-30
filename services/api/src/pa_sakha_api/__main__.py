import argparse
import ipaddress

import uvicorn

from pa_sakha_core.settings import Settings

# Tailscale's addresses (https://tailscale.com/kb/1015/100.x-addresses and
# https://tailscale.com/kb/1033/ip-and-dns-addresses, checked 2026-10-30):
# never exposed to the public internet.
TAILNET = (ipaddress.ip_network("100.64.0.0/10"), ipaddress.ip_network("fd7a:115c:a1e0::/48"))


def only_this_machine_or_tailnet(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return address.is_loopback or any(address in network for network in TAILNET)


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_api")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true")
    # Seconds to finish in-flight requests after SIGTERM; DBOS then stops with the lifespan and
    # resumes unfinished workflows on the next start. Keep it under the platform's stop timeout
    # (ECS allows 120 s at most). A turn may run for 180 s, so one that is still going after
    # this is cut and answered late by the sweep (ADR 0030); an idle process stops at once.
    parser.add_argument("--graceful-timeout", type=int, default=110)
    args = parser.parse_args()
    # Dev sign-in takes any "dev:<subject>" token, so whoever reaches the port is whoever they
    # say: it listens only where nobody else can reach it.
    if Settings().auth_mode == "dev" and not only_this_machine_or_tailnet(args.host):
        parser.error(f"dev sign-in listens on loopback or a Tailscale address, not {args.host}")
    uvicorn.run(
        "pa_sakha_api.app:create_app",
        factory=True,
        host=args.host,
        port=args.port,
        reload=args.reload,
        timeout_graceful_shutdown=args.graceful_timeout,
        # An idle connection is kept longer than the load balancer keeps its side (60 s by
        # default), or the balancer may send a request down a connection this side has just
        # closed and answer 502 (report 28 section 3.4).
        timeout_keep_alive=75,
        proxy_headers=True,
        forwarded_allow_ips="*",  # behind the load balancer or the web proxy only
    )


if __name__ == "__main__":
    main()
