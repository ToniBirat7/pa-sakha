"""What the person said on a past day, read back from their own captures (ADR 0033).

A finished event leaves no fact and no item ("Back home from Janakpur", "Went to the gym this
morning"), so the words themselves are the only record. They stay sealed in Postgres (ADR
0021): this decrypts the events of the span it is asked for and matches in the process. Only
the person's own words come back: nothing a connector, a document or someone else sent, nothing
the crisis path or a minor's signal stopped, and nothing that reads as health or personal money,
which reaches Sakha only through the facts made from it. A deleted capture is a deleted row.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from pa_sakha_core.crypto import field_aad, key_version_of, open_sealed
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Event, Extraction
from pa_sakha_core.dump.extract import planted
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
    """Not health or money, not the crisis path, and no quoted words aimed at Sakha: the dump
    gate lets a pasted instruction through as the person's own words, and this must not."""
    return not (
        is_sensitive(text)
        or is_crisis(text)
        or is_minor_signal(text)
        or (QUOTES.search(text) is not None and bool(planted(text)))
    )


# `planted` looks at quoted words only; most captures have none.
QUOTES = re.compile(r"[\"'\u201c\u2018]")
_PARTS = re.compile(r"(?<=[.!?\u0964])\s+|\n+")


def _window(text: str, asked: set[str]) -> str:
    """At most CUT characters of `text`: the whole of it if short, else the sentences that name
    the most of `asked`, else its start. A week of lines is long, and its first lines are
    rarely the ones that were asked for."""
    if len(text) <= CUT:
        return text
    parts = [p for p in _PARTS.split(text) if p]
    chosen = sorted(
        (p for p in parts if asked & set(tokens(p))),
        key=lambda p: -len(asked & set(tokens(p))),
    ) if asked else []  # fmt: skip
    said = ""
    for part in chosen or parts:
        if said and len(said) + 1 + len(part) > CUT:
            break
        said = f"{said} {part}".strip()
    return said if len(said) <= CUT else said[: CUT - 3].rstrip() + "..."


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
    of `words` (all of them when none are given): SHOWN of them, cut, and how many matched."""
    zone = ZoneInfo(timezone)
    # The model types the dates: keep both inside what a day-after and a year-before can reach.
    until = min(max(until, date.min + timedelta(days=MAX_SPAN)), date.max - timedelta(days=1))
    since = max(since, until - timedelta(days=MAX_SPAN - 1))
    start = datetime.combine(since, time.min, zone)
    end = datetime.combine(until + timedelta(days=1), time.min, zone)
    if end <= start:
        return Found([], 0)
    asked = set(tokens(words))
    if words.strip() and not asked:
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
    # A stem of plain letters is the start of every word that has it, so a capture without it
    # in its lowered text needs no tokenizing (a third of the time at 4,000 captures).
    cheap = bool(asked) and all(w.isascii() and w.isalpha() for w in asked)
    keys: dict[int, bytes] = {}
    matches: list[tuple[int, int, date, str]] = []  # overlap, order, day, text
    for event_id, occurred_at, sealed in rows:
        version = key_version_of(sealed)
        if version not in keys:
            keys[version] = await keyring.get(db, user_id, version)
        aad = field_aad(user_id, "events", "content", event_id)
        text = open_sealed(keys[version], sealed, aad=aad).decode()
        if cheap and not any(w in text.casefold() for w in asked):
            continue
        # Cheapest test first: the safety patterns cost four searches a capture.
        overlap = len(asked & set(tokens(text))) if asked else 0
        if (asked and not overlap) or not _theirs(text):
            continue
        matches.append((overlap, len(matches), occurred_at.astimezone(zone).date(), text))
    # Of several words, the captures naming most of them are shown, then the newest ("when did I
    # last"; the count and a narrower span reach the rest); still shown oldest first.
    best = sorted(matches, key=lambda m: (-m[0], -m[1]))[:SHOWN]
    shown = [
        Capture(day, _window(text, asked)) for _, _, day, text in sorted(best, key=lambda m: m[1])
    ]
    return Found(shown, len(matches))
