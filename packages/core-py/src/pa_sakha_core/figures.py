"""Pure arithmetic for one masked money figure at a time."""

# ruff: noqa: RUF001

import re
from decimal import Decimal

_DEVANAGARI = str.maketrans("०१२३४५६७८९", "0123456789")
_TO_DEVANAGARI = str.maketrans("0123456789", "०१२३४५६७८९")
_CURRENCY = (
    r"NPR|INR|USD|Rs\.?|rupees?|rupiya|rupaiya|rupaye|rupay|dollars?|"
    r"रु|रू|रुपैयाँ|रुपैया|रुपये|रुपए|₹|\$"
)
_PREFIX = re.compile(rf"^({_CURRENCY})(?=\s|[0-9०-९])\s*", re.IGNORECASE)
_SUFFIX = re.compile(rf"\s*({_CURRENCY})$", re.IGNORECASE)
_NUMBER = r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,3}(?:,[0-9]{2})+,[0-9]{3})(?:\.[0-9]+)?"
_PLAIN = re.compile(rf"^({_NUMBER})(k)?$", re.IGNORECASE)
_SOUTH_ASIAN = re.compile(r"[0-9]{1,3}(?:,[0-9]{2})+,[0-9]{3}(?:\.|$)")
_DATE = re.compile(r"[0-9]{4}-[0-9]{1,2}-[0-9]{1,2}|[0-9]{1,2}/[0-9]{1,2}(?:/[0-9]{2,4})?")

_ONES = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "ek": 1,
    "dui": 2,
    "do": 2,
    "tin": 3,
    "teen": 3,
    "char": 4,
    "panch": 5,
    "paanch": 5,
    "saat": 7,
    "aath": 8,
    "nau": 9,
    "das": 10,
    "dus": 10,
    "bis": 20,
    "bees": 20,
    "एक": 1,
    "दुई": 2,
    "दो": 2,
    "तीन": 3,
    "तिन": 3,
    "चार": 4,
    "पाँच": 5,
    "पांच": 5,
    "सात": 7,
    "आठ": 8,
    "नौ": 9,
    "दश": 10,
    "दस": 10,
    "बीस": 20,
}
_TENS = {
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
    "tis": 30,
    "tees": 30,
    "chalis": 40,
    "pachas": 50,
    "sathi": 60,
    "sattari": 70,
    "asi": 80,
    "nabbe": 90,
    "तीस": 30,
    "चालीस": 40,
    "पचास": 50,
    "साठी": 60,
    "साठ": 60,
    "सत्तरी": 70,
    "सत्तर": 70,
    "असी": 80,
    "अस्सी": 80,
    "नब्बे": 90,
}
_HUNDRED = {"hundred", "saya", "sau", "सय", "सौ"}
_SCALES = {
    "thousand": 1000,
    "hajar": 1000,
    "hazar": 1000,
    "हजार": 1000,
    "lakh": 100000,
    "lac": 100000,
    "लाख": 100000,
    "million": 1000000,
    "crore": 10000000,
    "karod": 10000000,
    "करोड": 10000000,
    "करोड़": 10000000,
}


def _small(tokens: list[str]) -> Decimal | None:
    if len(tokens) != 1:
        if len(tokens) != 2:
            return None
        first = _TENS.get(tokens[0])
        second = _ONES.get(tokens[1])
        if first is None or second is None or second >= 10:
            return None
        return Decimal(first + second)
    token = tokens[0]
    if token in _ONES or token in _TENS:
        return Decimal(_ONES.get(token, _TENS.get(token, 0)))
    if re.fullmatch(_NUMBER, token):
        return Decimal(token.replace(",", ""))
    return None


def _group(tokens: list[str]) -> Decimal | None:
    hundreds = [index for index, token in enumerate(tokens) if token in _HUNDRED]
    if not hundreds:
        return _small(tokens)
    if len(hundreds) != 1:
        return None
    index = hundreds[0]
    before = _small(tokens[:index]) if index else Decimal(1)
    after = _small(tokens[index + 1 :]) if index + 1 < len(tokens) else Decimal(0)
    if (
        before is None
        or after is None
        or before != before.to_integral_value()
        or not 1 <= before <= 9
    ):
        return None
    if after >= 100:
        return None
    return before * 100 + after


def _words(text: str) -> Decimal | None:
    tokens = text.casefold().replace("-", " ").split()
    if not tokens or tokens[0] == "and" or tokens[-1] == "and":
        return None
    tokens = [token for token in tokens if token != "and"]
    total_value = Decimal(0)
    group: list[str] = []
    previous_scale = 1000000000
    for token in tokens:
        scale = _SCALES.get(token)
        if scale is None:
            group.append(token)
            continue
        if scale >= previous_scale:
            return None
        part = _group(group) if group else Decimal(1)
        if part is None or part <= 0:
            return None
        total_value += part * scale
        previous_scale = scale
        group = []
    if group:
        part = _group(group)
        if part is None:
            return None
        total_value += part
    return total_value if total_value else None


def amount(text: str) -> Decimal | None:
    """Read one complete money amount, returning None for other text."""
    value = text.strip()
    if not value or _DATE.fullmatch(value.translate(_DEVANAGARI)):
        return None
    prefix = _PREFIX.match(value)
    if prefix:
        value = value[prefix.end() :].strip()
    else:
        suffix = _SUFFIX.search(value)
        if suffix:
            value = value[: suffix.start()].strip()
    value = value.translate(_DEVANAGARI)
    if not value:
        return None
    match = _PLAIN.fullmatch(value)
    if match:
        number = Decimal(match.group(1).replace(",", ""))
        return number * (1000 if match.group(2) else 1)
    return _words(value)


def total(texts: list[str], minus: list[str] = []) -> Decimal | None:  # noqa: B006
    """Add the first list and subtract the second, failing on any invalid amount."""
    result = Decimal(0)
    for sign, entries in ((1, texts), (-1, minus)):
        for text in entries:
            value = amount(text)
            if value is None:
                return None
            result += sign * value
    return result


def _group_digits(digits: str, south_asian: bool) -> str:
    if len(digits) <= 3:
        return digits
    head, tail = digits[:-3], digits[-3:]
    width = 2 if south_asian else 3
    parts: list[str] = []
    while head:
        parts.append(head[-width:])
        head = head[:-width]
    return ",".join([*reversed(parts), tail])


def written(value: Decimal, like: str) -> str:
    """Write a result using the example's currency, digit script, and grouping."""
    sample = like.strip()
    prefix = _PREFIX.match(sample)
    suffix = None if prefix else _SUFFIX.search(sample)
    currency = prefix.group(1) if prefix else suffix.group(1) if suffix else ""
    south_asian = bool(_SOUTH_ASIAN.match(sample.translate(_DEVANAGARI))) or bool(
        re.search(r"(?i)\b(?:lakh|lac|crore|karod)\b|लाख|करोड|करोड़", sample)
    )
    sign = "-" if value < 0 else ""
    number = format(abs(value), "f")
    whole, _, fraction = number.partition(".")
    fraction = fraction.rstrip("0")
    number = _group_digits(whole, south_asian) + (f".{fraction}" if fraction else "")
    if any(char in sample for char in "०१२३४५६७८९"):
        number = number.translate(_TO_DEVANAGARI)
    number = sign + number
    if prefix:
        separator = sample[prefix.end(1) : prefix.end()]
        return currency + separator + number
    if suffix:
        separator = sample[suffix.start() : suffix.start(1)]
        return number + separator + currency
    return number
