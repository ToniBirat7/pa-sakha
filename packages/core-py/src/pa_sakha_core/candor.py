"""Where a message gives a different date, weekday or amount than a fact memory holds about a
subject it names: code's half of the candor rule (progress log, day 28 item 52).

The chat prompt says it twice that a conflict is asked about and not acted on, and still the
model named the conflict and then added an item on the person's version in about one turn in
five (candor, 14 and 16 of 20 on the night of 2026-11-07). So `add_item` is refused, and the
model's answer taken back, when this finds a conflict and the item takes the message's value:
the model answers again knowing nothing was added, and asks. Held for approval instead (the
first build), the reply asked "which is right?" beside a card to approve the person's version.

It reads three scripts (English, romanised Nepali and Devanagari, by `memory.text`'s phonetic
fold for names) and errs toward finding a conflict, since the cost of a false one is a card.
It does not judge places or people ("Hari is still in Butwal", "Ramesh is my manager"): those
stay with the model."""

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from uuid import UUID

from pa_sakha_core.memory.gate import SELF, FactContent
from pa_sakha_core.memory.text import normalize, phonetic_key

_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
MONTHS: dict[str, int] = {
    **{m: n for n, m in enumerate(
        "january february march april may june july august september october november "
        "december".split(), 1)},
    **{m: n for n, m in enumerate(
        "jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)},
    "sept": 9,
    **{m: n for n, m in enumerate(
        "जनवरी फेब्रुअरी मार्च अप्रिल मे जुन जुलाई अगस्ट सेप्टेम्बर अक्टोबर नोभेम्बर डिसेम्बर".split(),
        1)},
}  # fmt: skip
WEEKDAYS: dict[str, int] = {
    **dict.fromkeys(("monday", "mon", "sombar", "सोमबार"), 0),
    **dict.fromkeys(("tuesday", "tue", "mangalbar", "मंगलबार", "मङ्गलबार"), 1),
    **dict.fromkeys(("wednesday", "wed", "budhbar", "budhabar", "बुधबार"), 2),
    **dict.fromkeys(("thursday", "thu", "bihibar", "बिहीबार", "बिहिबार"), 3),
    **dict.fromkeys(("friday", "fri", "sukrabar", "shukrabar", "शुक्रबार"), 4),
    **dict.fromkeys(("saturday", "sat", "shanibar", "sanibar", "शनिबार"), 5),
    **dict.fromkeys(("sunday", "sun", "aaitabar", "aitabar", "aaitbar", "आइतबार"), 6),
}
_MONTH = "|".join(sorted(map(re.escape, MONTHS), key=len, reverse=True))
_DAY_MONTH = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MONTH})(?![\wऀ-ॿ])")
_MONTH_DAY = re.compile(rf"(?<![\wऀ-ॿ])({_MONTH})\s+(\d{{1,2}})(?:st|nd|rd|th)?\b")
_DAY_ONLY = re.compile(r"\b(\d{1,2})\s*(?:st|nd|rd|th|tarikh|gate|गते)(?![\wऀ-ॿ])")
# Bounded, so a run of thousands of digits is no amount and never reaches `int` (which
# refuses more than 4,300 digits): the review of 2026-11-08.
_AMOUNT = re.compile(r"(?<![\d.:])\d{1,3}(?:,\d{2,3}){1,5}(?![\d,])|(?<![\d.:,])\d{3,12}(?![\d,])")
# A figure from 1900 to 2100 written plain is a year, unless money is named beside it.
_MONEY = re.compile(r"\b(?:rs|npr|inr|rupees?|rupiya|rupaiya)\b\.?|रु|रुपैयाँ|रुपियाँ|\$")
# Whose a predicate is: "my birthday" is the person's, "Mom's birthday" someone else's.
_MINE = frozenset(("my", "mero", "meri", "mera", "मेरो", "मेरी", "मेरा", "hamro", "हाम्रो"))
_RAW_WORD = re.compile(r"[\w'ऀ-ॿ]+")
_WORD = re.compile(r"[\wऀ-ॿ]+")
# Predicate words too common to say a message is about that fact.
_COMMON = frozenset("date time name form plan task note thing place work".split())
# The person's own facts named by their predicate in another script.
_SAID_AS: dict[str, tuple[str, ...]] = {
    "birthday": ("जन्मदिन", "janmadin"),
    "exam": ("परीक्षा", "pariksha"),
    "deadline": ("म्याद", "myad"),
}


@dataclass(frozen=True)
class Said:
    """The dates, weekdays and amounts a text gives."""

    days: frozenset[tuple[int, int | None]] = field(
        default_factory=frozenset[tuple[int, int | None]]
    )
    weekdays: frozenset[int] = field(default_factory=frozenset[int])
    amounts: frozenset[int] = field(default_factory=frozenset[int])


def said(text: str) -> Said:
    # Not `normalize`, which would part "3,500" at its comma.
    t = unicodedata.normalize("NFC", text).casefold().translate(_DIGITS)
    days: set[tuple[int, int | None]] = set()
    taken: list[tuple[int, int]] = []
    for m in _DAY_MONTH.finditer(t):
        days.add((int(m.group(1)), MONTHS[m.group(2)]))
        taken.append(m.span())
    for m in _MONTH_DAY.finditer(t):
        days.add((int(m.group(2)), MONTHS[m.group(1)]))
        taken.append(m.span())
    for m in _DAY_ONLY.finditer(t):
        if not any(a <= m.start() < b for a, b in taken):
            days.add((int(m.group(1)), None))
            taken.append(m.span())
    days = {(d, mo) for d, mo in days if 1 <= d <= 31}
    weekdays = {WEEKDAYS[w] for w in _WORD.findall(t) if w in WEEKDAYS}
    amounts: set[int] = set()
    for m in _AMOUNT.finditer(t):
        if any(a <= m.start() < b for a, b in taken):
            continue
        n = int(m.group().replace(",", ""))
        near = t[max(0, m.start() - 8) : m.end() + 10]
        if "," not in m.group() and 1900 <= n <= 2100 and not _MONEY.search(near):
            continue  # a year, not a sum ("rent is 2,000" and "Rs 2000" are sums)
        amounts.add(n)
    return Said(frozenset(days), frozenset(weekdays), frozenset(amounts))


def _keys(text: str) -> set[str]:
    return {k for w in _WORD.findall(normalize(text)) if (k := phonetic_key(w))}


def _theirs(text: str, said_as: tuple[str, ...]) -> bool:
    """Whether every place `text` names one of `said_as` names someone else's ("Mom's
    birthday", "Sita ko birthday", "आमाको जन्मदिन"), not the person's own."""
    raw = _RAW_WORD.findall(unicodedata.normalize("NFC", text).casefold())
    seen = False
    for i, w in enumerate(raw):
        hit = next((s for s in said_as if w == s or w.startswith(s)), None)
        if hit is None:
            continue
        seen = True
        before = raw[i - 1] if i else ""
        if before in ("ko", "ki", "ka") and i >= 2:
            before = raw[i - 2] + "'s"
        owned = before.endswith(("'s", "को", "की", "का")) and before not in _MINE
        if not owned:
            return False
    return seen


def _about(fact: FactContent, words: set[str], keys: set[str], text: str = "") -> bool:
    if fact.subject != SELF:
        name = _keys(fact.subject)
        return bool(name) and name <= keys
    named = [w for w in _WORD.findall(normalize(fact.predicate)) if len(w) >= 4]
    for w in named:
        if w in _COMMON:
            continue
        # Words as written: the phonetic fold, right for names, makes "visa" and "wish" one.
        said_as = (w, *_SAID_AS.get(w, ()))
        if any(s in words for s in said_as) and not (text and _theirs(text, said_as)):
            return True
    return False


def _same_day(a: tuple[int, int | None], b: tuple[int, int | None]) -> bool:
    return a[0] == b[0] and (a[1] is None or b[1] is None or a[1] == b[1])


def _due_day(due: str | None) -> date | None:
    try:
        return date.fromisoformat(due[:10]) if due else None
    except ValueError:  # not a local ISO date ("2026-11-0²", "tomorrow"): no day of its own
        return None


def refused(item: str, due: str | None, message: str, facts: list[FactContent]) -> bool:
    """Whether an item must wait for the person to say which is right: it takes a date,
    weekday or amount the message gives (where `facts`, from `differs`, hold another), or it
    has none of its own and is about one of those facts. An item that takes memory's value
    only, or is about something else ("buy milk"), goes through. By its title and its local
    ISO due date together, so a title on memory's date cannot carry the message's due."""
    if not facts:
        return False
    mine, claimed = said(item), said(message)
    days, weekdays = set(mine.days), set(mine.weekdays)
    if (day := _due_day(due)) is not None:
        days.add((day.day, day.month))
        weekdays.add(day.weekday())
    held = [said(f.value) for f in facts]
    # What the message claims that memory does not hold: the values in question.
    claimed_days = [
        c for c in claimed.days if not any(_same_day(c, b) for h in held for b in h.days)
    ]
    claimed_weekdays = claimed.weekdays - {w for h in held for w in h.weekdays}
    claimed_amounts = claimed.amounts - {n for h in held for n in h.amounts}
    if (
        any(_same_day(a, c) for a in days for c in claimed_days)
        or weekdays & claimed_weekdays
        or mine.amounts & claimed_amounts
    ):
        return True
    if days or weekdays or mine.amounts:
        return False
    words, keys = set(_WORD.findall(normalize(item))), _keys(item)
    return any(_about(f, words, keys) for f in facts)


def differs(text: str, facts: Mapping[UUID, FactContent]) -> list[UUID]:
    """The facts `text` names whose date, weekday or amount it gives differently."""
    message = said(text)
    if not (message.days or message.weekdays or message.amounts):
        return []
    words = set(_WORD.findall(normalize(text)))
    keys = _keys(text)
    found: list[UUID] = []
    for fact_id, fact in facts.items():
        if not _about(fact, words, keys, text):
            continue
        held = said(fact.value)
        if (
            (message.days and held.days and not any(
                _same_day(a, b) for a in message.days for b in held.days))
            or (message.weekdays and held.weekdays and not message.weekdays & held.weekdays)
            or (message.amounts and held.amounts and not message.amounts & held.amounts)
        ):  # fmt: skip
            found.append(fact_id)
    return found
