"""Money arithmetic across the forms held by the figure masker."""

# ruff: noqa: RUF001

from decimal import Decimal

import pytest

from pa_sakha_core.figures import amount, total, written


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Rs 2,340", "2340"),
        ("NPR 12,500.50", "12500.50"),
        ("1,50,000", "150000"),
        ("रु ५००", "500"),
        ("५,००० रुपैयाँ", "5000"),
        ("85k", "85000"),
        ("4.5k", "4500"),
        ("5 lakh", "500000"),
        ("1.5 crore", "15000000"),
        ("1 lakh 20 hajar", "120000"),
        ("50 thousand", "50000"),
        ("fifty thousand", "50000"),
        ("pachas hajar", "50000"),
        ("दश हजार", "10000"),
        ("tin hajar paanch saya", "3500"),
        ("two hundred and fifty", "250"),
        ("$40", "40"),
        ("₹2,500", "2500"),
        ("३ लाख", "300000"),
        ("२ करोड", "20000000"),
        ("dui lakh", "200000"),
        ("paanch saya", "500"),
        ("तीन सय", "300"),
        ("five thousand rupees", "5000"),
        ("pachas hajar rupiya", "50000"),
        ("दश हजार रुपैयाँ", "10000"),
        ("50 hajar", "50000"),
        ("two hundred fifty", "250"),
        ("twenty five", "25"),
        ("एक लाख बीस हजार", "120000"),
        ("1 million", "1000000"),
        ("Rs. 0.75", "0.75"),
        ("40 dollars", "40"),
        ("100 INR", "100"),
        ("5,000", "5000"),
        ("5000", "5000"),
        ("०", "0"),
        ("1,234,567.89", "1234567.89"),
        ("12,34,567.89", "1234567.89"),
        ("2 crore 50 lakh", "25000000"),
        ("5 lakh 20 hajar 300", "520300"),
        ("", None),
        (" ", None),
        ("2026-10-14", None),
        ("12/10/2026", None),
        ("3 times", None),
        ("5 kg", None),
        ("the rent was 500", None),
        ("Rs 500 and Rs 200", None),
        ("one two", None),
        ("1,2,3", None),
        ("1 lakh 2 crore", None),
        ("20 hajar 30 hajar", None),
        ("fifty goats", None),
        ("$", None),
        ("1.2.3", None),
    ],
)
def test_amount(text: str, expected: str | None) -> None:
    assert amount(text) == (Decimal(expected) if expected is not None else None)


@pytest.mark.parametrize(
    ("texts", "minus", "expected"),
    [
        (["Rs 500", "Rs 250"], [], "750"),
        (["1 lakh", "20 hajar"], [], "120000"),
        (["५,००० रुपैयाँ", "रु ५००"], [], "5500"),
        (["1.5 crore", "50 lakh"], [], "20000000"),
        (["NPR 12,500.50", "4.5k"], [], "17000.50"),
        (["Rs 500"], ["Rs 100"], "400"),
        (["50 thousand"], ["pachas hajar"], "0"),
        (["$40"], ["$50"], "-10"),
        ([], [], "0"),
        (["5 lakh"], ["2 lakh", "50 thousand"], "250000"),
        (["Rs 500", "3 times"], [], None),
        (["Rs 500"], ["2026-10-14"], None),
    ],
)
def test_total(texts: list[str], minus: list[str], expected: str | None) -> None:
    assert total(texts, minus) == (Decimal(expected) if expected is not None else None)


@pytest.mark.parametrize(
    ("value", "like", "expected"),
    [
        ("1875", "Rs 500", "Rs 1,875"),
        ("150000", "1,20,000", "1,50,000"),
        ("5500", "५,००० रुपैयाँ", "५,५०० रुपैयाँ"),
        ("1500000", "5 lakh", "15,00,000"),
        ("12500.5", "NPR 500", "NPR 12,500.5"),
        ("1234567", "$40", "$1,234,567"),
        ("1234567", "40 dollars", "1,234,567 dollars"),
        ("2500", "₹५००", "₹२,५००"),
        ("500", "रु १००", "रु ५००"),
        ("10000000", "२ करोड", "१,००,००,०००"),
        ("0", "Rs 500", "Rs 0"),
        ("-250", "Rs 500", "Rs -250"),
        ("1000.00", "Rs 500.00", "Rs 1,000"),
        ("1500.25", "500 INR", "1,500.25 INR"),
        ("12345", "5000", "12,345"),
        ("1234567", "1,000,000", "1,234,567"),
        ("150000", "1 lakh", "1,50,000"),
    ],
)
def test_written(value: str, like: str, expected: str) -> None:
    assert written(Decimal(value), like) == expected
