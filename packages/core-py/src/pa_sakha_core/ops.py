"""Provider health and capacity, from `provider_attempts` (migration 0022): no user, no content.

`python -m pa_sakha_core.ops health [--hours 24] [--check]` prints, per endpoint, the attempts,
the share answered, rate limits (429), server and network failures, and p95 latency; then, per
key slot, the last 24 hours of requests and tokens against the provider's daily caps in the
registry. A slot at 80% of a cap is a warning, at 100% it is full. `--check` exits 1 on a
warning, so a cron job or a monitor can alert. Runs as the reporting role, like the KPIs.
The API runs the same check hourly (`workflows.provider_watch`) and logs each alert.
"""

import argparse
import asyncio
import sys
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from pa_sakha_core.kpi import reporting_engine
from pa_sakha_core.llm.registry import Registry, load_registry
from pa_sakha_core.settings import Settings

WARN_AT = 0.8
FAILING_AT = 0.2  # a share of attempts not answered that needs a look
KEEP = timedelta(days=30)  # the API purges older attempts daily (workflows.ledger_retention)


@dataclass(frozen=True)
class EndpointHealth:
    endpoint: str
    attempts: int
    answered: int
    limited: int  # 429
    failed: int  # 5xx or no response
    p95_ms: float | None

    @property
    def failing(self) -> bool:
        return self.attempts > 0 and (self.attempts - self.answered) / self.attempts >= FAILING_AT


@dataclass(frozen=True)
class SlotUse:
    endpoint: str
    slot: int
    requests: int
    tokens: int
    share: float | None  # of the tightest daily cap; None without published caps

    @property
    def level(self) -> str:
        if self.share is None:
            return "no cap known"
        return "full" if self.share >= 1 else "warning" if self.share >= WARN_AT else "ok"


_HEALTH = """
    SELECT endpoint, count(*) AS attempts,
           count(*) FILTER (WHERE status = 200) AS answered,
           count(*) FILTER (WHERE status = 429) AS limited,
           count(*) FILTER (WHERE status >= 500 OR status = 0) AS failed,
           percentile_cont(0.95) WITHIN GROUP (ORDER BY latency_ms)
             FILTER (WHERE status = 200) AS p95
      FROM provider_attempts WHERE at > :since
     GROUP BY endpoint ORDER BY endpoint
"""
_SLOTS = """
    SELECT endpoint, slot, count(*) FILTER (WHERE status = 200) AS requests,
           coalesce(sum(input_tokens + output_tokens), 0) AS tokens
      FROM provider_attempts WHERE at > :day
     GROUP BY endpoint, slot ORDER BY endpoint, slot
"""


def caps(registry: Registry) -> dict[str, tuple[int | None, int | None]]:
    """ "provider:model": (requests a day, tokens a day), where the registry knows them."""
    return {
        f"{e.provider}:{e.model}": (e.limits.rpd, e.limits.tpd)
        for e in registry.endpoints.values()
        if e.limits is not None
    }


def share(requests: int, tokens: int, cap: tuple[int | None, int | None] | None) -> float | None:
    if cap is None or cap == (None, None):
        return None
    rpd, tpd = cap
    return max(requests / rpd if rpd else 0.0, tokens / tpd if tpd else 0.0)


async def health(
    db: AsyncConnection | AsyncSession,
    registry: Registry,
    hours: int = 24,
    now: datetime | None = None,
) -> tuple[list[EndpointHealth], list[SlotUse]]:
    now = now or datetime.now(UTC)
    known = caps(registry)
    rows = await db.execute(text(_HEALTH), {"since": now - timedelta(hours=hours)})
    endpoints = [
        EndpointHealth(r.endpoint, r.attempts, r.answered, r.limited, r.failed, r.p95) for r in rows
    ]
    rows = await db.execute(text(_SLOTS), {"day": now - timedelta(days=1)})
    slots = [
        SlotUse(r.endpoint, r.slot, r.requests, int(r.tokens),
                share(r.requests, int(r.tokens), known.get(r.endpoint)))
        for r in rows
    ]  # fmt: skip
    return endpoints, slots


def alerts(endpoints: list[EndpointHealth], slots: list[SlotUse]) -> list[str]:
    """What needs a look, one line each: endpoints and slot numbers only, never a key."""
    out = [
        f"{e.endpoint}: {e.attempts - e.answered} of {e.attempts} attempts unanswered"
        for e in endpoints
        if e.failing
    ]
    out += [
        f"{s.endpoint} slot {s.slot}: {s.share:.0%} of its daily cap"
        for s in slots
        if s.share is not None and s.level in ("warning", "full")
    ]
    return out


def lines(endpoints: list[EndpointHealth], slots: list[SlotUse], hours: int) -> list[str]:
    out = [f"Providers, last {hours} hours"]
    for e in endpoints:
        p95 = f"{e.p95_ms:.0f} ms" if e.p95_ms is not None else "-"
        flag = "  NEEDS A LOOK" if e.failing else ""
        out.append(
            f"  {e.endpoint}: {e.attempts} attempts, {e.answered} answered, {e.limited} rate "
            f"limited, {e.failed} failed, p95 {p95}{flag}"
        )
    out.append("Key slots, last 24 hours, against the daily caps")
    for s in slots:
        used = f"{s.share:.0%}" if s.share is not None else "-"
        out.append(
            f"  {s.endpoint} slot {s.slot}: {s.requests} requests, {s.tokens:,} tokens, "
            f"{used} of cap ({s.level})"
        )
    return out


async def _main(hours: int, check: bool) -> int:
    settings = Settings()
    engine = reporting_engine(settings)
    try:
        async with engine.connect() as db:
            endpoints, slots = await health(db, load_registry(settings.model_registry), hours)
    finally:
        await engine.dispose()
    print("\n".join(lines(endpoints, slots, hours)))
    return 1 if check and alerts(endpoints, slots) else 0


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_core.ops")
    commands = parser.add_subparsers(dest="command", required=True)
    report = commands.add_parser("health", help="provider health and daily-cap headroom")
    report.add_argument("--hours", type=int, default=24)
    report.add_argument("--check", action="store_true", help="exit 1 when something needs a look")
    args = parser.parse_args()
    sys.exit(asyncio.run(_main(args.hours, args.check)))


if __name__ == "__main__":
    main()
