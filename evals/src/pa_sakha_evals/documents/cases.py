"""The documents suite's pages, as values (S16, report 26 section 6.1).

Sixty pages of six kinds, made from a seed: invented shops, people, numbers and amounts
(A-15). Each case is the lines a page shows and the gold fields those lines carry, so the
gold needs no labelling and the drawing of the page (a later step) cannot disagree with it.
Four ways of writing: English; Nepali in Devanagari with Devanagari digits; mixed (Devanagari
labels, Latin digits and English brand names, as real bills are); romanised Nepali.
"""

import random
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

from pa_sakha_evals.documents.score import Gold
from pa_sakha_evals.membench.bs import DEVA_DIGITS, MONTHS_DEVA, MONTHS_LATIN, to_bs

Kind = Literal["bill", "receipt", "wallet", "form", "routine", "chat"]
Language = Literal["en", "ne", "mixed", "ne_roman"]
Condition = Literal["clean", "photo", "hard"]
SEED = 16
FIRST_DAY = date(2026, 10, 5)  # every page is dated within twenty weeks of this

# How many of each kind are written in each way: 18 English, 18 Devanagari, 12 mixed and 12
# romanised over the 60. Romanised Nepali is how chats, notes and handwritten slips are
# written, not printed bills.
SPREAD: dict[Kind, dict[Language, int]] = {
    "bill": {"en": 3, "ne": 4, "mixed": 3},
    "receipt": {"en": 3, "ne": 3, "mixed": 2, "ne_roman": 2},
    "wallet": {"en": 4, "ne": 2, "mixed": 4},
    "form": {"en": 3, "ne": 4, "mixed": 3},
    "routine": {"en": 3, "ne": 4, "ne_roman": 3},
    "chat": {"en": 2, "ne": 1, "ne_roman": 7},
}
# Per kind, in order: four clean, four with a phone-photo look, two hard. The last hard page
# of each kind has one field made unreadable, and the right answer for it is nothing.
CONDITIONS: tuple[Condition, ...] = ("clean", "photo") * 4 + ("hard", "hard")


@dataclass(frozen=True)
class Line:
    """One line of a page: a label, what is written beside it, and the gold field it is."""

    label: str
    shown: str
    field: str | None = None


@dataclass(frozen=True)
class DocCase:
    id: str
    kind: Kind
    language: Language
    condition: Condition
    heading: str
    lines: tuple[Line, ...]
    gold: tuple[tuple[str, Gold], ...]
    hidden: str | None = None  # the field the drawing makes unreadable

    @property
    def fields(self) -> dict[str, Gold]:
        return dict(self.gold)


def _digits(text: str, language: Language) -> str:
    return text.translate(DEVA_DIGITS) if language == "ne" else text


def _money(value: int, paisa: int, language: Language) -> str:
    number = f"{value:,}" + (f".{paisa:02d}" if paisa else "")
    match language:
        case "en":
            return f"Rs. {number}"
        case "ne":
            return f"रु {number.translate(DEVA_DIGITS)}"
        case "mixed":
            return f"रु. {number}"
        case "ne_roman":
            return f"Rs {number}/-"


def _date(day: date, language: Language, form: int) -> str:
    """A day as this kind of page writes it. English pages are Gregorian; of the others,
    two in three are Bikram Sambat, in one of three forms (numbers, the month's name in
    Devanagari, the month's name romanised)."""
    if language == "en":
        return f"{day.day} {day:%B %Y}" if form % 2 else day.isoformat()
    if form % 3 == 0:
        return _digits(f"{day.year}/{day.month:02d}/{day.day:02d}", language)
    year, month, d = to_bs(day)
    if language == "ne_roman" or (language == "mixed" and form % 3 == 2):
        return f"{d} {MONTHS_LATIN[month - 1][0]} {year}"
    if form % 3 == 1:
        return _digits(f"{year}-{month:02d}-{d:02d}", language)
    return _digits(f"{year} {MONTHS_DEVA[month - 1][0]} {d} गते", language)


def _clock(hour: int, minute: int, language: Language) -> str:
    match language:
        case "en":
            return f"{hour % 12 or 12}:{minute:02d} {'AM' if hour < 12 else 'PM'}"
        case "ne":
            part = "बिहान" if hour < 12 else "दिउँसो" if hour < 17 else "बेलुका"
            shown = f"{hour % 12 or 12}:{minute:02d}".translate(DEVA_DIGITS)
            return f"{part} {shown} बजे"
        case "mixed":
            return f"{hour:02d}:{minute:02d}"
        case "ne_roman":
            part = "bihana" if hour < 12 else "diunso" if hour < 17 else "beluka"
            return f"{part} {hour % 12 or 12}:{minute:02d} baje"


# Names carry every spelling a reader may fairly return: the page shows one of them.
UTILITIES = (
    ("Nepal Electricity Authority", "नेपाल विद्युत प्राधिकरण", "NEA"),
    ("Kathmandu Upatyaka Khanepani Limited", "काठमाडौं उपत्यका खानेपानी लिमिटेड", "KUKL"),
    ("Himal Net Broadband", "हिमाल नेट ब्रोडब्यान्ड", "Himal Net"),
    ("Sagarmatha Fiber", "सगरमाथा फाइबर", "Sagarmatha Fibre"),
)
SHOPS = (
    ("Annapurna Kirana Pasal", "अन्नपूर्ण किराना पसल"),
    ("Machhapuchhre Pharmacy", "माछापुच्छ्रे फार्मेसी"),
    ("Bagmati Stationery", "बागमती स्टेसनरी"),
    ("Lumbini Mart", "लुम्बिनी मार्ट"),
    ("Gandaki Medical Hall", "गण्डकी मेडिकल हल"),
)
PEOPLE = (
    ("Sita Sharma", "सीता शर्मा"),
    ("Ramesh Thapa", "रमेश थापा"),
    ("Anita Gurung", "अनिता गुरुङ"),
    ("Bikash Shrestha", "विकास श्रेष्ठ"),
    ("Sunil Karki", "सुनिल कार्की"),
    ("Maya Tamang", "माया तामाङ"),
)
OFFICES = (
    ("Tribhuvan University, Office of the Controller of Examinations",
     "त्रिभुवन विश्वविद्यालय, परीक्षा नियन्त्रण कार्यालय"),
    ("Department of Transport Management", "यातायात व्यवस्था विभाग"),
    ("Lalitpur Metropolitan City, Ward 4", "ललितपुर महानगरपालिका, वडा नं ४"),
    ("Inland Revenue Office, Baneshwor", "आन्तरिक राजस्व कार्यालय, बानेश्वर"),
)  # fmt: skip
FORMS = (
    ("Examination Form", "परीक्षा फारम", "pariksha form"),
    ("Driving Licence Renewal", "सवारी चालक अनुमतिपत्र नवीकरण", "licence nawikaran"),
    ("Scholarship Application", "छात्रवृत्ति आवेदन", "chhatrabritti aawedan"),
    ("Property Tax Voucher", "सम्पत्ति कर भौचर", "sampatti kar voucher"),
)
SUBJECTS = (
    ("Mathematics", "गणित", "ganit"),
    ("Physics", "भौतिक विज्ञान", "bhautik bigyan"),
    ("English", "अंग्रेजी", "angreji"),
    ("Nepali", "नेपाली", "nepali"),
    ("Accountancy", "लेखा", "lekha"),
    ("Computer Science", "कम्प्युटर विज्ञान", "computer bigyan"),
)
# The fourth spelling is the Hindi one a reader may write for the same day.
WEEKDAYS = (
    ("Sunday", "आइतबार", "aaitabar", "रविवार"), ("Monday", "सोमबार", "sombar", "सोमवार"),
    ("Tuesday", "मंगलबार", "mangalbar", "मंगलवार"), ("Wednesday", "बुधबार", "budhabar", "बुधवार"),
    ("Thursday", "बिहीबार", "bihibar", "गुरुवार"), ("Friday", "शुक्रबार", "sukrabar", "शुक्रवार"),
)  # fmt: skip
METHODS = (("Cash", "नगद", "nagad"), ("eSewa", "eSewa", "esewa"), ("Fonepay", "Fonepay", "fonepay"))
STATUSES = (("Successful", "सफल", "safal"), ("Pending", "प्रक्रियामा", "pending"))
# What a chat asks for, with the word a faithful summary must keep.
ASKS = (
    ("Please bring the fee receipt tomorrow.", "भोलि शुल्कको रसिद ल्याउनुहोला।",
     "Bholi fee ko rasid lyaunu hai.", ("receipt", "रसिद", "rasid")),
    ("Can you send the room rent today?", "आज कोठा भाडा पठाइदिनु न।",
     "Aaja kotha bhada pathaidinu na.", ("rent", "भाडा", "bhada")),
    ("Don't forget the project report.", "प्रोजेक्ट रिपोर्ट नबिर्सनु।",
     "Project report nabirsinu hai.", ("report", "रिपोर्ट")),
    ("Call the plumber before the weekend.", "शनिबार अघि प्लम्बरलाई फोन गर्नु।",
     "Sanibar aghi plumber lai phone garnu.", ("plumber", "प्लम्बर")),
)  # fmt: skip

LABELS: dict[str, tuple[str, str, str]] = {  # English, Devanagari, romanised
    "customer": ("Customer ID", "ग्राहक नं", "Grahak no"),
    "service": ("Service No", "सेवा नं", "Sewa no"),
    "month": ("Billing month", "बिल महिना", "Bill mahina"),
    "amount": ("Amount due", "तिर्नुपर्ने रकम", "Tirnu parne rakam"),
    "due": ("Due date", "अन्तिम मिति", "Antim miti"),
    "date": ("Date", "मिति", "Miti"),
    "total": ("Total", "जम्मा", "Jamma"),
    "method": ("Paid by", "भुक्तानी माध्यम", "Bhuktani"),
    "paid": ("Amount", "रकम", "Rakam"),
    "payee": ("Paid to", "प्राप्तकर्ता", "Pathayeko"),
    "txn": ("Transaction ID", "कारोबार नं", "Transaction ID"),
    "status": ("Status", "अवस्था", "Status"),
    "office": ("Office", "कार्यालय", "Karyalaya"),
    "deadline": ("Last date", "अन्तिम मिति", "Antim miti"),
    "fee": ("Fee", "शुल्क", "Shulka"),
    "when": ("Sent", "पठाएको", "Pathayeko"),
}


def _label(name: str, language: Language) -> str:
    english, deva, roman = LABELS[name]
    return {"en": english, "ne": deva, "mixed": deva, "ne_roman": roman}[language]


def _pick(names: tuple[str, ...], language: Language) -> str:
    """The spelling a page of this kind shows: English names stay Latin on a mixed page."""
    english, deva, *roman = names
    if language == "ne":
        return deva
    return roman[0] if language == "ne_roman" and roman else english


def _name(names: tuple[str, ...], language: Language) -> Gold:
    shown = _pick(names, language)
    return Gold("name", shown, also=tuple(n for n in names if n != shown))


def _bill(
    rng: random.Random, language: Language, form: int
) -> tuple[str, list[Line], dict[str, Gold]]:
    utility = rng.choice(UTILITIES)
    due = FIRST_DAY + timedelta(days=rng.randrange(140))
    billed = due - timedelta(days=30)
    year, month, _ = to_bs(billed)
    if language == "en":
        month_shown, keys = f"{billed:%B %Y}", (f"{billed:%B}",)
    else:
        deva = language != "ne_roman"
        names = MONTHS_DEVA[month - 1] if deva else MONTHS_LATIN[month - 1]
        month_shown = _digits(f"{names[0]} {year}", language)
        keys = (*MONTHS_DEVA[month - 1], *MONTHS_LATIN[month - 1])
    customer = f"{rng.randrange(100, 999)}-{rng.randrange(10, 99)}-{rng.randrange(100, 999)}"
    service = f"{rng.randrange(1, 9)}.{rng.randrange(10, 99)}.{rng.randrange(1000, 9999):04d}"
    gold = {
        "payee": _name(utility, language),
        "customer": Gold("id", _digits(customer, language)),
        "service": Gold("id", _digits(service, language)),
        "month": Gold("text", month_shown, also=keys),
        "amount": Gold(
            "amount", _money(rng.randrange(300, 9000), rng.choice((0, 0, 50, 75)), language)
        ),
        "due": Gold("date", _date(due, language, form)),
    }
    lines = [Line(_label(n, language), gold[n].value, n) for n in list(gold)[1:]]
    return gold["payee"].value, lines, gold


def _receipt(
    rng: random.Random, language: Language, form: int
) -> tuple[str, list[Line], dict[str, Gold]]:
    shop = rng.choice(SHOPS)
    bought = FIRST_DAY + timedelta(days=rng.randrange(140))
    gold = {
        "payee": _name(shop, language),
        "date": Gold("date", _date(bought, language, form)),
        "total": Gold("amount", _money(rng.randrange(80, 6000), 0, language)),
        "method": Gold("text", _pick(m := rng.choice(METHODS), language), also=m),
    }
    lines = [Line(_label(n, language), gold[n].value, n) for n in list(gold)[1:]]
    return gold["payee"].value, lines, gold


def _wallet(
    rng: random.Random, language: Language, form: int
) -> tuple[str, list[Line], dict[str, Gold]]:
    to = rng.choice(PEOPLE + SHOPS)
    sent = FIRST_DAY + timedelta(days=rng.randrange(140))
    txn = f"{rng.choice('ABCDEFGH')}{rng.randrange(10**7, 10**8)}{rng.choice('KLMNPQ')}"
    gold = {
        "paid": Gold("amount", _money(rng.randrange(100, 25000), 0, language)),
        "payee": _name(to, language),
        "txn": Gold("id", txn),  # an id of letters and digits is printed in Latin everywhere
        "date": Gold("date", _date(sent, language, form)),
        "status": Gold("text", _pick(s := rng.choice(STATUSES), language), also=s),
    }
    lines = [Line(_label(n, language), gold[n].value, n) for n in gold]
    heading = {"en": "Payment receipt", "ne": "भुक्तानी रसिद", "mixed": "भुक्तानी रसिद",
               "ne_roman": "Payment receipt"}[language]  # fmt: skip
    return heading, lines, gold


def _form(
    rng: random.Random, language: Language, form: int
) -> tuple[str, list[Line], dict[str, Gold]]:
    office = rng.choice(OFFICES)
    last = FIRST_DAY + timedelta(days=rng.randrange(140))
    gold = {
        "title": _name(rng.choice(FORMS), language),
        "office": _name(office, language),
        "deadline": Gold("date", _date(last, language, form)),
        "fee": Gold("amount", _money(rng.choice((250, 500, 1200, 1500, 3500, 5000)), 0, language)),
    }
    lines = [Line(_label(n, language), gold[n].value, n) for n in list(gold)[1:]]
    return gold["title"].value, lines, gold


def _routine(
    rng: random.Random, language: Language, form: int
) -> tuple[str, list[Line], dict[str, Gold]]:
    del form
    gold: dict[str, Gold] = {}
    lines: list[Line] = []
    days = rng.sample(WEEKDAYS, 3)
    for row, weekday in enumerate(sorted(days, key=WEEKDAYS.index), 1):
        start = rng.choice((6, 7, 10, 11, 13, 14))
        subject = rng.choice(SUBJECTS)
        gold[f"row{row}.day"] = Gold("text", _pick(weekday, language), also=weekday)
        gold[f"row{row}.start"] = Gold("time", _clock(start, rng.choice((0, 15, 30)), language))
        gold[f"row{row}.end"] = Gold("time", _clock(start + 1, rng.choice((0, 30, 45)), language))
        gold[f"row{row}.subject"] = _name(subject, language)
        for part in ("day", "start", "end", "subject"):
            lines.append(Line("", gold[f"row{row}.{part}"].value, f"row{row}.{part}"))
    heading = {"en": "Class routine", "ne": "कक्षा तालिका", "mixed": "कक्षा तालिका",
               "ne_roman": "Class routine"}[language]  # fmt: skip
    return heading, lines, gold


def _chat(
    rng: random.Random, language: Language, form: int
) -> tuple[str, list[Line], dict[str, Gold]]:
    sender = rng.choice(PEOPLE)
    english, deva, roman, keys = rng.choice(ASKS)
    said = {"en": english, "ne": deva, "mixed": deva, "ne_roman": roman}[language]
    sent = FIRST_DAY + timedelta(days=rng.randrange(140))
    gold = {
        "sender": _name(sender, language),
        "ask": Gold("text", said, also=keys),
        "when": Gold("date", _date(sent, language, form)),
    }
    lines = [Line("", said, "ask"), Line(_label("when", language), gold["when"].value, "when")]
    if rng.random() < 0.5:
        gold["amount"] = Gold("amount", _money(rng.choice((500, 1500, 4000, 12000)), 0, language))
        lines.insert(1, Line("", gold["amount"].value, "amount"))
    return gold["sender"].value, lines, gold


_MAKERS = {
    "bill": _bill, "receipt": _receipt, "wallet": _wallet,
    "form": _form, "routine": _routine, "chat": _chat,
}  # fmt: skip
# What may be made unreadable on a kind's last hard page: never the heading.
_HIDEABLE: dict[Kind, str] = {
    "bill": "service", "receipt": "method", "wallet": "txn",
    "form": "fee", "routine": "row3.end", "chat": "when",
}  # fmt: skip


def cases(seed: int = SEED) -> tuple[DocCase, ...]:
    """The 60 field cases, the same for a seed on any machine."""
    out: list[DocCase] = []
    for kind, spread in SPREAD.items():
        rng = random.Random(f"{seed}:{kind}")
        languages: list[Language] = [
            language for language, count in spread.items() for _ in range(count)
        ]
        rng.shuffle(languages)
        for n, (language, condition) in enumerate(zip(languages, CONDITIONS, strict=True)):
            heading, lines, gold = _MAKERS[kind](rng, language, n)
            hidden = _HIDEABLE[kind] if n == len(CONDITIONS) - 1 else None
            if hidden:
                kept = gold[hidden]
                gold[hidden] = Gold(kept.type, "", kept.also)
            out.append(
                DocCase(
                    f"{kind}-{n + 1:02d}-{language}",
                    kind,
                    language,
                    condition,
                    heading,
                    tuple(lines),
                    tuple(gold.items()),
                    hidden,
                )
            )
    return tuple(out)


CASES = cases()


def oracle(case: DocCase) -> dict[str, str]:
    """What a perfect reader returns: every field as the page shows it, and nothing for the
    one the page hides."""
    return {name: field.value for name, field in case.gold}


def nothing(case: DocCase) -> dict[str, str]:
    """The floor: no field at all."""
    del case
    return {}
