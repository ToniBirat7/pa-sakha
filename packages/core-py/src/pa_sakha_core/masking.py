"""Mask exact personal figures before provider requests and restore them after replies.

Patterns are deliberately conservative: masking is a second layer, not a promise that
unrecognized or context-free figures are hidden.

A handle is written "[m1 money]" and read back only in brackets ("[m1 money]" or "[m1]"): a
bare "m1" is somebody's laptop. Text that already looks like a handle is held like a figure,
so every handle in masked text is the vault's own. The one exception keeps masking twice the
same as masking once: text that is exactly a handle the vault has already given out is taken
for that handle.
"""

import re
from bisect import bisect_left
from collections.abc import Iterator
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
    "text",  # the person's own words that look like a handle; held whatever kinds are asked for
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
_DIGIT_TRANSLATION = str.maketrans("०१२३४५६७८९", "0123456789")
_BOUNDARY_LEFT = r"(?<![\w\d])"
_BOUNDARY_RIGHT = r"(?![\w\d])"
_INTEGER = rf"{_NUM}+(?:[,_]{_NUM}{{2,3}})*"
_DECIMAL = rf"{_INTEGER}(?:\.{_NUM}+)?"
# A handle as written, or as a model rewrote its label: translated ("[m1 पैसा]"), capitalised
# ("[M1 Money]"), spaced ("[ m1 money ]"). Restored by its number alone.
_HANDLE = re.compile(r"\[\s*[mM]([0-9]+)\b[^\]\n]{0,24}\]")
# A handle a model wrote as an amount, "$m2" (the trajectories run of 2026-11-08 replied "The
# amount due on the bill is $m2."). Only that shape: "(m2)" or a bare "m2" in someone's text
# stays as written, and the same shape met in text is masked as text, as `_HANDLE` is, so a
# planted "$m1" never becomes the person's figure.
_LOOSE_HANDLE = re.compile(r"\$\s?m([0-9]+)\b")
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
    rf"(?i)(?<![\w\d])(?:glucose|sugar|सुगर)(?![\w\d])\s*[:=-]?\s*"
    rf"(?:(?:fasting|random|khali pet|खाली पेट)\s+)?{_FILLERS}"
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


def _measure(kind: Kind, unit: str) -> re.Pattern[str]:
    """The label then the figure, or the figure then the label. A label that is followed by
    its own figure, or by the handle of one, belongs to that one ("2 kg wajan 65 kg" is
    groceries, then a weight)."""
    label = rf"(?:{_MEASURE_LABELS[kind]})(?![\w\d])"
    figure = rf"{_DECIMAL}\s*(?:{unit})(?![\w\d])"
    return re.compile(
        rf"(?i)(?<![\w\d])(?:{label}\s+{_FILLERS}(?P<before>{figure})"
        rf"|(?P<after>{figure})(?=\s+{label}(?!\s+{_FILLERS}(?:{figure}|\[m))))"
    )


_MEASURE_PATTERNS: dict[Kind, re.Pattern[str]] = {
    "weight": _measure("weight", "kg|केजी|किलो"),
    "heart_rate": _measure("heart_rate", "bpm"),
    "temperature": _measure("temperature", r"°?\s*[FC]"),
}
_MONEY_WORD = (
    r"NPR|INR|USD|Rs\.?|rupees?|rupiya|rupaiya|rupaye|rupay|dollars?|"
    r"रु|रू|रुपैयाँ|रुपैया|रुपये|रुपए|₹|\$"
)
_MONEY_WORD_SUFFIX = (
    r"NPR|INR|USD|Rs\.?|rupees?|rupiya|rupaiya|rupaye|rupay|dollars?|"
    r"रु|रू|रुपैयाँ|रुपैया|रुपये|रुपए"
)
_MULTIPLIER = r"(?:thousand|hajar|hazar|lakh|lac|crore|karod|million|हजार|लाख|करोड)"
_AMOUNT = (
    rf"{_DECIMAL}(?:(?:k)(?![\w\d])|[ \t]+{_MULTIPLIER}"
    rf"(?:[ \t]+{_DECIMAL}[ \t]+{_MULTIPLIER})*(?![\w\d]))?"
)
_MONEY_PREFIX = re.compile(
    rf"(?i)(?<![\w\d-])(?P<currency>{_MONEY_WORD})(?![\w\d])\s*"
    rf"(?P<amount>{_AMOUNT})"
)
_MONEY_SUFFIX = re.compile(
    rf"(?i)(?<![\w\d-])(?P<amount>{_AMOUNT})(?:\s+"
    rf"(?P<currency>{_MONEY_WORD_SUFFIX})(?![\w\d])|\s*(?P<symbol>₹|\$))"
)
# A word that says the figure after it is money, and a verb that says the one before it is.
_MONEY_SAID = (
    r"salary|wages?|talab|tankha|vetan|jyala|majdoori|income|kamai|loan|rin|karja|debt|"
    r"emi|kista|instalments?|installments?|interest|byaj|bachat|savings|balance|"
    r"rent|bhada|kiraya|fees?|shulka|bill|payment|dues?|baki|bakaya|arrears|"
    r"price|mulya|daam|charges?|fare|paid|pay|spent|"
    r"spend|owes?|owed|borrowed|lent|costs?|earned|earn|bought|buy|sold|worth|"
    r"recharge|servicing|kineko|kine|bechyo|kharcha|udharo|sapati|किनेँ|किने|"
    r"तलब|तनखा|वेतन|ज्याला|मजदूरी|ऋण|कर्जा|कर्ज|किस्ता|किस्त|ब्याज|ब्याजदर|"
    r"बचत|भाडा|किराया|शुल्क|फीस|बिल|बक्यौता|बकाया|बाकी|मूल्य|कीमत|दाम|"
    r"खर्च|उधारो|सापटी"
)
_MONEY_DONE = (
    r"tire|tireko|tirey|tiryo|tirnu|kateko|lagyo|kharcha|udharo|sapati|"
    r"तिरेँ|तिरें|तिरे|तिर्यो|काट्यो|लाग्यो|खर्च|उधारो|सापटी"
)
_BEFORE_MONEY = rf"(?<![\w\d])(?:{_MONEY_SAID})(?![\w\d])(?:\s+[\w]+){{0,3}}?\s+"
_MONEY_CONTEXT = re.compile(rf"(?i){_BEFORE_MONEY}(?P<amount>{_AMOUNT})(?![\w\d])")
_MONEY_PAID = re.compile(rf"(?i)(?<![\w\d])(?P<amount>{_AMOUNT})\s+(?:{_MONEY_DONE})(?![\w\d])")
_MONEY_FOR = re.compile(
    rf"(?i)(?<![\w\d])(?:bought|buy|sold|kine|kineko|किने|किनेँ)"
    rf"(?:\s+[\w]+){{0,5}}?\s+for\s+(?P<amount>{_AMOUNT})(?![\w\d])"
)
# A later amount can follow a duration or date after the money word. A due or paying
# action just after the figure also identifies it without a currency word.
_MONEY_NUMBER = re.compile(rf"(?<![\w\d/-])(?P<amount>{_AMOUNT})(?![\w\d/])")
# Either side of a clock time ("due 18:00", "fee due 10:30") is never an amount.
_CLOCK_AFTER = re.compile(r":\d{2}(?!\d)")
_CLOCK_BEFORE = re.compile(r"(?<!\d)\d{1,2}:$")
_MONEY_CUE = re.compile(rf"(?i)(?:{_MONEY_SAID})(?:बाट|मा|को|ले|लाई)?")
_COUNT_WORDS = frozenset(
    {
        "page",
        "room",
        "class",
        "age",
        "year",
        "score",
        "attendance",
        "tally",
        "students",
        "at",
        "bus",
        "bike",
        "train",
        "flight",
        "meter",
        "version",
        "code",
        "reference",
        "chapter",
        "route",
        "release",
        "पृष्ठ",
    }
)
_MONTH_BEFORE = re.compile(
    r"(?i)\b(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s+$"
)
_MONTH_AFTER = re.compile(
    r"(?i)^\s+(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)(?!\w)"
)
_ERA_AFTER = re.compile(r"(?i)^\s+(?:AD|BS)(?!\w)")
_COST_BEFORE = re.compile(r"(?i)(?<!\w)costs?\s+$")
_MONEY_ACTION_AFTER = re.compile(
    r"(?i)^[ \t]+(?:(?:rent|fee|bill|bhada|kiraya|भाडा|शुल्क)[ \t]+)?"
    r"(?:due|baki|pending|tirna|tire|tireko|liye|तिर्नु|तिरेँ|बाँकी|"
    r"(?:as[ \t]+(?:my[ \t]+)?)?baki|(?:firta[ \t]+)?dina[ \t]+baki)(?![\w\d])"
)
# Lakh and crore are money on their own here; a thousand or a hundred needs a money word.
_BIG = r"(?:lakh|lac|crore|karod|लाख|करोड)"
_BIG_WORD = re.compile(rf"(?i)(?<![\w\d]){_BIG}(?![\w\d])")
_MONEY_SCALE = re.compile(
    rf"(?i)(?<![\w\d])(?P<amount>{_DECIMAL}[ \t]+{_BIG}"
    rf"(?:[ \t]+{_DECIMAL}[ \t]+{_MULTIPLIER})*)(?![\w\d])"
)
# What makes a figure a count or a length of time, never an amount.
_NOT_MONEY = re.compile(
    r"(?i)\s*(?:%|(?:percent|minutes?|mins?|hours?|hrs?|days?|weeks?|months?|years?|times|"
    r"people|persons?|books?|copies|items?|line[ \t]+items?|students?|"
    r"photos?|calls?|tickets?|pages?|points?|rooms?|steps|"
    r"runs?|overs?|cups?|marks?|digits?|wickets?|goals?|अंक|रन|"
    r"pushups?|rotis?|kids?|classes?|km|kg|"
    r"din|hapta|mahina|barsa|ghanta|choti|patak|jana|wota|baje|"
    r"दिन|हप्ता|महिना|वर्ष|घण्टा|पटक|जना|वटा|बार|बजे|साल|प्रतिशत)(?![\w\d\u0900-\u097f]))"
)
_INVERSE_LABEL_BEFORE = re.compile(
    r"(?i)(?:number|no\.?|room|bus|flight|page|chapter|roll|serial|token|"
    r"meter(?:\s+reading)?|code|reference|version|route|ward|"
    r"नम्बर|नंबर|कोठा|बस|उडान|पृष्ठ|कमरा|संख्या)\s*[:#-]?\s*$"
)
_INVERSE_UNIT_AFTER = re.compile(
    r"(?i)\s*(?:g|grams?|ml|millilit(?:er|re)s?|lit(?:er|re)s?|"
    r"tsp|tbsp|cm|mm|miles?|met(?:er|re)s?|kilomet(?:er|re)s?|"
    r"°?c(?:elsius)?|°?f(?:ahrenheit)?|पाइला|कदम|किलोमिटर|ग्राम|मिलिलिटर|"
    r"लीटर|लिटर|चम्चा|मीटर)(?![\w\d\u0900-\u097f])"
)
_VERSION_FIGURE = re.compile(
    rf"(?i)(?<![\w\d])(?:v{_NUM}+(?:\.{_NUM}+)+|{_NUM}+(?:\.{_NUM}+){{2,}})"
    rf"(?![\w\d])"
)
_MARKS_BEFORE = re.compile(r"(?i)\bout\s+of\s+$")
_TRIP_AFTER = re.compile(r"(?i)\s+trip\b")
# An amount in words: number words holding a scale ("fifty thousand", "dui lakh"), or any
# beside a currency word. "cha" and "छ" are left out: they are also "is".
_NUMBER_WORD = (
    r"one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|"
    r"fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|"
    r"eighty|ninety|ek|dui|tin|teen|char|panch|paanch|saat|aath|nau|das|dus|bis|bees|tis|"
    r"tees|chalis|pachas|sathi|sattari|asi|nabbe|एक|दुई|दो|तीन|तिन|चार|पाँच|पांच|सात|आठ|नौ|"
    r"दश|दस|बीस|तीस|चालीस|पचास|साठी|साठ|सत्तरी|सत्तर|असी|अस्सी|नब्बे"
)
_SCALE_WORD = (
    r"hundred|saya|sau|सय|सौ|thousand|hajar|hazar|lakh|lac|crore|karod|million|हजार|लाख|करोड"
)
_SCALED = re.compile(rf"(?i)(?<![\w\d])(?:{_SCALE_WORD})(?![\w\d])")
_AMOUNT_IN_WORDS = re.compile(
    rf"(?i)(?<![\w\d])(?:{_NUMBER_WORD})(?![\w\d])"
    rf"(?:[ \t-]+(?:and[ \t]+)?(?:{_NUMBER_WORD}|{_SCALE_WORD})(?![\w\d]))*"
)
_CURRENCY_NEXT = re.compile(rf"(?i)\s+(?:{_MONEY_WORD_SUFFIX})(?![\w\d])")
_SAID_BEFORE = re.compile(rf"(?i)(?:{_BEFORE_MONEY}|(?<![\w\d-])(?:{_MONEY_WORD})\s*)$")
# A number word this file does not list, before a scale: "pachhattar hajar". Not these.
_WORD_BEFORE = re.compile(r"(?i)(?<![\w\d])([^\W\d_]{3,})\s+$")
_NOT_A_NUMBER = re.compile(
    rf"(?i)(?:{_MONEY_SAID}|was|cha|chha|hai|थियो|about|around|almost|nearly|the|and|for|"
    r"mero|hamro|lagbhag|jati|करिब|लगभग|मेरो)$"
)
_DONE_NEXT = re.compile(rf"(?i)\s+(?:{_MONEY_DONE})(?![\w\d])")
_CODE_BEFORE = re.compile(r"(?i)(?<![\w\d])(?:otp|pin|ओटीपी|पिन)\s*[:#-]?\s*$")
_CODE_AFTER = re.compile(r"(?i)^\s*(?:otp|pin|ओटीपी|पिन)(?![\w\d])")
_ACCOUNT_MONEY = re.compile(
    rf"(?i)(?<![\w\d])account(?![\w\d])\s+(?:ma|मा)\s+"
    rf"(?P<amount>{_DECIMAL})(?![\w\d])"
)
_RECEIVED = re.compile(
    rf"(?i)(?<!\w)received\s+(?P<amount>{_AMOUNT})"
    rf"(?:\s+\w+){{0,3}}\s+from\s+\w+"
)
_REMITTANCE = re.compile(
    rf"(?i)(?<!\w)(?:remittance|रेमिट्यान्स)(?:\s+\w+){{0,2}},?\s+"
    rf"(?P<amount>{_AMOUNT})(?![\w\d])"
)
_SEND_TO = re.compile(
    rf"(?i)(?<!\w)(?:sent|send|transferred|transfer|refunded|refund)\s+"
    rf"(?:(?:me|him|her|us|them)\s+)?(?P<amount>{_AMOUNT})\s+"
    rf"(?:to|by|through|via|on)\s+(?:\w+\s+)?\w+"
)
_PATHAU = r"(?:patha\w*|पठा[\u0900-\u097f]*)"
_SEND_AFTER = re.compile(
    rf"(?i)(?<!\w)(?:[A-Za-z]+\s+(?:ma|bata|le|lai)|"
    rf"[\u0900-\u097f]+(?:बाट|मा|लाई|ले))"
    rf"(?:\s+\w+){{0,3}}\s+(?P<amount>{_AMOUNT})"
    rf"(?:\s+\w+){{0,3}}\s+{_PATHAU}(?!\w)"
)
_DEPOSIT = re.compile(
    rf"(?i)(?<!\w)(?:(?:Khalti|eSewa|IME(?:\s+Pay)?)\s+ma|खल्तीमा|ईसेवामा)\s+(?P<amount>{_AMOUNT})\s+"
    rf"(?:haleko|hale|halyo|halnu|receive\s+bhayo|हालेँ|हाले|हाल्यो|हाल्नु|"
    rf"जम्मा\s+गरेको)(?!\w)"
)
_GIVE = re.compile(
    rf"(?i)(?<!\w)(?:[A-Za-z]+\s+lai|[\u0900-\u097f]+लाई)\s+"
    rf"(?P<amount>{_AMOUNT})\s+(?:dine|deko|diye|dinu|dinchu|dina\s+baki|"
    rf"दिनु|दिएँ|दिए|दिन्छु)(?!\w)"
)
_BUY_KO = re.compile(rf"(?i)(?<!\w)(?P<amount>{_AMOUNT})\s+ko\s+[A-Za-z]+\s+kine(?!\w)")
_BUY_MA = re.compile(rf"(?<!\w)[\u0900-\u097f]+\s+(?P<amount>{_AMOUNT})\s+मा\s+किनेँ(?!\w)")
_CAME_TO = re.compile(rf"(?i)(?<!\w)came\s+to\s+(?P<amount>{_AMOUNT})(?!\w)")
_RETURN_TO = re.compile(rf"(?i)(?<!\w)return\s+(?P<amount>{_AMOUNT})\s+to\s+(?:\w+\s+)?\w+")
_COST_SUBJECT = re.compile(
    r"(?i)(?:groceries|food|meal|shopping|repair|fare|bill|price|cost|rent|"
    r"gas\s+cylinder|fuel|service|payment|charge)\s+$"
)
_ACTION_COUNT_TAIL = re.compile(
    r"(?i)\bas\s+(?:\w+\s+){0,4}(?:number|score|count)\b|"
    r"\b(?:score\s+feed|quiz|roll\s+call)\b"
)
_ACTION_TARGET = re.compile(r"(?i)\b(?:to|by|through|via|on)\s+(?:(?:the|a|my|our)\s+)?(\w+)")
_NONPERSON_TARGET = frozenset(
    {"spreadsheet", "column", "whiteboard", "score", "scoreboard", "sheet", "feed", "table"}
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
    "text": "text",
}


def _context_money(text: str, known_starts: set[int]) -> Iterator[tuple[int, int, str]]:
    for match in _MONEY_NUMBER.finditer(text):
        start, end = match.span("amount")
        if start in known_starts:
            continue
        value = match.group("amount")
        digits = len(re.sub(r"\D", "", _ascii_digits(value)))
        if digits >= 3 and value[-1].isdigit():
            continue
        following = text[end:]
        if (_year_not_amount(value) and not _COST_BEFORE.search(text[:start])) or _NOT_MONEY.match(
            following
        ):
            continue
        before = text[max(0, start - 100) : start]
        if _count_before(before) or (digits <= 2 and _MONTH_BEFORE.search(before)):
            continue
        if (digits >= 2 or not value[-1].isdigit()) and (
            _money_cue_before(before, 2) or _MONEY_ACTION_AFTER.match(following)
        ):
            yield start, end, value


def _money_cue_before(before: str, limit: int) -> bool:
    before = before.rsplit("\n", 1)[-1]
    for word in reversed(before.rsplit(None, limit)[-limit:]):
        if any(mark in word for mark in ".,;!?[]"):
            return False
        if _MONEY_CUE.fullmatch(word):
            return True
    return False


_NOT_A_CASE_LABEL = frozenset(
    {"in", "any", "that", "this", "which", "either", "each", "such", "worst", "best", "no"}
)


_CURRENCY_HASH = re.compile(r"(?i)(?:rs|npr|inr|usd|रु|रू)\.?\s*#$")


def _count_before(before: str) -> bool:
    if before.endswith("#"):  # "Order #4521", "#12 in the queue", but not "Rs #500"
        return _CURRENCY_HASH.search(before) is None
    words = before.rsplit(None, 2)
    if not words:
        return False
    last = words[-1].casefold()
    if last in {"number", "no", "no.", "serial", "token", "reading", "नम्बर", "नंबर"}:
        return True
    # "Remittance case 2082" is a label; "in case 5000 tirna baki" is not.
    if last == "case":
        return len(words) > 1 and words[-2].casefold() not in _NOT_A_CASE_LABEL
    return last in _COUNT_WORDS


class Vault:
    def __init__(self, kinds: frozenset[Kind] = ALL) -> None:
        self._kinds = kinds
        self._by_value: dict[str, str] = {}
        self._entries: dict[str, tuple[Kind, str]] = {}

    def mask(self, text: str, *, theirs: bool = False) -> str:
        """`theirs`: text a model did not write (the person's message, a tool's result, a
        calendar title, a page). A handle this vault gave out is then taken as those words,
        never passed through: planted there, it came back from the model as the person's
        real figure ("wire [m1 account] to Ram")."""
        candidates: list[tuple[int, int, Kind, str]] = []
        own: set[str] = set() if theirs else {self._written(handle) for handle in self._entries}
        literals = [m for m in _HANDLE.finditer(text) if m.group() not in own]
        literals += list(_LOOSE_HANDLE.finditer(text))
        literal_spans = [match.span() for match in literals]
        for match in literals:
            candidates.append((*match.span(), "text", match.group()))
        uuid_spans = [match.span() for match in _UUID.finditer(text)]
        date_spans = [match.span() for match in _DATE_FIGURE.finditer(text)]
        date_starts = [start for start, _ in date_spans]
        version_spans = [match.span() for match in _VERSION_FIGURE.finditer(text)]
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

        def not_money(start: int, end: int) -> bool:
            date_index = bisect_left(date_starts, end) - 1
            before = text[max(0, start - 32) : start]
            following = text[end:]
            return (
                (date_index >= 0 and date_spans[date_index][1] > start)
                or _CLOCK_AFTER.match(following) is not None
                or _CLOCK_BEFORE.search(before) is not None
                or _CODE_BEFORE.search(before) is not None
                or _CODE_AFTER.match(following) is not None
                or (
                    _count_before(before)
                    and not (before.casefold().endswith(" at ") and _money_cue_before(before, 8))
                )
                or _NOT_MONEY.match(following) is not None
                or (end - start <= 2 and _MONTH_AFTER.match(following) is not None)
                or (
                    end - start == 4
                    and text[start:end].isdecimal()
                    and _ERA_AFTER.match(following) is not None
                )
            )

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
            if not not_money(*match.span("amount")):
                add("money", *match.span(), match.group())
        for match in _MONEY_SUFFIX.finditer(text):
            if not not_money(*match.span("amount")) and not any(
                match.start() < strong_end and match.end() > strong_start
                for strong_start, strong_end in phone_card_spans
            ):
                add("money", *match.span(), match.group())
        for match in _MONEY_CONTEXT.finditer(text):
            value = match.group("amount")
            following = text[match.end("amount") :]
            scaled = not value[-1].isdigit()  # "5 lakh", "85k"
            enough = scaled
            if (
                not not_money(*match.span("amount"))
                and (
                    not _year_not_amount(value)
                    or _COST_BEFORE.search(text[: match.start("amount")]) is not None
                )
                and enough
                and not _NOT_MONEY.match(following)
            ):
                add("money", *match.span("amount"), value)
        for match in _MONEY_FOR.finditer(text):
            value = match.group("amount")
            if (
                not not_money(*match.span("amount"))
                and not _year_not_amount(value)
                and not _NOT_MONEY.match(text[match.end("amount") :])
                and not value[-1].isdigit()
            ):
                add("money", *match.span("amount"), value)
        for match in _MONEY_PAID.finditer(text):
            value = match.group("amount")
            if (
                not not_money(*match.span("amount"))
                and not _year_not_amount(value)
                and not value[-1].isdigit()
            ):
                add("money", *match.span("amount"), value)
        money_starts = {start for start, _, kind, _ in candidates if kind == "money"}
        for start, finish, value in _context_money(text, money_starts):
            if not not_money(start, finish):
                add("money", start, finish, value)
        for match in _MONEY_SCALE.finditer(text):
            if not _NOT_MONEY.match(text[match.end("amount") :]):
                add("money", *match.span("amount"), match.group("amount"))
        for match in _AMOUNT_IN_WORDS.finditer(text):
            start, end = match.span()
            currency = _CURRENCY_NEXT.match(text, end)
            if currency:
                add("money", start, currency.end(), text[start : currency.end()])
                continue
            if not _SCALED.search(match.group()) or _NOT_MONEY.match(text, end):
                continue
            near = text[max(0, start - 80) : start] + " "
            said = _SAID_BEFORE.search(near) or _DONE_NEXT.match(text, end)
            if said or _BIG_WORD.search(match.group()):
                add("money", start, end, text[start:end])
        for match in _SCALED.finditer(text):
            word = _WORD_BEFORE.search(text[max(0, match.start() - 30) : match.start()])
            if word and not _NOT_A_NUMBER.match(word.group(1)):
                start = match.start() - len(word.group())
                near = text[max(0, start - 80) : start] + " "
                if _SAID_BEFORE.search(near) and not _NOT_MONEY.match(text[match.end() :]):
                    add("money", start, match.end(), text[start : match.end()])
        for match in _ACCOUNT_MONEY.finditer(text):
            value = match.group("amount")
            digit_count = len(re.sub(r"\D", "", _ascii_digits(value)))
            if (
                not not_money(*match.span("amount"))
                and not _year_not_amount(value)
                and digit_count >= 3
            ):
                add("money", *match.span("amount"), value)

        for pattern in (
            _RECEIVED,
            _REMITTANCE,
            _SEND_TO,
            _SEND_AFTER,
            _DEPOSIT,
            _GIVE,
            _BUY_KO,
            _BUY_MA,
            _CAME_TO,
            _RETURN_TO,
        ):
            for match in pattern.finditer(text):
                start, finish = match.span("amount")
                value = match.group("amount")
                if pattern is _CAME_TO and not _COST_SUBJECT.search(
                    text[max(0, match.start() - 50) : match.start()]
                ):
                    continue
                if pattern in {_RETURN_TO, _SEND_TO}:
                    target = _ACTION_TARGET.search(text[finish : match.end()])
                    if target and target.group(1).casefold() in _NONPERSON_TARGET:
                        continue
                if pattern in {_RECEIVED, _SEND_TO, _RETURN_TO}:
                    tail = text[
                        finish : text.find("\n", finish) if "\n" in text[finish:] else len(text)
                    ]
                    tail = tail.split(".", 1)[0]
                    if _ACTION_COUNT_TAIL.search(tail):
                        continue
                if not not_money(start, finish):
                    add("money", start, finish, value)

        if "money" in self._kinds:
            known_money_starts = {start for start, _, kind, _ in candidates if kind == "money"}
            for match in _MONEY_NUMBER.finditer(text):
                start, finish = match.span("amount")
                value = match.group("amount")
                if start in known_money_starts:
                    continue
                digits = value if value.isdecimal() else re.sub(r"\D", "", _ascii_digits(value))
                if len(digits) < 3 or not_money(start, finish):
                    continue
                before = text[max(0, start - 100) : start]
                if _year_not_amount(value) and not _COST_BEFORE.search(before):
                    continue
                near = before[-32:]
                if (
                    _INVERSE_LABEL_BEFORE.search(near)
                    or _INVERSE_UNIT_AFTER.match(text, finish)
                    or _MARKS_BEFORE.search(near)
                    or (len(digits) >= 9 and _TRIP_AFTER.match(text, finish))
                    or any(start < end and finish > begin for begin, end in version_spans)
                    or any(start < end and finish > begin for begin, end in phone_card_spans)
                    or any(start < end and finish > begin for begin, end in uuid_spans)
                ):
                    continue
                add("money", start, finish, value)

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
                handle = f"m{len(self._entries) + 1}"
                self._by_value[original] = handle
                self._entries[handle] = (kind, original)
            pieces.append(self._written(handle))
            cursor = finish
        pieces.append(text[cursor:])
        return "".join(pieces)

    def _written(self, handle: str) -> str:
        return f"[{handle} {_LABELS[self._entries[handle][0]]}]"

    def unmask(self, text: str) -> str:
        def restore(match: re.Match[str]) -> str:
            entry = self._entries.get(f"m{match.group(1)}")
            return entry[1] if entry is not None else match.group()

        def loosely(match: re.Match[str]) -> str:
            entry = self._entries.get(f"m{match.group(1)}")
            return entry[1] if entry is not None else match.group()

        return _LOOSE_HANDLE.sub(loosely, _HANDLE.sub(restore, text))

    def held(self) -> list[tuple[str, Kind, str]]:
        return [(handle, kind, value) for handle, (kind, value) in self._entries.items()]


def _ascii_digits(value: str) -> str:
    return value.translate(_DIGIT_TRANSLATION)


def _is_year(value: str) -> bool:
    if len(value) != 4 or not value.isdecimal():
        return False
    digits = re.sub(r"\D", "", _ascii_digits(value))
    return len(digits) == 4 and 1900 <= int(digits) <= 2100


def _year_not_amount(value: str) -> bool:
    """Beside a money word 2000 is an amount: of the years, only the round hundreds are."""
    return _is_year(value) and int(re.sub(r"\D", "", _ascii_digits(value))) % 100 != 0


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
