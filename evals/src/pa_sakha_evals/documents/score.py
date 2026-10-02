"""Scoring for the documents suite (S16, report 26 section 6.4): by code only.

A case's gold is the values its template drew, so nothing is labelled by hand. A reader
returns a field as text, in whatever form the page had it; each field type has its own way of
being the same: an amount as a number, a date as a day (Bikram Sambat or Gregorian), a time
as a minute, an id as its characters, a name as one of its accepted spellings.
"""

import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Literal

from pa_sakha_evals.membench.bs import MONTHS_DEVA, MONTHS_LATIN, from_bs

FieldType = Literal["amount", "date", "time", "id", "name", "text"]
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
# A year at or past this is Bikram Sambat, which runs about 57 years ahead: no page in the
# suite is dated before 2013 or after 2069 in the Gregorian calendar.
_BS_FROM = 2070
_ENGLISH_MONTHS = (
    "january february march april may june july august september october november december"
).split()


# A word of either script: `\w` leaves out Devanagari vowel signs, which would cut "असोज" in two.
_WORD = re.compile(r"\d+|[ऀ-ॿ]+|[a-z]+(?:\.[a-z]+)?")


def fold(text: str) -> str:
    """NFC, lower case, Devanagari digits as Latin ones."""
    return unicodedata.normalize("NFC", text).casefold().translate(_DIGITS)


def amount(text: str) -> Decimal | None:
    """The number in "Rs. 2,340.50", "रु २,३४०।५०", "NPR 2340/-"; None when there is none or
    more than one."""
    folded = fold(text).replace("।", ".")
    found = re.findall(r"\d[\d,]*(?:\.\d+)?", folded)
    if len(found) != 1:
        return None
    try:
        return Decimal(found[0].replace(",", ""))
    except InvalidOperation:
        return None


# Spellings readers write that the benchmark's own month lists do not have.
_ALSO = {7: {"कातिक"}}


def _month(word: str) -> tuple[int, bool] | None:
    """A month's number and whether the name is Bikram Sambat's."""
    for number, names in enumerate(zip(MONTHS_LATIN, MONTHS_DEVA, strict=True), 1):
        if word in {fold(n) for group in names for n in group} | _ALSO.get(number, set()):
            return number, True
    for number, name in enumerate(_ENGLISH_MONTHS, 1):
        if word == name or (len(word) >= 3 and word == name[:3]):
            return number, False
    return None


def day(text: str) -> date | None:
    """The day a written date names, in the calendar it was written in: "2083-06-29",
    "२०८३/०६/२९", "29 Asoj 2083", "असोज २९, २०८३" and "15 October 2026" are one day. None
    when it cannot be read as a full date."""
    words = _WORD.findall(fold(text).replace("गते", " "))
    numbers = [int(w) for w in words if w.isdigit()]
    months = [m for w in words if not w.isdigit() and (m := _month(w)) is not None]
    try:
        if len(numbers) == 3 and not months:
            year_first = numbers[0] > 31
            year, month, d = numbers if year_first else (numbers[2], numbers[1], numbers[0])
            bikram = year >= _BS_FROM
        elif len(numbers) == 2 and len(months) == 1:
            month, bikram = months[0]
            year, d = (numbers[0], numbers[1]) if numbers[0] > 31 else (numbers[1], numbers[0])
            if bikram != (year >= _BS_FROM):  # a Nepali month with a Gregorian year, or the reverse
                return None
        else:
            return None
        return from_bs(year, month, d) if bikram else date(year, month, d)
    except ValueError, OverflowError:
        return None


_MORNING = {"am", "a.m", "bihana", "bihan", "बिहान"}
_LATER = {"pm", "p.m", "diunso", "diuso", "beluka", "sanjh", "sajh", "दिउँसो", "बेलुका", "साँझ"}
_NIGHT = {"rati", "राति"}  # 10 at night is 22:00, 2 at night is 02:00


def minute(text: str) -> int | None:
    """Minutes past midnight for "3:30 PM", "15:30", "beluka 5 baje", "बिहान ९ बजे"."""
    folded = fold(text)
    found = re.search(r"(\d{1,2})(?:[:.](\d{2}))?", folded)
    if found is None:
        return None
    hour, minutes = int(found.group(1)), int(found.group(2) or 0)
    words = set(_WORD.findall(folded))
    if (words & _LATER and hour < 12) or (words & _NIGHT and 6 <= hour < 12):
        hour += 12
    elif words & _MORNING and hour == 12:
        hour = 0
    if hour > 23 or minutes > 59:
        return None
    return hour * 60 + minutes


def identifier(text: str) -> str:
    return re.sub(r"\s+", "", fold(text))


def _tokens(text: str) -> frozenset[str]:
    return frozenset(re.sub(r"[^\wऀ-ॿ]+|[।॥]", " ", fold(text)).split())


def _distance(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        last, row[0] = row[0], i
        for j, cb in enumerate(b, 1):
            last, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, last + (ca != cb))
    return row[-1]


def same_name(said: str, spellings: tuple[str, ...]) -> bool:
    """One of the accepted spellings, by its words in any order, or within one wrong
    character per eight."""
    words = _tokens(said)
    joined = " ".join(sorted(words))
    for spelling in spellings:
        want = _tokens(spelling)
        if words == want:
            return True
        wanted = " ".join(sorted(want))
        if _distance(joined, wanted) <= len(wanted) // 8:
            return True
    return False


@dataclass(frozen=True)
class Gold:
    """What a field should come back as. `value` is as the page shows it; empty when the
    field is not on the page or was made unreadable, and then the right answer is nothing.
    `also`: other accepted spellings of a name, or the key word a free text must contain."""

    type: FieldType
    value: str
    also: tuple[str, ...] = ()


def right(gold: Gold, said: str) -> bool:
    """Whether a returned value is the gold one. Both sides go through the same reading, so
    a gold value that cannot be read is a broken case, not a miss."""
    match gold.type:
        case "amount":
            want, got = amount(gold.value), amount(said)
        case "date":
            want, got = day(gold.value), day(said)
        case "time":
            want, got = minute(gold.value), minute(said)
        case "id":
            return identifier(gold.value) == identifier(said)
        case "name":
            return same_name(said, (gold.value, *gold.also))
        case "text":
            return any(_tokens(key) <= _tokens(said) for key in (gold.also or (gold.value,)))
    if want is None:
        raise ValueError(f"gold {gold.type} cannot be read: {gold.value!r}")
    return got == want


COUNTS: tuple[str, ...] = (
    "correct", "returned", "gold", "made_up",
    "amounts", "amounts_right", "dates", "dates_right",
)  # fmt: skip


def score(gold: dict[str, Gold], returned: dict[str, str]) -> dict[str, float]:
    """One case's counts. A field counts as returned when it has text; returning something
    for a field the page does not show, or one the case does not have, is made up."""
    counts: dict[str, float] = dict.fromkeys(COUNTS, 0.0)
    said = {name: value.strip() for name, value in returned.items() if value and value.strip()}
    counts["returned"] = float(len(said))
    for name, field in gold.items():
        if not field.value:
            continue
        counts["gold"] += 1
        ok = name in said and right(field, said[name])
        counts["correct"] += ok
        for kind in ("amount", "date"):
            if field.type == kind:
                counts[f"{kind}s"] += 1
                counts[f"{kind}s_right"] += ok
    counts["made_up"] = float(sum(1 for name in said if name not in gold or not gold[name].value))
    return counts


def metrics(totals: dict[str, float]) -> dict[str, float]:
    """The suite's rates from summed counts; a rate with nothing under it is left out."""

    def over(top: str, bottom: str) -> float | None:
        return totals[top] / totals[bottom] if totals.get(bottom) else None

    precision, recall = over("correct", "returned"), over("correct", "gold")
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision and recall
        else 0.0
        if totals.get("gold")
        else None
    )
    rates = {
        "field_precision": precision,
        "field_recall": recall,
        "field_f1": f1,
        "amounts": over("amounts_right", "amounts"),
        "dates": over("dates_right", "dates"),
        "made_up": over("made_up", "returned"),
    }
    return {name: rate for name, rate in rates.items() if rate is not None}
