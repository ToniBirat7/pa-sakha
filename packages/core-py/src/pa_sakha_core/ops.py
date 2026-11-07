"""Provider health and capacity, from `provider_attempts` (migration 0022): no user, no content.

`python -m pa_sakha_core.ops health [--hours 24] [--check]` prints, per endpoint, the attempts,
the share answered, rate limits (429), server and network failures, and p95 latency; then, per
key slot, the last 24 hours of requests and tokens against the provider's daily caps in the
registry. A slot at 80% of a cap is a warning, at 100% it is full. `--check` exits 1 on a
warning, so a cron job or a monitor can alert. Runs as the reporting role, like the KPIs.
The API runs the same check hourly (`workflows.provider_watch`) and logs each alert.

`python -m pa_sakha_core.ops prompts [--hours 48]` prints, per tier, each registry version and
prompt hash that model calls ran under in the window, when it was first seen at all, and its
calls and people in the window: after a bad deploy, the new hash is the writer to send back
(`memory.revert`, docs/architecture/after-a-bad-model-deploy.md). From `model_calls`, which
holds no content.

`python -m pa_sakha_core.ops levels [--hours 24] [--check]` prints three service levels
(migration 0046): chat messages answered in their own turn, captures sorted within five
minutes, morning and evening rituals due that were made within fifteen minutes of their hour
(one never made is missed); each against
its target, and `--check` exits 1 when one is below it. Counts only, across everyone.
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
    # Of the 429s, how many named a daily quota and how many a per-minute one (migration
    # 0070): a spent day needs another key or a wait until it resets, a busy minute does not.
    per_day: int = 0
    per_minute: int = 0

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
           count(*) FILTER (WHERE status = 429 AND quota ~ 'PerDay') AS per_day,
           count(*) FILTER (WHERE status = 429 AND quota ~ 'PerMinute') AS per_minute,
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


@dataclass(frozen=True)
class PromptUse:
    tier: str
    registry_version: int
    prompt: str | None  # None for calls made before hashes were recorded (migration 0031)
    first_seen: datetime  # ever, not in the window: a hash older than the deploy is not new
    calls: int  # in the window
    people: int  # in the window


# The ledger keeps 13 months (`retire_old_ledger`), so "first seen" reaches that far back.
_PROMPTS = """
    SELECT tier, registry_version, prompt, min(at) AS first_seen,
           count(*) FILTER (WHERE at > :since) AS calls,
           count(DISTINCT user_id) FILTER (WHERE at > :since) AS people
      FROM model_calls
     GROUP BY tier, registry_version, prompt
    HAVING max(at) > :since
     ORDER BY tier, first_seen DESC
"""


async def prompts(
    db: AsyncConnection | AsyncSession, hours: int = 48, now: datetime | None = None
) -> list[PromptUse]:
    now = now or datetime.now(UTC)
    rows = await db.execute(text(_PROMPTS), {"since": now - timedelta(hours=hours)})
    return [
        PromptUse(r.tier, r.registry_version, r.prompt, r.first_seen, r.calls, r.people)
        for r in rows
    ]


def prompt_lines(uses: list[PromptUse], hours: int) -> list[str]:
    out = [f"Prompts that model calls ran under, last {hours} hours (newest first per tier)"]
    for u in uses:
        name = u.prompt or "no hash recorded"
        first = u.first_seen.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")
        out.append(
            f"  {u.tier} registry {u.registry_version} prompt {name}: first seen {first}, "
            f"{u.calls} calls, {u.people} people"
        )
    return out


# Proposed targets, until the founder sets them (Q-56). A level is judged only on enough cases:
# below that, one slow turn would read as an outage.
TARGETS = {"turn": 0.99, "capture": 0.95, "ritual": 0.99}
JUDGED_FROM = 20
SETTLE = timedelta(minutes=5)  # the newest cases may still be on their way


@dataclass(frozen=True)
class Level:
    name: str
    met: int
    total: int

    @property
    def share(self) -> float | None:
        return self.met / self.total if self.total else None

    @property
    def below(self) -> bool:
        share = self.share
        return self.total >= JUDGED_FROM and share is not None and share < TARGETS[self.name]


async def levels(
    db: AsyncConnection | AsyncSession, hours: int = 24, now: datetime | None = None
) -> list[Level]:
    until = (now or datetime.now(UTC)) - SETTLE
    rows = await db.execute(
        text("SELECT level, met, total FROM service_levels(:since, :until)"),
        {"since": until - timedelta(hours=hours), "until": until},
    )
    return [Level(r.level, r.met, r.total) for r in rows]


def level_lines(found: list[Level], hours: int) -> list[str]:
    said = {
        "turn": "chat messages answered in their own turn",
        "capture": "captures sorted within five minutes",
        "ritual": "rituals due made within fifteen minutes of their hour",
    }
    out = [f"Service levels, last {hours} hours"]
    for level in found:
        share = f"{level.share:.1%}" if level.share is not None else "-"
        flag = "  BELOW TARGET" if level.below else ""
        out.append(
            f"  {level.name}: {level.met} of {level.total} {said[level.name]} ({share}, "
            f"target {TARGETS[level.name]:.0%}){flag}"
        )
    return out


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
        EndpointHealth(r.endpoint, r.attempts, r.answered, r.limited, r.failed, r.p95,
                       r.per_day, r.per_minute)
        for r in rows
    ]  # fmt: skip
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
        f"{e.endpoint}: {e.per_day} refusals named a daily quota" for e in endpoints if e.per_day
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
            f"limited (day {e.per_day}, minute {e.per_minute}), {e.failed} failed, "
            f"p95 {p95}{flag}"
        )
    out.append("Key slots, last 24 hours, against the daily caps")
    for s in slots:
        used = f"{s.share:.0%}" if s.share is not None else "-"
        out.append(
            f"  {s.endpoint} slot {s.slot}: {s.requests} requests, {s.tokens:,} tokens, "
            f"{used} of cap ({s.level})"
        )
    return out


# The stages of a spoken turn, each from the end of speech (migration 0058, report 43 step 1).
VOICE_STAGES = {
    "heard_ms": "words back",
    "written_ms": "reply begins to show",
    "sounded_ms": "reply first heard",
    "total_ms": "reply said",
}


@dataclass(frozen=True)
class VoiceStage:
    platform: str
    stage: str
    turns: int
    p50_ms: int | None
    p95_ms: int | None


async def voice(db: AsyncConnection | AsyncSession, hours: int = 168) -> list[VoiceStage]:
    """p50 and p95 of each stage per platform over the last `hours`."""
    out: list[VoiceStage] = []
    for stage in VOICE_STAGES:
        rows = await db.execute(
            text(
                # `stage` is one of VOICE_STAGES, never input.
                f"SELECT platform, transport, count({stage}) AS turns,"
                f" percentile_cont(0.5) WITHIN GROUP (ORDER BY {stage}) AS p50,"
                f" percentile_cont(0.95) WITHIN GROUP (ORDER BY {stage}) AS p95"
                " FROM voice_timings WHERE at > now() - make_interval(hours => :hours)"
                f" AND {stage} IS NOT NULL GROUP BY platform, transport"
                " ORDER BY platform, transport"
            ),
            {"hours": hours},
        )
        out += [
            VoiceStage(
                f"{r.platform}, {r.transport}",
                stage,
                r.turns,
                None if r.p50 is None else round(r.p50),
                None if r.p95 is None else round(r.p95),
            )
            for r in rows
        ]
    return out


def voice_lines(found: list[VoiceStage], hours: int) -> list[str]:
    out = [f"Spoken turns, last {hours} hours, from the end of speech"]
    if not found:
        return [*out, "  none measured"]
    for platform in sorted({s.platform for s in found}):
        out.append(f"  {platform}")
        for s in (s for s in found if s.platform == platform):
            out.append(
                f"    {VOICE_STAGES[s.stage]}: p50 {s.p50_ms} ms, p95 {s.p95_ms} ms"
                f" ({s.turns} turns)"
            )
    return out


async def _voice(hours: int) -> int:
    engine = reporting_engine(Settings())
    try:
        async with engine.connect() as db:
            found = await voice(db, hours)
    finally:
        await engine.dispose()
    print("\n".join(voice_lines(found, hours)))
    return 0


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


async def _prompts(hours: int) -> int:
    engine = reporting_engine(Settings())
    try:
        async with engine.connect() as db:
            uses = await prompts(db, hours)
    finally:
        await engine.dispose()
    print("\n".join(prompt_lines(uses, hours)))
    return 0


async def _levels(hours: int, check: bool) -> int:
    engine = reporting_engine(Settings())
    try:
        async with engine.connect() as db:
            found = await levels(db, hours)
    finally:
        await engine.dispose()
    print("\n".join(level_lines(found, hours)))
    return 1 if check and any(level.below for level in found) else 0


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_core.ops")
    commands = parser.add_subparsers(dest="command", required=True)
    report = commands.add_parser("health", help="provider health and daily-cap headroom")
    report.add_argument("--hours", type=int, default=24)
    report.add_argument("--check", action="store_true", help="exit 1 when something needs a look")
    named = commands.add_parser("prompts", help="registry versions and prompt hashes in use")
    named.add_argument("--hours", type=int, default=48)
    service = commands.add_parser("levels", help="three service levels against their targets")
    service.add_argument("--hours", type=int, default=24)
    service.add_argument("--check", action="store_true", help="exit 1 when one is below target")
    spoken = commands.add_parser("voice", help="how long spoken turns take, stage by stage")
    spoken.add_argument("--hours", type=int, default=168)
    args = parser.parse_args()
    if args.command == "voice":
        sys.exit(asyncio.run(_voice(args.hours)))
    if args.command == "levels":
        sys.exit(asyncio.run(_levels(args.hours, args.check)))
    if args.command == "prompts":
        sys.exit(asyncio.run(_prompts(args.hours)))
    sys.exit(asyncio.run(_main(args.hours, args.check)))


if __name__ == "__main__":
    main()
