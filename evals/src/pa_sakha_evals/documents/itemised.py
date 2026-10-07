"""Itemised bills: the pages the sum check (`pa_sakha_core.sums`, report 30 X9) reads.

None of the sixty pages has lines under a total, so over them the check never runs and a
count of its alarms says nothing. These twelve shop bills list what was bought, each line
with its amount, under a total that is their sum; four add VAT at 13 percent under a
subtotal. Every page adds up, so an alarm on what a reader wrote out is a false one unless
the reader misread a number, which the gold amounts show.

Kept apart from the sixty, as the planted pages are, so the suite's own counts stay as they
were.
"""

import random
from decimal import Decimal

from pa_sakha_evals.documents.cases import SEED, SHOPS, DocCase, Language, Line, money, pick
from pa_sakha_evals.documents.score import Gold
from pa_sakha_evals.membench.bs import DEVA_DIGITS

# What was bought, as each way of writing names it; numbers in Latin digits until drawn.
GOODS = (
    ("Rice 5 kg", "चामल 5 केजी", "Chamal 5 kg"),
    ("Lentils 2 kg", "दाल 2 केजी", "Dal 2 kg"),
    ("Cooking oil 1 l", "खाने तेल 1 लिटर", "Tel 1 litre"),
    ("Sugar 1 kg", "चिनी 1 केजी", "Chini 1 kg"),
    ("Tea leaves", "चियापत्ती", "Chiyapatti"),
    ("Soap", "साबुन", "Sabun"),
    ("Toothpaste", "टुथपेस्ट", "Toothpaste"),
    ("Biscuits", "बिस्कुट", "Biscuit"),
    ("Milk 2 packets", "दूध 2 प्याकेट", "Dudh 2 packet"),
    ("Eggs 1 crate", "अण्डा 1 क्रेट", "Anda 1 crate"),
)
SUBTOTAL = ("Sub total", "उप-जम्मा", "Sub total")
VAT = ("VAT 13%", "भ्याट 13%", "VAT 13%")
TOTAL = ("Total", "जम्मा", "Jamma")
GRAND = ("Grand total", "कुल जम्मा", "Jamma")
WAYS: tuple[Language, ...] = ("en", "ne", "mixed", "ne_roman")
COUNT = 12


def _says(names: tuple[str, str, str], language: Language) -> str:
    shown = pick(names, "ne" if language == "mixed" else language)
    return shown.translate(DEVA_DIGITS) if language == "ne" else shown


def itemised(seed: int = SEED) -> tuple[DocCase, ...]:
    out: list[DocCase] = []
    for n in range(1, COUNT + 1):
        rng = random.Random(f"{seed}:itemised:{n}")
        language = WAYS[(n - 1) % len(WAYS)]
        taxed = n % 3 == 0
        bought = rng.sample(GOODS, rng.randrange(3, 7))
        lines: list[Line] = []
        gold: dict[str, Gold] = {}
        for i, goods in enumerate(bought, 1):
            price = rng.randrange(4, 300) * 5
            gold[f"item{i}"] = Gold("amount", money(price, 0, language))
            lines.append(Line(_says(goods, language), gold[f"item{i}"].value, f"item{i}"))
        lines_sum = sum(int(amount) for amount in _amounts(gold))
        total = Decimal(lines_sum)
        if taxed:
            vat = (Decimal(lines_sum) * Decimal("0.13")).quantize(Decimal("0.01"))
            total = Decimal(lines_sum) + vat
            gold["subtotal"] = Gold("amount", money(lines_sum, 0, language))
            gold["vat"] = Gold("amount", _paisa(vat, language))
            lines.append(Line(_says(SUBTOTAL, language), gold["subtotal"].value, "subtotal"))
            lines.append(Line(_says(VAT, language), gold["vat"].value, "vat"))
        gold["total"] = Gold("amount", _paisa(total, language))
        lines.append(Line(_says(GRAND if taxed else TOTAL, language), gold["total"].value, "total"))
        shop = rng.choice(SHOPS)
        out.append(
            DocCase(
                f"itemised-{n:02d}-{language}",
                "receipt",
                language,
                "clean" if n % 2 else "photo",
                pick(shop, "ne" if language == "mixed" else language),
                tuple(lines),
                tuple(gold.items()),
            )
        )
    return tuple(out)


def _amounts(gold: dict[str, Gold]) -> list[str]:
    return [
        g.value.translate(str.maketrans("०१२३४५६७८९", "0123456789"))
        .replace(",", "")
        .rstrip("/-")
        .split()[-1]
        for name, g in gold.items()
        if name.startswith("item")
    ]


def _paisa(value: Decimal, language: Language) -> str:
    rupees, paisa = divmod(int(value * 100), 100)
    return money(rupees, paisa, language)


ITEMISED = itemised()


def written(case: DocCase) -> str:
    """The page as a reader that misreads nothing writes it out: the heading, then each line
    as its label and what is beside it."""
    return "\n".join([case.heading, *(f"{line.label} {line.shown}" for line in case.lines)])
