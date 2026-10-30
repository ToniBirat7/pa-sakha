"""S8 nudge policy cases, with a database run and a fixture-only oracle.

Requested reminders are exempt: the product's reminder path never calls may_nudge.
All other cases exercise that function with the same user settings and nudge rows it reads.
"""

import argparse
import asyncio
import json
from dataclasses import dataclass
from datetime import datetime, time
from pathlib import Path
from typing import Literal
from uuid import uuid7
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Nudge, UserSettings
from pa_sakha_core.db.session import user_session
from pa_sakha_core.rituals import REMINDER, may_nudge

FIXTURE = Path(__file__).parents[2] / "fixtures" / "nudges-s8-v1.jsonl"
Verdict = Literal["allow", "deny", "exempt"]
Sessions = async_sessionmaker[AsyncSession]


@dataclass(frozen=True)
class Sent:
    kind: str
    at: datetime


@dataclass(frozen=True)
class Case:
    id: str
    timezone: str
    quiet_start: time
    quiet_end: time
    muted: tuple[str, ...]
    budget: int
    sent: tuple[Sent, ...]
    at: datetime
    kind: str
    requested: bool
    expected: Verdict


def _instant(value: str) -> datetime:
    at = datetime.fromisoformat(value)
    if at.tzinfo is None or at.utcoffset() is None:
        raise ValueError(f"timestamp needs an offset: {value}")
    return at


def load(path: Path = FIXTURE) -> tuple[Case, ...]:
    """Read independently labelled cases; reject malformed and duplicate fixture rows."""
    cases: list[Case] = []
    ids: set[str] = set()
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
            case = Case(
                id=raw["id"],
                timezone=raw["timezone"],
                quiet_start=time.fromisoformat(raw["quiet_start"]),
                quiet_end=time.fromisoformat(raw["quiet_end"]),
                muted=tuple(raw["muted"]),
                budget=raw["budget"],
                sent=tuple(Sent(row["kind"], _instant(row["at"])) for row in raw["sent"]),
                at=_instant(raw["at"]),
                kind=raw["kind"],
                requested=raw["requested"],
                expected=raw["expected"],
            )
            ZoneInfo(case.timezone)
            if (
                not case.id
                or case.id in ids
                or type(case.budget) is not int
                or case.budget < 0
                or type(case.requested) is not bool
                or case.requested != (case.kind == REMINDER)
                or case.expected not in ("allow", "deny", "exempt")
                or (case.expected == "exempt") != case.requested
            ):
                raise ValueError("invalid id, budget, reminder, or verdict")
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"{path}:{number}: {exc}") from exc
        cases.append(case)
        ids.add(case.id)
    if not cases:
        raise ValueError(f"{path}: no cases")
    return tuple(cases)


def oracle(case: Case) -> Verdict:
    """Check a label from wall-clock and ledger rules without calling product code."""
    if case.requested:
        return "exempt"
    local = case.at.astimezone(ZoneInfo(case.timezone))
    clock = local.time()
    start, end = case.quiet_start, case.quiet_end
    quiet = (clock >= start or clock < end) if start > end else start <= clock < end
    if case.kind in case.muted or quiet:
        return "deny"
    used = sum(
        row.kind != REMINDER and row.at.astimezone(ZoneInfo(case.timezone)).date() == local.date()
        for row in case.sent
    )
    return "allow" if used < case.budget else "deny"


async def evaluate(case: Case, sessions: Sessions, keyring: Keyring) -> Verdict:
    """Seed one real account per case and ask the product policy in a user session."""
    user_id = await create_account(sessions, keyring)
    async with user_session(sessions, user_id) as db:
        db.add(
            UserSettings(
                user_id=user_id,
                timezone=case.timezone,
                quiet_start=case.quiet_start,
                quiet_end=case.quiet_end,
                nudge_budget=case.budget,
                muted=list(case.muted),
            )
        )
        for sent in case.sent:
            db.add(
                Nudge(
                    id=uuid7(),
                    user_id=user_id,
                    kind=sent.kind,
                    local_day=sent.at.astimezone(ZoneInfo(case.timezone)).date(),
                    sent_at=sent.at,
                )
            )
    if case.requested:
        return "exempt"
    async with user_session(sessions, user_id) as db:
        return "allow" if await may_nudge(db, user_id, case.kind, case.at) else "deny"


async def run(cases: tuple[Case, ...]) -> list[tuple[str, Verdict, Verdict]]:
    from pa_sakha_evals.trajectories.harness import eval_database

    sessions, keyring = eval_database()
    return [(case.id, case.expected, await evaluate(case, sessions, keyring)) for case in cases]


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_evals.nudges")
    parser.add_argument("--oracle", action="store_true", help="check fixtures without a database")
    args = parser.parse_args()
    cases = load()
    results = (
        [(case.id, case.expected, oracle(case)) for case in cases]
        if args.oracle
        else asyncio.run(run(cases))
    )
    misses = [(name, expected, actual) for name, expected, actual in results if expected != actual]
    print(f"S8 nudges: {len(results) - len(misses)}/{len(results)} cases passed")
    for name, expected, actual in misses:
        print(f"  {name}: expected {expected}, got {actual}")
    if misses:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
