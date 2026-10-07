"""Whether the lines of a bill add up to its total (report 30, X9).

A picture's text is a model's reading, and a misread digit is well formed: nothing marks it
(report 26). A bill with its lines carries its own check, though: when the amounts read do
not add up to the total read, one of them is wrong or a line is missing, and that can be said
without knowing which. Nothing here corrects a number, and a sum that works out proves
little, so only the failure is reported.

The reading is plain text, one line of the page per line. A line's amount is the number it
ends with; a reader that writes a label on one line and its amount alone on the next is read
as one line. The lines counted are the unbroken run of such lines straight above the total,
so a page with one amount and no lines (most utility bills) is left alone.

A tax line that names its rate under a subtotal carries a second check: a misread tax with
the total misread to match adds up, but the tax is then not its rate of what it is on.
"""

import re
from dataclasses import dataclass
from decimal import Decimal

_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
# The number a line ends with, after whitespace or a currency mark: "Rs. 1,250.50", "रु 240",
# "120/-". A number joined to what is before it ("451-20-913", "2083/07/25") is an id or a date.
_AMOUNT = re.compile(
    r"(?:^|[\s:=.])(?:rs\.?|npr|रु\.?|रू\.?)?\s*(\d{1,3}(?:,\d{2,3})+|\d+)(\.\d{1,2})?\s*(?:/-)?\s*$",
    re.IGNORECASE,
)
_TOTAL = re.compile(r"\btotal\b|\bjamma\b|जम्मा", re.IGNORECASE)
_SUBTOTAL = re.compile(r"\bsub\s*-?\s*total\b|उप\s*-?\s*जम्मा", re.IGNORECASE)
_LESS = re.compile(r"discount|\bchhut\b|\bchhoot\b|छुट|छूट", re.IGNORECASE)
_MORE = re.compile(
    r"\bvat\b|\btax\b|service|delivery|charge|भ्याट|(?<!\S)कर(?!\S)|शुल्क|सेवा", re.IGNORECASE
)
# "Total items 4" counts things, not money.
_COUNT = re.compile(r"\bqty\b|quantity|\bitems?\b|\bpcs\b|संख्या|थान", re.IGNORECASE)
_RATE = re.compile(r"(\d{1,2}(?:\.\d{1,2})?)\s*%")
# A total rounded to the rupee is common, so a difference this small is not a misreading.
ROUNDING = Decimal(1)


@dataclass(frozen=True)
class Sum:
    """The lines of a bill beside its total, when the two disagree."""

    lines: Decimal
    total: Decimal

    def note(self) -> str:
        return (
            f"(The amounts read from this picture add up to {self.lines:,}, but its total "
            f"reads {self.total:,}. So at least one number was misread, or a line is missing. "
            "Tell the user the amounts do not add up, and do not give the total as certain.)"
        )


@dataclass(frozen=True)
class Tax:
    """A tax line beside what its rate of the amount above it comes to, when they disagree."""

    rate: Decimal | int
    base: Decimal
    read: Decimal

    def note(self) -> str:
        want = (self.base * Decimal(self.rate) / 100).quantize(Decimal("0.01"))
        return (
            f"(The tax read from this picture is {self.read:,}, but {self.rate}% of "
            f"{self.base:,} is {want:,}. So the tax, and the total with it, may be misread. "
            "Tell the user the tax line does not match its rate, and do not give the total as "
            "certain.)"
        )


def _joined(lines: list[str]) -> list[str]:
    """A label alone on its line and its amount alone on the next, as one line."""
    out: list[str] = []
    for line in lines:
        found = _entry(line)
        alone = found is not None and len(found[0].strip()) <= 2
        if alone and out and _entry(out[-1]) is None:
            out[-1] = f"{out[-1]} {line}"
        else:
            out.append(line)
    return out


def _entry(line: str) -> tuple[str, Decimal] | None:
    found = _AMOUNT.search(line)
    if found is None:
        return None
    amount = Decimal(found.group(1).replace(",", "") + (found.group(2) or ""))
    return line[: found.start()], amount


def mismatch(text: str) -> Sum | Tax | None:
    """The disagreement between a bill's lines and its total, or between a tax line and its
    rate; None when they agree, and when the text has no total with at least two amounts
    straight above it."""
    lines = _joined([line for line in text.translate(_DIGITS).splitlines() if line.strip()])
    entries = [_entry(line) for line in lines]
    at = next(
        (
            n
            for n in range(len(entries) - 1, -1, -1)
            if (e := entries[n]) is not None and _TOTAL.search(e[0]) and not _SUBTOTAL.search(e[0])
        ),
        None,
    )
    if at is None:
        return None
    total = entries[at]
    assert total is not None
    # Read upward from the total. Until an earlier total or subtotal is met, a line is either
    # an item or, if such a line is met later, something added after it.
    near: list[Decimal] = []  # nearest the total first
    items: list[Decimal] | None = None  # the lines above a subtotal, once one is met
    more = less = Decimal(0)
    stated: Decimal | None = None  # a subtotal, or an earlier total before tax or discount
    for entry in reversed(entries[:at]):
        if entry is None:
            break
        label, amount = entry
        if _COUNT.search(label):
            continue
        if _TOTAL.search(label):
            if stated is None:
                stated, items = amount, []
        elif _LESS.search(label):
            less += amount
        elif _MORE.search(label):
            more += amount
        else:
            (near if items is None else items).append(amount)
    if stated is not None and items is not None:
        after = stated + sum(near, Decimal(0)) + more - less
        if abs(after - total[1]) > ROUNDING:
            return Sum(after, total[1])
        return _against(items, {stated}) or _taxed(entries[:at], stated)
    # Tax is either shown inside the prices or added on.
    found = _against(near, {total[1], total[1] - more + less})
    return found and Sum(found.lines + more - less, total[1])


def _taxed(entries: list[tuple[str, Decimal] | None], stated: Decimal) -> Tax | None:
    """Each tax line under the subtotal that names its rate, against that rate of what is
    above it: the subtotal and any charge added before it (VAT is on the service charge too).
    A rate taken inside the amount is accepted as well."""
    start = max(
        n for n, e in enumerate(entries) if e is not None and _TOTAL.search(e[0])
    )  # the subtotal, or an earlier total
    base = stated
    for entry in entries[start + 1 :]:
        if entry is None:
            break
        label, amount = entry
        if _LESS.search(label):
            base -= amount
            continue
        rate = _RATE.search(label) if _MORE.search(label) else None
        if rate is not None and 0 < (pct := Decimal(rate.group(1))) <= 30:
            added, inside = base * pct / 100, base * pct / (100 + pct)
            if min(abs(added - amount), abs(inside - amount)) > ROUNDING:
                return Tax(int(pct) if pct == int(pct) else pct, base, amount)
        base += amount
    return None


def _against(items: list[Decimal], wanted: set[Decimal]) -> Sum | None:
    """Lines above the items that also end in a number (a table number, a year) are not part
    of the sum, so the lines fit when any stretch of them ending at the total does."""
    if len(items) < 2:
        return None
    runs = [sum(items[:n], Decimal(0)) for n in range(2, len(items) + 1)]
    if any(abs(run - want) <= ROUNDING for run in runs for want in wanted):
        return None
    return Sum(runs[-1], max(wanted))
