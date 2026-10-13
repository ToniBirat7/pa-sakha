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
_BOUNDARY_LEFT = r"(?<![\w\d])"
_BOUNDARY_RIGHT = r"(?![\w\d])"
_INTEGER = rf"{_NUM}+(?:[,_]{_NUM}{{2,3}})*"
_DECIMAL = rf"{_INTEGER}(?:\.{_NUM}+)?"
_HANDLE_LIKE = re.compile(r"\[m([0-9]+)[^\]]*\]|\(m([0-9]+)\)|\bm([0-9]+)\b")
_HANDLE = re.compile(r"\[m([1-9][0-9]*)(?: [a-z_ ]+)?\]|\(m([1-9][0-9]*)\)|\bm([1-9][0-9]*)\b")
_UUID = re.compile(r"(?i)\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b")
_CARD = re.compile(rf"{_BOUNDARY_LEFT}{_NUM}(?:[ -]?{_NUM}){{12,18}}{_BOUNDARY_RIGHT}")
_PHONE = re.compile(
    rf"{_BOUNDARY_LEFT}(?:\+977[ \t.-]?[9९][78७८]{_NUM}{{8}}"
    rf"|\+91[ \t.-]?(?:{_NUM}[ \t.-]?){{9}}{_NUM}"
    rf"|[9९][78७८](?:{_NUM}[ \t.-]?){{7}}{_NUM}"
    rf"|0{_NUM}{{1,3}}[ -]{_NUM}{{6,8}}){_BOUNDARY_RIGHT}"
)
_PAN = re.compile(rf"{_BOUNDARY_LEFT}[A-Za-z]{{5}}{_NUM}{{4}}[A-Za-z]{_BOUNDARY_RIGHT}")
_IDENTIFIER = re.compile(
    rf"(?i)(?<![\w\d])(?P<label>account|a/c|khata|खाता|PAN|VAT|citizenship|"
    rf"nagarikta|नागरिकता|passport|राहदानी)(?![\w\d])"
    rf"(?:\s+(?:number|no\.?|नम्बर|नं\.?))?\s*[:#-]?\s*"
    rf"(?P<number>(?:[A-Za-z][A-Za-z0-9]*|{_NUM}+))"
)
_ACCOUNT_GROUPED = re.compile(
    rf"(?i)(?<![\w\d])(?:account|a/c|khata|खाता)(?![\w\d])\s*"
    rf"(?:number|no\.?|नम्बर|नं\.?)?\s*[:#-]?\s*"
    rf"(?P<number>{_NUM}{{1,4}}(?:[ -]{_NUM}{{2,4}})+)(?![\w\d])"
)
_DATE_FIGURE = re.compile(
    r"(?:[0-9]{4}-[0-9]{1,2}-[0-9]{1,2}|[0-9]{1,2}/[0-9]{1,2}"
    r"(?:/[0-9]{2,4})?)"
)
_BP = re.compile(
    rf"(?i)(?<![\w\d])(?:(?P<label>bp|blood pressure|pressure|प्रेसर)"
    rf"(?![\w\d])\s*[:=-]?\s*)?"
    rf"(?P<reading>{_NUM}{{1,4}}\s*(?:/|over|upon|by|bai|बाई)\s*"
    rf"{_NUM}{{1,4}}(?:\s*mm\s*hg)?)(?![\w\d])"
)
_GLUCOSE_UNIT = re.compile(
    rf"(?i){_BOUNDARY_LEFT}(?P<reading>{_DECIMAL}\s*(?:mg\s*/\s*dL|mmol\s*/\s*L))"
    rf"{_BOUNDARY_RIGHT}"
)
_FILLERS = r"(?:(?:is|was|cha|chha|xa|hai|थियो|छ|है)\s+){0,2}"
_GLUCOSE_LABEL = re.compile(
    rf"(?i)(?<![\w\d])(?:glucose|sugar|सुगर)(?![\w\d])\s*[:=-]?\s*{_FILLERS}"
    rf"(?P<reading>{_DECIMAL})(?![\w\d])"
)
_GLUCOSE_UNIT_LABEL = re.compile(
    rf"(?i)(?<![\w\d])(?:(?:glucose|sugar|सुगर)(?![\w\d])\s+{_FILLERS}"
    rf"(?P<before>{_DECIMAL}\s*(?:mg\s*/\s*dL|mmol\s*/\s*L))"
    rf"|(?P<after>{_DECIMAL}\s*(?:mg\s*/\s*dL|mmol\s*/\s*L))\s+"
    rf"(?:glucose|sugar|सुगर)(?![\w\d]))(?![\w\d])"
)
_MEASURE_LABELS: dict[Kind, str] = {
    "weight": r"weight|wajan|taul|वजन|तौल",
    "heart_rate": r"heart\s*rate|pulse|nadi|नाडी|नाड़ी",
    "temperature": r"temperature|tapkram|तापक्रम",
    "glucose": r"glucose|sugar|सुगर",
}
_MEASURE_PATTERNS: dict[Kind, re.Pattern[str]] = {
    "weight": re.compile(
        rf"(?i)(?<![\w\d])(?:(?P<label>{_MEASURE_LABELS['weight']})(?![\w\d])"
        rf"\s+{_FILLERS}(?P<before>{_DECIMAL}\s*(?:kg|केजी|किलो))"
        rf"|(?P<after>{_DECIMAL}\s*(?:kg|केजी|किलो))\s+"
        rf"(?P<tail>{_MEASURE_LABELS['weight']})(?![\w\d]))(?![\w\d])"
    ),
    "heart_rate": re.compile(
        rf"(?i)(?<![\w\d])(?:(?P<label>{_MEASURE_LABELS['heart_rate']})(?![\w\d])"
        rf"\s+{_FILLERS}(?P<before>{_DECIMAL}\s*bpm)"
        rf"|(?P<after>{_DECIMAL}\s*bpm)\s+(?P<tail>{_MEASURE_LABELS['heart_rate']})"
        rf"(?![\w\d]))(?![\w\d])"
    ),
    "temperature": re.compile(
        rf"(?i)(?<![\w\d])(?:(?P<label>{_MEASURE_LABELS['temperature']})(?![\w\d])"
        rf"\s+{_FILLERS}(?P<before>{_DECIMAL}\s*°?\s*[FC])"
        rf"|(?P<after>{_DECIMAL}\s*°?\s*[FC])\s+"
        rf"(?P<tail>{_MEASURE_LABELS['temperature']})(?![\w\d]))(?![\w\d])"
    ),
}
_MONEY_WORD = (
    r"NPR|INR|USD|Rs\.?|rupees?|rupiya|rupaiya|rupaye|rupay|dollars?|"
    r"रु|रू|रुपैयाँ|रुपैया|रुपये|रुपए|₹|\$"
)
_MONEY_WORD_SUFFIX = (
    r"NPR|INR|USD|Rs\.?|rupees?|rupiya|rupaiya|rupaye|rupay|dollars?|"
    r"रु|रू|रुपैयाँ|रुपैया|रुपये|रुपए"
)
_MULTIPLIER = r"(?:lakh|lac|crore|हजार|लाख|करोड)"
_AMOUNT = rf"{_DECIMAL}(?:(?:k)(?![\w\d])|\s+{_MULTIPLIER}(?![\w\d]))?"
_MONEY_PREFIX = re.compile(
    rf"(?i)(?<![\w\d-])(?P<currency>{_MONEY_WORD})(?![\w\d])\s*"
    rf"(?P<amount>{_AMOUNT})"
)
_MONEY_SUFFIX = re.compile(
    rf"(?i)(?<![\w\d-])(?P<amount>{_AMOUNT})(?:\s+"
    rf"(?P<currency>{_MONEY_WORD_SUFFIX})(?![\w\d])|\s*(?P<symbol>₹|\$))"
)
_MONEY_CONTEXT = re.compile(
    rf"(?i)(?<![\w\d])(?:salary|talab|tankha|income|kamai|loan|rin|karja|debt|"
    rf"emi|kista|bachat|savings|balance|rent|bhada|kiraya|fee|bill|तलब|तनखा|"
    rf"ऋण|कर्जा|बचत|भाडा|किराया)(?![\w\d])(?:\s+[\w]+){{0,3}}?\s+"
    rf"(?P<amount>{_DECIMAL})(?![\w\d])"
)
_ACCOUNT_MONEY = re.compile(
    rf"(?i)(?<![\w\d])account(?![\w\d])\s+(?:ma|मा)\s+"
    rf"(?P<amount>{_DECIMAL})(?![\w\d])"
)
_FORBIDDEN_GLUCOSE_FOLLOW = re.compile(
    r"(?i)^\s*(?:kg|g|packet|times|tsp|spoon|चम्चा|किलो)(?![\w\d])"
)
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
        self._last_output: str | None = None
        self._literal_numbers: set[str] = set()

    def mask(self, text: str) -> str:
        candidates: list[tuple[int, int, Kind, str]] = []
        already_masked = text == self._last_output
        literals = list(_HANDLE_LIKE.finditer(text))
        literal_numbers: set[str] = set()
        if not already_masked:
            for match in literals:
                literal_numbers.update(number for number in match.groups() if number is not None)
        reserved_numbers = {int(number) for number in literal_numbers}
        used_numbers = set(reserved_numbers)
        literal_spans = [match.span() for match in literals]
        uuid_spans = [match.span() for match in _UUID.finditer(text)]
        phone_spans = [match.span() for match in _PHONE.finditer(text)]
        phone_card_spans = list(phone_spans)

        def add(kind: Kind, start: int, end: int, value: str) -> None:
            if kind not in self._kinds or start >= end:
                return
            if any(
                start < literal_end and end > literal_start
                for literal_start, literal_end in literal_spans
            ):
                return
            candidates.append((start, end, kind, value))

        if "phone" in self._kinds:
            for match in _PHONE.finditer(text):
                add("phone", *match.span(), match.group())
        if "card" in self._kinds:
            for match in _CARD.finditer(text):
                ends = [digits.end() for digits in re.finditer(rf"{_NUM}+", match.group())]
                for relative_end in ends:
                    finish = match.start() + relative_end
                    value = text[match.start() : finish]
                    digits = re.sub(r"\D", "", _ascii_digits(value))
                    overlaps_uuid = any(
                        match.start() < uuid_end and finish > uuid_start
                        for uuid_start, uuid_end in uuid_spans
                    )
                    overlaps_phone = any(
                        match.start() < phone_end and finish > phone_start
                        for phone_start, phone_end in phone_spans
                    )
                    if (
                        13 <= len(digits) <= 19
                        and _luhn(digits)
                        and not overlaps_uuid
                        and not overlaps_phone
                    ):
                        add("card", match.start(), finish, value)
                        phone_card_spans.append((match.start(), finish))
        if "tax_id" in self._kinds:
            for match in _PAN.finditer(text):
                add("tax_id", *match.span(), match.group())
        for match in _IDENTIFIER.finditer(text):
            label = match.group("label").casefold()
            value = match.group("number")
            digits = _ascii_digits(value)
            count = len(re.sub(r"\D", "", digits))
            if _DATE_FIGURE.fullmatch(digits):
                continue
            if label in {"account", "a/c", "khata", "खाता"}:
                if 9 <= count <= 18:
                    add("account", *match.span("number"), value)
            elif label in {"pan", "vat"}:
                if count == 9:
                    add("tax_id", *match.span("number"), value)
            elif label in {"citizenship", "nagarikta", "नागरिकता"}:
                if count >= 5:
                    add("citizenship", *match.span("number"), value)
            elif count >= 6 and value.isalnum():
                add("passport", *match.span("number"), value)
        for match in _ACCOUNT_GROUPED.finditer(text):
            value = match.group("number")
            count = len(re.sub(r"\D", "", _ascii_digits(value)))
            if 9 <= count <= 18:
                add("account", *match.span("number"), value)

        for match in _BP.finditer(text):
            value = match.group("reading")
            numbers = re.findall(rf"{_NUM}+", value)
            if len(numbers) != 2:
                continue
            values = [int(_ascii_digits(number)) for number in numbers]
            labeled = match.group("label") is not None
            plausible = 70 <= values[0] <= 260 and 40 <= values[1] <= 160
            if labeled or (plausible and values[0] > values[1]):
                add("blood_pressure", *match.span("reading"), value)

        if "glucose" in self._kinds:
            for match in _GLUCOSE_UNIT.finditer(text):
                add("glucose", *match.span("reading"), match.group("reading"))
            for match in _GLUCOSE_UNIT_LABEL.finditer(text):
                group = "before" if match.group("before") is not None else "after"
                add("glucose", *match.span(group), match.group(group))
            for match in _GLUCOSE_LABEL.finditer(text):
                value = match.group("reading")
                following = text[match.end("reading") :]
                if _FORBIDDEN_GLUCOSE_FOLLOW.match(following):
                    continue
                number = float(_ascii_digits(value).replace(",", ""))
                allowed = 40 <= number <= 600 or ("." in value and 2 <= number <= 33)
                if allowed:
                    add("glucose", *match.span("reading"), value)

        for kind, pattern in _MEASURE_PATTERNS.items():
            for match in pattern.finditer(text):
                group = "before" if match.group("before") is not None else "after"
                add(kind, *match.span(group), match.group(group))

        for match in _MONEY_PREFIX.finditer(text):
            add("money", *match.span(), match.group())
        for match in _MONEY_SUFFIX.finditer(text):
            if not any(
                match.start() < strong_end and match.end() > strong_start
                for strong_start, strong_end in phone_card_spans
            ):
                add("money", *match.span(), match.group())
        for match in _MONEY_CONTEXT.finditer(text):
            value = match.group("amount")
            following = text[match.end("amount") :]
            digit_count = len(re.sub(r"\D", "", _ascii_digits(value)))
            if not _is_year(value) and digit_count >= 3 and not following.startswith("%"):
                add("money", *match.span("amount"), value)
        for match in _ACCOUNT_MONEY.finditer(text):
            value = match.group("amount")
            digit_count = len(re.sub(r"\D", "", _ascii_digits(value)))
            if not _is_year(value) and digit_count >= 3:
                add("money", *match.span("amount"), value)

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
            if handle is None or int(handle[1:]) in reserved_numbers:
                index = 1
                while index in used_numbers or f"m{index}" in self._entries:
                    index += 1
                handle = f"m{index}"
                used_numbers.add(index)
                self._by_value[original] = handle
                self._entries[handle] = (kind, original)
            pieces.append(f"[{handle} {_LABELS[kind]}]")
            cursor = finish
        pieces.append(text[cursor:])
        masked = "".join(pieces)
        if not already_masked:
            self._literal_numbers = literal_numbers
        self._last_output = masked
        return masked

    def unmask(self, text: str) -> str:
        def restore(match: re.Match[str]) -> str:
            number = next(group for group in match.groups() if group is not None)
            if number in self._literal_numbers:
                return match.group()
            entry = self._entries.get(f"m{number}")
            return entry[1] if entry is not None else match.group()

        return _HANDLE.sub(restore, text)

    def held(self) -> list[tuple[str, Kind, str]]:
        return [(handle, kind, value) for handle, (kind, value) in self._entries.items()]


def _ascii_digits(value: str) -> str:
    return value.translate(str.maketrans("०१२३४५६७८९", "0123456789"))


def _is_year(value: str) -> bool:
    digits = re.sub(r"\D", "", _ascii_digits(value))
    return len(digits) == 4 and 1900 <= int(digits) <= 2100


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
