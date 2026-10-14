"""What happened on the person's past days, read back from their episodes (ADR 0034, A-72).

An episode is a line of the person's own words with the day it happened, who was there and
what they said they felt. This reads a span of days for a chat turn. A highly sensitive
episode never comes back (health, money: the same rule `past_captures` keeps, A-70), nor one
whose words read as a crisis or a minor's signal. Episodes stay sealed in Postgres (ADR
0021): the span is decrypted and matched in the process.
"""

import re
from dataclasses import dataclass
from datetime import date, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Episode
from pa_sakha_core.dump.extract import EpisodeContent
from pa_sakha_core.memory.store import Sealer
from pa_sakha_core.memory.text import tokens
from pa_sakha_core.safety import is_crisis, is_minor_signal, is_sensitive, normalize

MAX_SPAN = 366  # days; a longer span is cut to its last 366
SHOWN = 20  # episodes put in front of the model; the count covers all that matched
# Belief and conversion, never an outing: "went to Pashupati with mum" is shown, "converted
# the file to PDF" and "plan ma pariwartan" (a change of plan) are not faith.
_FAITH = re.compile(
    r"\b(?:religion|religious|faith|baptiz(?:ed|ing)|dharma(?:ma)?|dharmantaran|aastha)\b"
    r"|\bconver(?:t|ted|ting|sion) (?:to|into) (?:islam|christianity|hinduism|buddhism|"
    r"sikhism|judaism|another religion|a new religion)\b|\bbecame a (?:christian|muslim|"
    r"buddhist|hindu|sikh)\b"
    r"|(?:धर्मान्तरण|धर्ममा|धर्म\s|आस्था|धर्म परिवर्तन)"
)


@dataclass(frozen=True)
class Day:
    day: date
    quote: str
    people: tuple[str, ...]
    places: tuple[str, ...]
    feeling: str | None


@dataclass(frozen=True)
class Found:
    shown: list[Day]
    matched: int


def _said(kept: EpisodeContent) -> str:
    return " ".join([kept.quote, *kept.people, *kept.places, kept.feeling or ""])


def may_be_shown(kept: EpisodeContent) -> bool:
    """Whether an episode may be read back in a turn or compiled into a page. The stored mark,
    and the words read again: a pattern added after the episode was kept still holds it back."""
    said = _said(kept)
    return not (
        kept.sensitivity == "high"
        or is_sensitive(said)
        or _FAITH.search(normalize(said)) is not None
        or is_crisis(said)
        or is_minor_signal(said)
    )


async def past_days(
    db: AsyncSession, keyring: Keyring, user_id: UUID, since: date, until: date, words: str = ""
) -> Found:
    """The person's episodes from day `since` to `until`, oldest first, that name any of
    `words` (all of them when none are given): SHOWN of them and how many matched."""
    # The model types the dates: keep the span inside a year.
    until = max(until, date.min + timedelta(days=MAX_SPAN))
    since = max(since, until - timedelta(days=MAX_SPAN - 1))
    if until < since:
        return Found([], 0)
    rows = await db.scalars(
        select(Episode)
        .where(Episode.user_id == user_id, Episode.day >= since, Episode.day <= until)
        .order_by(Episode.day, Episode.id)
    )
    sealer = Sealer(db, keyring, user_id)
    asked = set(tokens(words))
    matches: list[tuple[int, int, Day]] = []  # overlap, order, episode
    for row in rows:
        kept = await sealer.open(EpisodeContent, "episodes", row.id, row.content)
        overlap = len(asked & set(tokens(_said(kept)))) if asked else 0
        if (asked and not overlap) or not may_be_shown(kept):
            continue
        day = Day(row.day, kept.quote, tuple(kept.people), tuple(kept.places), kept.feeling)
        matches.append((overlap, len(matches), day))
    # Of several words, the episodes naming most of them are shown, then the newest; still
    # shown oldest first.
    best = sorted(matches, key=lambda m: (-m[0], -m[1]))[:SHOWN]
    return Found([day for _, _, day in sorted(best, key=lambda m: m[1])], len(matches))
