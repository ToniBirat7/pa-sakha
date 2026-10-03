"""Two readers of the same page: what is left when a number is taken only if both agree.

No reader gets Devanagari digits right, and a wrong value is well formed, so nothing marks
it (report 26, addendum). A-51 leaves model calls as the only second reading. This counts,
from saved readings and with no new request, what a pair of readers gives on the fields
written in digits (amounts, dates, times, ids): how many values both returned and agree on,
how many of those are wrong all the same, and how many go to the person because the two
differ or one is silent. Beside it, what the first reader alone would have passed on.
"""

from dataclasses import dataclass

from pa_sakha_evals.documents.cases import DocCase
from pa_sakha_evals.documents.score import Gold, right

DIGITS = ("amount", "date", "time", "id")
Readings = dict[str, dict[str, str]]  # case id -> field -> value; only pages that were answered


@dataclass(frozen=True)
class Agreement:
    pages: int  # pages both readers answered
    fields: int  # digit fields on them, hidden ones included
    alone: int  # values the first reader returned
    alone_wrong: int
    accepted: int  # values both returned and agree on
    accepted_wrong: int
    to_person: int  # fields the pair does not settle: they differ, or one is silent

    def line(self) -> str:
        return (
            f"{self.pages} pages, {self.fields} digit fields: the first alone returned "
            f"{self.alone}, {self.alone_wrong} wrong; the pair accepts {self.accepted}, "
            f"{self.accepted_wrong} wrong, and sends {self.to_person} to the person"
        )


def _same(field: Gold, one: str, other: str) -> bool:
    try:
        return right(Gold(field.type, one), other)
    except ValueError:  # the first value cannot be read as its type: not an agreement
        return False


def _right(field: Gold, said: str) -> bool:
    return bool(field.value) and right(field, said)  # a hidden field has no right value


def agreement(cases: tuple[DocCase, ...], first: Readings, second: Readings) -> Agreement:
    pages = fields = alone = alone_wrong = accepted = accepted_wrong = to_person = 0
    for case in cases:
        if case.id not in first or case.id not in second:
            continue
        pages += 1
        for name, field in case.gold:
            if field.type not in DIGITS:
                continue
            fields += 1
            one = first[case.id].get(name, "").strip()
            other = second[case.id].get(name, "").strip()
            if one:
                alone += 1
                alone_wrong += not _right(field, one)
            if one and other and _same(field, one, other):
                accepted += 1
                accepted_wrong += not _right(field, one)
            elif one or other or field.value:
                to_person += 1
    return Agreement(pages, fields, alone, alone_wrong, accepted, accepted_wrong, to_person)
