"""The launch-gate numbers (#48, research 08 section 6.3), computed from metadata only.

Runs as the `pa_sakha_reporting` role, which reads ids, kinds, statuses, times and costs
across users and cannot read any sealed content (migration 0017). Definitions:

- Weekly Ritual Users (north star): users who complete 3 or more rituals in a week (by the
  ritual's local day). A morning plan is complete when accepted; an evening check-in or weekly
  review when the user replies, captures or acts on an item the same day after it arrives.
- Activated: a first plan within 24 hours of signup, and 2 or more evening check-ins completed
  in the first 3 days.
- D1, D7, D30: the share of activated users, old enough to be measured, who were active on
  that day after signup (a message, a capture or a completed ritual, by UTC day).
- Cohort: "nepal" for users whose time zone is Asia/Kathmandu (the lab), else "global".
- Proactivity: per nudge kind over the last 30 days, the share muted and the share snoozed.
- Rituals per week: rituals completed in the last 7 days per user who completed any (the M5
  gate asks for 4 or more).
- Corrections: facts the user replaced in the last 7 days, per weekly active user.
- COGS: model spend over the last 30 days per user active in them.

`python -m pa_sakha_core.kpi` prints the report.
"""

import argparse
import asyncio
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, create_async_engine

from pa_sakha_core.settings import Settings

REPORTING_ROLE = "pa_sakha_reporting"
NEPAL_ZONE = "Asia/Kathmandu"

_ACTIVITY = """
    SELECT user_id, (created_at AT TIME ZONE 'UTC')::date AS day
      FROM messages WHERE role = 'user'
    UNION SELECT user_id, (occurred_at AT TIME ZONE 'UTC')::date FROM events
    UNION SELECT user_id, (completed_at AT TIME ZONE 'UTC')::date
      FROM rituals WHERE completed_at IS NOT NULL
"""
_COHORT = f"""
    CASE WHEN s.timezone = '{NEPAL_ZONE}' THEN 'nepal'
         WHEN s.timezone IS NULL THEN 'unknown' ELSE 'global' END
"""


@dataclass(frozen=True)
class Retention:
    cohort: str
    signups: int
    activated: int
    d1: float | None  # None when no activated user is old enough yet
    d7: float | None
    d30: float | None


@dataclass(frozen=True)
class NudgeHealth:
    kind: str
    sent: int
    muted: float
    snoozed: float


@dataclass
class Report:
    at: datetime
    weekly_ritual_users: list[tuple[str, int]] = field(default_factory=list[tuple[str, int]])
    retention: list[Retention] = field(default_factory=list[Retention])
    nudges: list[NudgeHealth] = field(default_factory=list[NudgeHealth])
    corrections_per_weekly_user: float = 0.0
    rituals_per_ritual_user_week: float = 0.0
    monthly_active: int = 0
    cogs_per_active_user_usd: Decimal = Decimal(0)
    reply_reports: list[tuple[str, int]] = field(default_factory=list[tuple[str, int]])

    def lines(self) -> list[str]:
        def pct(value: float | None) -> str:
            return "-" if value is None else f"{value:.0%}"

        out = [f"Sakha KPIs at {self.at:%Y-%m-%d %H:%M} UTC", "", "Weekly Ritual Users"]
        out += [f"  week of {week}: {users}" for week, users in self.weekly_ritual_users]
        out += ["", "Activation and retention of activated users"]
        out += [
            f"  {r.cohort:<8} signups {r.signups:>4}  activated {r.activated:>4}  "
            f"D1 {pct(r.d1):>4}  D7 {pct(r.d7):>4}  D30 {pct(r.d30):>4}"
            for r in self.retention
        ]
        out += ["", "Nudges, last 30 days"]
        out += [
            f"  {n.kind:<16} sent {n.sent:>5}  muted {n.muted:.0%}  snoozed {n.snoozed:.0%}"
            for n in self.nudges
        ] or ["  none sent"]
        out += [
            "",
            f"Rituals per week per user doing rituals: {self.rituals_per_ritual_user_week:.1f}",
            f"Memory corrections per weekly active user: {self.corrections_per_weekly_user:.2f}",
            f"Monthly active users: {self.monthly_active}",
            f"COGS per active user, last 30 days: ${self.cogs_per_active_user_usd:.4f}",
        ]
        out += ["", "Reply reports by reason"]
        out += [f"  {reason}: {count}" for reason, count in self.reply_reports] or ["  none"]
        return out


def reporting_engine(settings: Settings) -> AsyncEngine:
    """Connections that run as the reporting role (the login must be allowed to assume it)."""
    return create_async_engine(
        settings.database_url, connect_args={"options": f"-c role={REPORTING_ROLE}"}
    )


async def _rows(db: AsyncConnection, sql: str, **params: Any) -> list[Any]:
    return list(await db.execute(text(sql), params))


async def report(engine: AsyncEngine, weeks: int = 8, now: datetime | None = None) -> Report:
    now = now or datetime.now(UTC)
    out = Report(now)
    async with engine.connect() as db:
        out.weekly_ritual_users = [
            (str(week), int(users))
            for week, users in await _rows(
                db,
                """
                SELECT week, count(*) FROM (
                  SELECT user_id, date_trunc('week', local_day)::date AS week
                  FROM rituals WHERE completed_at IS NOT NULL
                    AND local_day >= (:now)::date - (:weeks * 7)
                  GROUP BY 1, 2 HAVING count(*) >= 3) AS w
                GROUP BY week ORDER BY week
                """,
                now=now,
                weeks=weeks,
            )
        ]
        cohorts = await _rows(
            db,
            f"""
            WITH activity AS ({_ACTIVITY}),
            people AS (
              SELECT u.id, u.created_at, {_COHORT} AS cohort,
                EXISTS (SELECT 1 FROM rituals r WHERE r.user_id = u.id AND r.kind = 'morning'
                        AND r.created_at <= u.created_at + interval '24 hours')
                AND (SELECT count(*) FROM rituals r WHERE r.user_id = u.id
                       AND r.kind = 'evening' AND r.completed_at IS NOT NULL
                       AND r.completed_at < u.created_at + interval '3 days') >= 2 AS activated
              FROM users u LEFT JOIN user_settings s ON s.user_id = u.id)
            SELECT p.cohort, count(*), count(*) FILTER (WHERE p.activated),
              {", ".join(_retained(n) for n in (1, 7, 30))}
            FROM people p GROUP BY p.cohort ORDER BY p.cohort
            """,
            now=now,
        )
        out.retention = [
            Retention(
                c, int(n), int(a), *(_share(r, e) for r, e in ((r1, e1), (r7, e7), (r30, e30)))
            )
            for c, n, a, r1, e1, r7, e7, r30, e30 in cohorts
        ]
        out.nudges = [
            NudgeHealth(kind, int(sent), float(muted), float(snoozed))
            for kind, sent, muted, snoozed in await _rows(
                db,
                """
                SELECT kind, count(*),
                  avg((outcome = 'muted')::int), avg((outcome = 'snoozed')::int)
                FROM nudges WHERE sent_at > (:now) - interval '30 days'
                GROUP BY kind ORDER BY kind
                """,
                now=now,
            )
        ]
        ((corrections, weekly),) = await _rows(
            db,
            f"""
            SELECT
              (SELECT count(*) FROM fact_versions WHERE actor = 'user' AND change = 'supersede'
                 AND created_at > (:now) - interval '7 days'),
              (SELECT count(DISTINCT user_id) FROM ({_ACTIVITY}) a
                 WHERE a.day > (:now)::date - 7)
            """,
            now=now,
        )
        out.corrections_per_weekly_user = corrections / weekly if weekly else 0.0
        ((done, doers),) = await _rows(
            db,
            """
            SELECT count(*), count(DISTINCT user_id) FROM rituals
            WHERE completed_at > (:now) - interval '7 days' AND completed_at <= (:now)
            """,
            now=now,
        )
        out.rituals_per_ritual_user_week = done / doers if doers else 0.0
        ((spend, monthly),) = await _rows(
            db,
            f"""
            SELECT
              (SELECT coalesce(sum(cost_usd), 0) FROM model_calls
                 WHERE at > (:now) - interval '30 days'),
              (SELECT count(DISTINCT user_id) FROM ({_ACTIVITY}) a
                 WHERE a.day > (:now)::date - 30)
            """,
            now=now,
        )
        out.monthly_active = int(monthly)
        out.cogs_per_active_user_usd = Decimal(spend) / monthly if monthly else Decimal(0)
        out.reply_reports = [
            (reason, int(count))
            for reason, count in await _rows(
                db,
                "SELECT reason, count(*) FROM reply_reports GROUP BY reason ORDER BY reason",
            )
        ]
    return out


def _retained(day: int) -> str:
    """Two columns: activated users retained on `day`, and those old enough to count."""
    old_enough = f"p.activated AND p.created_at <= (:now) - interval '{day} days'"
    active = (
        "EXISTS (SELECT 1 FROM activity a WHERE a.user_id = p.id AND "
        f"a.day = (p.created_at AT TIME ZONE 'UTC')::date + {day})"
    )
    return (
        f"count(*) FILTER (WHERE {old_enough} AND {active}), count(*) FILTER (WHERE {old_enough})"
    )


def _share(retained: int, eligible: int) -> float | None:
    return retained / eligible if eligible else None


async def _main(weeks: int) -> None:
    engine = reporting_engine(Settings())
    try:
        print("\n".join((await report(engine, weeks)).lines()))
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_core.kpi")
    parser.add_argument("--weeks", type=int, default=8, help="weeks of Weekly Ritual Users")
    asyncio.run(_main(parser.parse_args().weeks))


if __name__ == "__main__":
    main()
