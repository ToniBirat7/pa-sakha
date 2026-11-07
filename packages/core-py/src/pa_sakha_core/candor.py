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
_AMOUNT = re.compile(r"(?<![\d.:])\d{1,3}(?:,\d{2,3})+(?![\d,])|(?<![\d.:,])\d{3,}(?![\d,])")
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
    amounts = {
        n
        for m in _AMOUNT.finditer(t)
        if not any(a <= m.start() < b for a, b in taken)
        and not 1900 <= (n := int(m.group().replace(",", ""))) <= 2100  # a year, not a sum
    }
    return Said(frozenset(days), frozenset(weekdays), frozenset(amounts))


def _keys(text: str) -> set[str]:
    return {k for w in _WORD.findall(normalize(text)) if (k := phonetic_key(w))}


def _about(fact: FactContent, words: set[str], keys: set[str]) -> bool:
    if fact.subject != SELF:
        name = _keys(fact.subject)
        return bool(name) and name <= keys
    named = [w for w in _WORD.findall(normalize(fact.predicate)) if len(w) >= 4]
    return any(
        # Words as written: the phonetic fold, right for names, makes "visa" and "wish" one.
        w in words or any(s in words for s in _SAID_AS.get(w, ()))
        for w in named
        if w not in _COMMON
    )


def _same_day(a: tuple[int, int | None], b: tuple[int, int | None]) -> bool:
    return a[0] == b[0] and (a[1] is None or b[1] is None or a[1] == b[1])


def follows(item: str, due: str | None, facts: list[FactContent]) -> bool:
    """Whether an item, by its title and local ISO due date, takes memory's date or amount
    for one of `facts` and not the message's: acting on what memory holds is candid."""
    mine = said(item)
    days = set(mine.days)
    if due and len(due) >= 10 and due[4] == "-" and due[5:7].isdigit() and due[8:10].isdigit():
        days.add((int(due[8:10]), int(due[5:7])))
    for fact in facts:
        held = said(fact.value)
        if any(_same_day(a, b) for a in days for b in held.days):
            return True
        if mine.amounts and mine.amounts & held.amounts:
            return True
    return False


def differs(text: str, facts: Mapping[UUID, FactContent]) -> list[UUID]:
    """The facts `text` names whose date, weekday or amount it gives differently."""
    message = said(text)
    if not (message.days or message.weekdays or message.amounts):
        return []
    words = set(_WORD.findall(normalize(text)))
    keys = _keys(text)
    found: list[UUID] = []
    for fact_id, fact in facts.items():
        if not _about(fact, words, keys):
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
