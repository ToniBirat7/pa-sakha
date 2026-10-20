"""Conservative reading of a Gregorian day explicitly stated in a fact."""

import re

from pa_sakha_core.memory.text import normalize

_MONTHS = {
    spelling: month
    for month, spellings in enumerate(
        (
            "january jan janawari janvari जनवरी",
            "february feb februari फेब्रुअरी फेब्रुवरी फरवरी",
            "march mar मार्च",
            "april apr अप्रिल अप्रैल",
            "may मे मई",
            "june jun जुन जून",
            "july jul जुलाई जुलाइ",
            "august aug agast अगस्ट अगस्त",
            "september sep sept septembar सेप्टेम्बर सेप्टम्बर सितंबर सितम्बर",
            "october oct oktobar aktobar अक्टोबर अक्टूबर",
            "november nov novembar नोभेम्बर नवंबर नवम्बर",
            "december dec disembar डिसेम्बर दिसंबर दिसम्बर",
        ),
        start=1,
    )
    for spelling in spellings.split()
}
_BS_MONTHS = frozenset(
    "baisakh baishakh baishak vaisakh jestha jeth asar asadh ashadh shrawan shravan "
    "sawan saun bhadra bhadau asoj ashoj ashwin kartik karthik kartika katik kaatik "
    "mangsir mangshir "
    "poush paush magh maagh falgun phagun fagun chaitra chait "
    "बैशाख बैसाख वैशाख जेठ जेष्ठ असार आषाढ श्रावण साउन भदौ भाद्र असोज आश्विन "
    "कात्तिक कार्तिक कातिक मंसिर मङ्सिर पौष माघ फागुन फाल्गुन चैत चैत्र".split()
)
_DAY = re.compile(r"([0-9]{1,2})(?:st|nd|rd|th)?\Z")
_ISO = re.compile(r"(?<!\d)\d{4}-(\d{2})-(\d{2})(?!\d)")
_NUMERIC = re.compile(r"(?<!\d)\d{1,2}[./-]\d{1,2}(?!\d)")
_DAYS_IN_MONTH = (0, 31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
_LIST = frozenset({"and", "or", "aur", "ya", "र", "वा", "और", "या"})


def stated_day(text: str) -> tuple[int, int] | None:
    """Return one stated Gregorian (month, day), or None if absent or uncertain.

    A day must touch its month, except for "12th of October". A nearby second
    day in a list makes the result uncertain. Years are ignored.
    February 29 is possible without using a stated year to decide leap years.
    """
    words = normalize(text).split()
    if any(word in _BS_MONTHS or word in {"gate", "गते"} for word in words):
        return None
    if _NUMERIC.search(_ISO.sub(" ", text)):
        return None

    found: set[tuple[int, int]] = set()
    for match in _ISO.finditer(text):
        month, day = int(match[1]), int(match[2])
        if not 1 <= month <= 12 or not 1 <= day <= _DAYS_IN_MONTH[month]:
            return None
        found.add((month, day))

    for index, word in enumerate(words):
        month = _MONTHS.get(word)
        if month is None or (word == "may" and "May" not in text):
            continue  # "may" is a month only where it is written as one
        neighbors: list[str] = []
        if index > 0:
            neighbors.append(words[index - 1])
        if index + 1 < len(words) and (
            index + 2 == len(words) or words[index + 2] not in {"am", "pm"}
        ):
            neighbors.append(words[index + 1])
        if index > 1 and words[index - 1] == "of":
            neighbors.append(words[index - 2])
        if index > 2 and words[index - 2] in _LIST:
            neighbors.append(words[index - 3])
        if index + 3 < len(words) and words[index + 2] in _LIST:
            neighbors.append(words[index + 3])
        left_day = (index > 0 and _DAY.fullmatch(words[index - 1]) is not None) or (
            index > 1 and words[index - 1] == "of" and _DAY.fullmatch(words[index - 2]) is not None
        )
        right_day = index + 1 < len(words) and _DAY.fullmatch(words[index + 1]) is not None
        if left_day and index + 2 < len(words) and words[index + 1] in _LIST:
            neighbors.append(words[index + 2])
        if right_day and index > 1 and words[index - 1] in _LIST:
            neighbors.append(words[index - 2])
        if index + 2 < len(words) and _DAY.fullmatch(words[index + 1]):
            if index + 3 == len(words) or words[index + 3] not in {"am", "pm"}:
                neighbors.append(words[index + 2])
        if index > 1 and _DAY.fullmatch(words[index - 1]):
            neighbors.append(words[index - 2])
        for neighbor in neighbors:
            match = _DAY.fullmatch(neighbor)
            if match is None:
                continue
            day = int(match[1])
            if not 1 <= day <= _DAYS_IN_MONTH[month]:
                return None
            found.add((month, day))

    return next(iter(found)) if len(found) == 1 else None
