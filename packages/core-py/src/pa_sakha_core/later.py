"""Putting off a card in the inbox with "Not now" (C1, A-60).

A card put off once comes back at the next ritual: a fact at the next evening, where facts are
confirmed, a question or an action at the next morning or evening. Put off again, it waits for
the weekly review, and so on each time after. A question put off still counts toward the
questions open at once (A-63): putting it off leaves it open, so it never makes room for
another.
"""

from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from pa_sakha_core.db.models import CardKind, Deferral, UserSettings

OFFERED_AT_MOST = 2  # the card's first showing and its return after one "Not now"

# What a person who never set their times gets (the defaults of user_settings).
MORNING, EVENING, WEEKLY_DAY = time(7, 30), time(21, 0), 6


def comes_back(
    kind: CardKind, times: int, now: datetime, settings: UserSettings | None
) -> datetime:
    """When a card put off for the `times`-th time returns to the inbox."""
    zone = ZoneInfo(settings.timezone if settings else "UTC")
    morning = settings.morning_at if settings else MORNING
    evening = settings.evening_at if settings else EVENING
    weekly_day = settings.weekly_day if settings else WEEKLY_DAY
    local = now.astimezone(zone)

    def at(day: date, when: time) -> datetime:
        return datetime.combine(day, when, zone)

    days = [local.date() + timedelta(days=n) for n in range(8)]
    if times >= OFFERED_AT_MOST:
        slots = [at(d, evening) for d in days if d.weekday() == weekly_day]
    elif kind == "fact":
        slots = [at(d, evening) for d in days]
    else:
        slots = sorted(at(d, t) for d in days for t in (morning, evening))
    return next(s for s in slots if s > local).astimezone(UTC)


async def put_off(
    db: AsyncSession, user_id: UUID, kind: CardKind, card_id: UUID, now: datetime
) -> datetime:
    """Put a card off; returns when it comes back."""
    earlier = await db.get(Deferral, (user_id, kind, card_id))
    times = (earlier.times if earlier else 0) + 1
    until = comes_back(kind, times, now, await db.get(UserSettings, user_id))
    await db.execute(
        pg_insert(Deferral)
        .values(user_id=user_id, kind=kind, card_id=card_id, times=times, until=until)
        .on_conflict_do_update(
            index_elements=[Deferral.user_id, Deferral.kind, Deferral.card_id],
            set_={"times": times, "until": until},
        )
    )
    return until


async def put_off_now(db: AsyncSession, now: datetime) -> set[tuple[str, UUID]]:
    """The cards of the session's user that are put off at this moment, by kind and id."""
    rows = await db.execute(select(Deferral.kind, Deferral.card_id).where(Deferral.until > now))
    return {(kind, card_id) for kind, card_id in rows.tuples()}
