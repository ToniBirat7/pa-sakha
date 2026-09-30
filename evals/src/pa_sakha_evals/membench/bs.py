"""Bikram Sambat dates for SakhaMemBench v1 (#115): how people in Nepal write a day.

The conversion is `nepali_datetime`'s table (BS 1975 to 2100); checked on 2026-09-30 against
the published calendar: 1 Baisakh 2083 is 14 April 2026, 1 Asoj 2083 is 17 September 2026
and Asoj 2083 has 31 days (https://nepalicalendar.rat32.com/2083/asoj). Years far ahead are
projections of the calendar committee's tables, so the generator stays within 2080 to 2085.
"""

from datetime import date
from typing import Any

import nepali_datetime

from pa_sakha_evals.membench.model import Style

# Month names as romanised Nepali writes them, then other common spellings.
MONTHS_LATIN = (
    ("Baisakh", "Baishakh", "Vaishakh"), ("Jestha", "Jeth"), ("Asar", "Ashadh", "Asadh"),
    ("Shrawan", "Saun", "Sawan"), ("Bhadau", "Bhadra"), ("Asoj", "Ashwin", "Ashoj"),
    ("Kartik", "Kattik"), ("Mangsir", "Mangshir"), ("Poush", "Push", "Paush"), ("Magh",),
    ("Falgun", "Fagun", "Phalgun"), ("Chaitra", "Chait"),
)  # fmt: skip
MONTHS_DEVA = (
    ("बैशाख", "वैशाख"), ("जेठ", "जेष्ठ"), ("असार", "आषाढ"), ("साउन", "श्रावण"), ("भदौ", "भाद्र"),
    ("असोज", "आश्विन"), ("कात्तिक", "कार्तिक"), ("मंसिर", "मार्ग"), ("पुस", "पौष"), ("माघ",),
    ("फागुन", "फाल्गुन"), ("चैत", "चैत्र"),
)  # fmt: skip
DEVA_DIGITS = str.maketrans("0123456789", "०१२३४५६७८९")
_BS: Any = nepali_datetime.date  # its stubs leave the fields untyped


def to_bs(day: date) -> tuple[int, int, int]:
    """Year, month (1 is Baisakh) and day in Bikram Sambat."""
    bs = _BS.from_datetime_date(day)
    return int(bs.year), int(bs.month), int(bs.day)


def from_bs(year: int, month: int, day: int) -> date:
    converted: date = _BS(year, month, day).to_datetime_date()
    return converted


def say(day: date, style: Style) -> str:
    """The day as a user of this style writes it: "Asoj 14" in romanised Nepali, "असोज १४" in
    Devanagari (without "गते", which the templates' "... मा" would double). English and Hindi
    users write Gregorian dates, so they get none."""
    _, month, d = to_bs(day)
    match style:
        case "ne_mix":
            return f"{MONTHS_LATIN[month - 1][0]} {d}"
        case "ne_deva":
            return f"{MONTHS_DEVA[month - 1][0]} {str(d).translate(DEVA_DIGITS)}"
        case _:
            raise ValueError(f"{style} users do not write Bikram Sambat dates")


def aliases(day: date) -> list[list[str]]:
    """Key groups that name this day in any script: the day number and the month."""
    _, month, d = to_bs(day)
    return [
        [str(d), str(d).translate(DEVA_DIGITS)],
        [*MONTHS_LATIN[month - 1], *MONTHS_DEVA[month - 1]],
    ]
