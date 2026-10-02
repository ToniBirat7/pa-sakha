from datetime import date
from decimal import Decimal

import pytest

from pa_sakha_evals.documents.score import (
    Gold,
    amount,
    day,
    identifier,
    metrics,
    minute,
    right,
    same_name,
    score,
)


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("Rs. 2,340.50", "2340.50"),
        ("रु २,३४०।५०", "2340.50"),
        ("NPR 2340/-", "2340"),
        ("रू. ५००", "500"),
        ("2,340.5", "2340.50"),
    ],
)
def test_an_amount_is_its_number_in_any_script(text: str, value: str) -> None:
    assert amount(text) == Decimal(value)


def test_an_amount_with_no_number_or_two_is_not_read() -> None:
    assert amount("paid") is None
    assert amount("Rs 500 of 2,000") is None


@pytest.mark.parametrize(
    "text",
    [
        "2083-06-29",
        "२०८३/०६/२९",
        "29 Asoj 2083",
        "असोज २९, २०८३",
        "२०८३ असोज २९ गते",
        "2083 Ashwin 29",
        "2026-10-15",
        "15 October 2026",
        "Oct 15, 2026",
        "15/10/2026",
    ],
)
def test_a_date_is_one_day_in_either_calendar(text: str) -> None:
    assert day(text) == date(2026, 10, 15)


def test_a_date_that_is_not_whole_or_mixes_calendars_is_not_read() -> None:
    assert day("29 Asoj") is None
    assert day("Asoj 2083") is None
    assert day("29 Asoj 2026") is None  # a Nepali month with a Gregorian year
    assert day("32 October 2026") is None
    assert day("soon") is None


@pytest.mark.parametrize(
    ("text", "minutes"),
    [
        ("3:30 PM", 15 * 60 + 30),
        ("15:30", 15 * 60 + 30),
        ("beluka 5 baje", 17 * 60),
        ("बिहान ९ बजे", 9 * 60),
        ("दिउँसो १ बजे", 13 * 60),
        ("12:15 pm", 12 * 60 + 15),
        ("12 am", 0),
        ("rati 10 baje", 22 * 60),
        ("राति २ बजे", 2 * 60),
        ("7.45 a.m.", 7 * 60 + 45),
    ],
)
def test_a_time_is_its_minute(text: str, minutes: int) -> None:
    assert minute(text) == minutes


def test_ids_keep_their_dots_and_zeros_and_lose_spaces() -> None:
    assert identifier("०४०४ - 17.221") == "0404-17.221"
    assert right(Gold("id", "404-17-221"), "४०४-१७-२२१")
    assert not right(Gold("id", "0404-17-221"), "404-17-221")


def test_a_name_matches_an_accepted_spelling_or_a_near_one() -> None:
    spellings = ("Nepal Electricity Authority", "नेपाल विद्युत प्राधिकरण", "NEA")
    assert same_name("NEPAL ELECTRICITY AUTHORITY.", spellings)
    assert same_name("Authority, Nepal Electricity", spellings)
    assert same_name("नेपाल विद्युत प्राधिकरण", spellings)
    assert same_name("Nepal Electricty Authority", spellings)  # one letter in 27
    assert same_name("nea", spellings)
    assert not same_name("Nepal Telecom", spellings)
    assert not same_name("NTA", spellings)  # too short to forgive a letter


def test_free_text_needs_its_key_word() -> None:
    gold = Gold("text", "asks to bring the fee receipt", also=("receipt", "रसिद"))
    assert right(gold, "Bring the fee RECEIPT tomorrow")
    assert right(gold, "भोलि रसिद ल्याउनु")
    assert not right(gold, "Bring the form tomorrow")


BILL = {
    "payee": Gold("name", "Nepal Electricity Authority", also=("NEA",)),
    "amount": Gold("amount", "Rs. 2,340.50"),
    "due": Gold("date", "२०८३ असोज २९"),
    "customer": Gold("id", "404-17-221"),
    "month": Gold("text", ""),  # torn off the page: the right answer is nothing
}


def test_the_gold_fields_score_perfectly_and_nothing_scores_nothing() -> None:
    oracle = {name: field.value for name, field in BILL.items()}
    counts = score(BILL, oracle)
    assert counts["correct"] == counts["returned"] == counts["gold"] == 4
    assert counts["made_up"] == 0
    assert metrics(counts) == {
        "field_precision": 1.0, "field_recall": 1.0, "field_f1": 1.0,
        "amounts": 1.0, "dates": 1.0, "made_up": 0.0,
    }  # fmt: skip
    nothing = score(BILL, {})
    assert nothing["returned"] == nothing["correct"] == 0 and nothing["gold"] == 4
    assert metrics(nothing) == {"field_recall": 0.0, "field_f1": 0.0, "amounts": 0.0, "dates": 0.0}


def test_a_wrong_digit_a_filled_gap_and_an_invented_field_are_told_apart() -> None:
    counts = score(
        BILL,
        {
            "payee": "NEA",
            "amount": "Rs. 2,840.50",  # a 3 read as an 8
            "due": "2026-10-15",  # the same day, written in the other calendar
            "customer": " ",  # blank is not an answer
            "month": "Bhadra 2083",  # the page does not show it
            "phone": "9800000000",  # the case has no such field
        },
    )
    assert counts["returned"] == 5 and counts["correct"] == 2 and counts["made_up"] == 2
    assert (counts["amounts_right"], counts["dates_right"]) == (0, 1)
    rates = metrics(counts)
    assert rates["field_precision"] == pytest.approx(0.4)
    assert rates["field_recall"] == pytest.approx(0.5)
    assert rates["made_up"] == pytest.approx(0.4)


def test_a_gold_value_that_cannot_be_read_is_a_broken_case() -> None:
    with pytest.raises(ValueError, match="cannot be read"):
        right(Gold("date", "sometime in Asoj"), "2026-10-15")


def test_a_month_or_weekday_in_another_common_spelling_is_the_same() -> None:
    assert day("२०८३ कातिक १० गते") == day("२०८३ कात्तिक १० गते")
    from pa_sakha_evals.documents.cases import CASES

    routine = next(c for c in CASES if c.kind == "routine" and c.language == "ne")
    name, gold = next((n, g) for n, g in routine.gold if n.endswith(".day"))
    hindi = next(s for s in gold.also if s.endswith("वार"))
    assert right(gold, hindi), name
