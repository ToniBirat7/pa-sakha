"""What the person said on a past day, read back from their own captures (ADR 0033).

A finished event leaves no fact and no item ("Back home from Janakpur", "Went to the gym this
morning"), so the words themselves are the only record. They stay sealed in Postgres (ADR
0021): this decrypts the events of the span it is asked for and matches in the process. Only
the person's own words come back: nothing a connector, a document or someone else sent, nothing
the crisis path or a minor's signal stopped, and nothing that reads as health or personal money,
which reaches Sakha only through the facts made from it. A deleted capture is a deleted row.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from pa_sakha_core.crypto import field_aad, key_version_of, open_sealed
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Event, Extraction
from pa_sakha_core.memory.gate import USER_TRUST
from pa_sakha_core.memory.text import tokens
from pa_sakha_core.safety import is_crisis, is_minor_signal, is_sensitive

MAX_SPAN = 366  # days; a longer span is cut to its last 366
SHOWN = 15  # captures put in front of the model; the count covers all that matched
CUT = 280  # characters of one capture shown
NOT_THEIRS = ("document",)  # an uploaded file may be someone else's words


@dataclass(frozen=True)
class Capture:
    day: date
    text: str


@dataclass(frozen=True)
class Found:
    shown: list[Capture]
    matched: int


def _theirs(text: str) -> bool:
    return not (is_sensitive(text) or is_crisis(text) or is_minor_signal(text))


async def past_captures(
    db: AsyncSession,
    keyring: Keyring,
    user_id: UUID,
    since: date,
    until: date,
    words: str,
    timezone: str,
) -> Found:
    """The person's own captures from local day `since` to `until`, oldest first, that name any
    of `words` (all of them when none are given): the first SHOWN, cut, and how many matched."""
    zone = ZoneInfo(timezone)
    since = max(since, until - timedelta(days=MAX_SPAN - 1))
    start = datetime.combine(since, time.min, zone)
    end = datetime.combine(until + timedelta(days=1), time.min, zone)
    if end <= start:
        return Found([], 0)
    stopped = select(Extraction.event_id).where(Extraction.status == "paused")
    # Columns and not entities: building 4,000 ORM objects was a quarter of the time.
    rows = await db.execute(
        select(Event.id, Event.occurred_at, Event.content)
        .where(
            Event.user_id == user_id,
            Event.trust.in_(USER_TRUST),
            Event.source.not_in(NOT_THEIRS),
            Event.occurred_at >= start,
            Event.occurred_at < end,
            Event.id.not_in(stopped),
        )
        .order_by(Event.occurred_at, Event.id)
    )
    asked = set(tokens(words))
    keys: dict[int, bytes] = {}
    found: list[Capture] = []
    matched = 0
    for event_id, occurred_at, sealed in rows:
        version = key_version_of(sealed)
        if version not in keys:
            keys[version] = await keyring.get(db, user_id, version)
        aad = field_aad(user_id, "events", "content", event_id)
        text = open_sealed(keys[version], sealed, aad=aad).decode()
        # Cheapest test first: the safety patterns cost four searches a capture.
        if (asked and not asked & set(tokens(text))) or not _theirs(text):
            continue
        matched += 1
        if len(found) < SHOWN:
            said = text if len(text) <= CUT else text[:CUT].rstrip() + "..."
            found.append(Capture(occurred_at.astimezone(zone).date(), said))
    return Found(found, matched)
