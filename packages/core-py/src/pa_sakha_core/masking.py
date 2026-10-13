"""Mask exact personal figures before provider requests and restore them after replies.

Patterns are deliberately conservative: masking is a second layer, not a promise that
unrecognized or context-free figures are hidden.
"""

import re
from typing import Literal

Kind = Literal[
    "phone",
    "account",
    "card",
    "tax_id",
    "citizenship",
    "passport",
    "blood_pressure",
    "glucose",
    "weight",
    "heart_rate",
    "temperature",
    "money",
]

IDENTIFIERS: frozenset[Kind] = frozenset(
    {"phone", "account", "card", "tax_id", "citizenship", "passport"}
)
HEALTH: frozenset[Kind] = frozenset(
    {"blood_pressure", "glucose", "weight", "heart_rate", "temperature"}
)
MONEY: frozenset[Kind] = frozenset({"money"})
ALL: frozenset[Kind] = IDENTIFIERS | HEALTH | MONEY

_NUM = r"[0-9०-९]"  # noqa: RUF001
_DIGITS = rf"{_NUM}+(?:[ \t-]{_NUM}+)*"
_CARD = re.compile(rf"(?<!\w){_NUM}(?:[ \t-]?{_NUM}){{12,18}}(?!\w)")
_PHONE = re.compile(
    rf"(?<!\w)(?:\+977[ \t.-]?[9९][78७८][0-9०-९]{{8}}"  # noqa: RUF001
    rf"|\+91[ \t.-]?(?:{_NUM}[ \t.-]?){{10}}"
    rf"|[9९][78७८](?:{_NUM}[ \t.-]?){{8}}|0{_NUM}{{1,3}}[ -]{_NUM}{{6,8}})(?!\w)"
)
_PAN = re.compile(r"(?<![A-Za-z])[A-Za-z]{5}[0-9०-९]{4}[A-Za-z](?![A-Za-z])")  # noqa: RUF001
_CONTEXT_NUM = re.compile(
    rf"(?i)(?:account|a/c|khata|खाता|PAN|VAT|citizenship|nagarikta|नागरिकता|"
    rf"passport|राहदानी)\s*(?:number|no\.?|नम्बर|नं\.?|[:#-])?\s*"
    rf"({_DIGITS}|[A-Za-z]?[A-Za-z0-9-]{{5,18}})"
)
_BP = re.compile(
    rf"(?i)(?:(?:bp|blood pressure|pressure|प्रेसर)\s*[:=-]?\s*)?"
    rf"({_NUM}{{2,3}}\s*/\s*{_NUM}{{2,3}}(?:\s*mm\s*hg)?)"
)
_LABELED = re.compile(
    rf"(?i)(?:glucose|sugar|सुगर)\s*[:=-]?\s*({_NUM}+(?:[.,]{_NUM}+)?"
    rf"\s*(?:mg\s*/\s*dL|mmol\s*/\s*L)?)?"
)
_UNIT = re.compile(
    rf"(?i)(?:(weight|वजन)\s*[:=-]?\s*({_NUM}+(?:[.,]{_NUM}+)?\s*kg)"
    rf"|(heart\s*rate|pulse|nadi|नाडी|नाड़ी)\s*[:=-]?\s*({_NUM}+\s*bpm)"
    rf"|(temperature|tapkram|तापक्रम)\s*[:=-]?\s*({_NUM}+(?:[.,]{_NUM}+)?"
    rf"\s*°?\s*[FC]))"
)
_MONEY = re.compile(
    rf"(?i)(?:(?:\b(?:NPR|INR|USD|Rs\.?)|रु|रू|₹|\$)\s*"
    rf"({_NUM}+(?:[,_]{_NUM}+)*(?:\.{_NUM}+)?\s*(?:k|lakh|lac|crore|हजार|लाख|करोड)?)"
    rf"|({_NUM}+(?:[,_]{_NUM}+)*(?:\.{_NUM}+)?\s*(?:k|lakh|lac|crore|हजार|लाख|करोड)?)\s*"
    rf"(?:\b(?:NPR|INR|USD|Rs\.?)|रु|रू|₹|\$))"
)
_HANDLE = re.compile(r"\[m([1-9][0-9]*)(?: [a-z_ ]+)?\]|\(m([1-9][0-9]*)\)|\bm([1-9][0-9]*)\b")
_LABELS: dict[Kind, str] = {
    "phone": "phone",
    "account": "account",
    "card": "card",
    "tax_id": "tax id",
    "citizenship": "citizenship",
    "passport": "passport",
    "blood_pressure": "blood pressure",
    "glucose": "glucose",
    "weight": "weight",
    "heart_rate": "heart rate",
    "temperature": "temperature",
    "money": "money",
}


class Vault:
    def __init__(self, kinds: frozenset[Kind] = ALL) -> None:
        self._kinds = kinds
        self._by_value: dict[str, str] = {}
        self._entries: dict[str, tuple[Kind, str]] = {}

    def mask(self, text: str) -> str:
        candidates: list[tuple[int, int, Kind, str]] = []

        def add(kind: Kind, start: int, end: int, value: str) -> None:
            if kind in self._kinds and start < end:
                candidates.append((start, end, kind, value))

        if "card" in self._kinds:
            for match in _CARD.finditer(text):
                digits = match.group().translate(str.maketrans("०१२३४५६७८९", "0123456789"))
                digits = re.sub(r"\D", "", digits)
                if _luhn(digits):
                    add("card", *match.span(), match.group())
        if "phone" in self._kinds:
            for match in _PHONE.finditer(text):
                add("phone", *match.span(), match.group())
        for match in _PAN.finditer(text):
            if "tax_id" in self._kinds:
                add("tax_id", *match.span(), match.group())
        for match in _CONTEXT_NUM.finditer(text):
            prefix = match.group().casefold()
            kind: Kind
            if re.search(r"\b(?:account|a/c|khata)|खाता", prefix):
                kind = "account"
                minimum, maximum = 9, 18
            elif re.search(r"\b(?:pan|vat)\b", prefix):
                kind = "tax_id"
                minimum, maximum = 9, 9
            elif re.search(r"citizenship|nagarikta|नागरिकता", prefix):
                kind = "citizenship"
                minimum, maximum = 1, 18
            else:
                kind = "passport"
                minimum, maximum = 1, 18
            value = match.group(1)
            if minimum <= len(re.sub(r"\D", "", value)) <= maximum:
                add(kind, *match.span(1), value)
        for match in _BP.finditer(text):
            value = match.group(1)
            numbers = re.findall(rf"{_NUM}+", value)
            labeled = bool(re.search(r"(?i)bp|pressure|प्रेसर", match.group()))
            vals = [int(n.translate(str.maketrans("०१२३४५६७८९", "0123456789"))) for n in numbers]
            if labeled or (len(vals) == 2 and 70 <= vals[0] <= 260 and 40 <= vals[1] <= 160):
                add("blood_pressure", *match.span(1), value)
        for match in _LABELED.finditer(text):
            if match.group(1):
                add("glucose", *match.span(1), match.group(1))
            else:
                unit = re.search(
                    rf"{_NUM}+(?:[.,]{_NUM}+)?\s*(?:mg\s*/\s*dL|mmol\s*/\s*L)",
                    text[match.end() :],
                    re.I,
                )
                if unit:
                    start = match.end()
                    add("glucose", start, start + unit.end(), unit.group())
        for match in _UNIT.finditer(text):
            groups: tuple[tuple[int, Kind], ...] = (
                (2, "weight"),
                (4, "heart_rate"),
                (6, "temperature"),
            )
            for value_group, kind in groups:
                value = match.group(value_group)
                if value:
                    add(kind, *match.span(value_group), value)
        for match in _MONEY.finditer(text):
            add("money", *match.span(), match.group())

        chosen: list[tuple[int, int, Kind, str]] = []
        end = -1
        for candidate in sorted(candidates, key=lambda item: (item[0], -(item[1] - item[0]))):
            if candidate[0] >= end:
                chosen.append(candidate)
                end = candidate[1]

        pieces: list[str] = []
        cursor = 0
        for start, finish, kind, original in chosen:
            pieces.append(text[cursor:start])
            handle = self._by_value.get(original)
            if handle is None:
                handle = f"m{len(self._by_value) + 1}"
                self._by_value[original] = handle
                self._entries[handle] = (kind, original)
            pieces.append(f"[{handle} {_LABELS[kind]}]")
            cursor = finish
        pieces.append(text[cursor:])
        return "".join(pieces)

    def unmask(self, text: str) -> str:
        def restore(match: re.Match[str]) -> str:
            number = next(group for group in match.groups() if group is not None)
            entry = self._entries.get(f"m{number}")
            return entry[1] if entry is not None else match.group()

        return _HANDLE.sub(restore, text)

    def held(self) -> list[tuple[str, Kind, str]]:
        return [(handle, kind, value) for handle, (kind, value) in self._entries.items()]


def _luhn(digits: str) -> bool:
    total = 0
    for index, digit in enumerate(reversed(digits)):
        value = int(digit)
        if index % 2:
            value *= 2
            if value > 9:
                value -= 9
        total += value
    return total % 10 == 0
