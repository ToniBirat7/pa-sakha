"""A bill's lines against its total (report 30, X9): only a disagreement is reported."""

from decimal import Decimal

import pytest

from pa_sakha_core.sums import Sum, mismatch

RECEIPT = """Bhatbhateni Supermarket
Bill No 48213
Date 2026-10-05
Rice 5kg 1,250.00
Dal 2kg 480.00
Colgate 195.00
Total Rs. 1,925.00
Cash 2,000.00
Change 75.00"""


def test_lines_that_add_up_say_nothing() -> None:
    assert mismatch(RECEIPT) is None


def test_one_misread_digit_is_a_disagreement() -> None:
    found = mismatch(RECEIPT.replace("480.00", "430.00"))
    assert found is not None and found == Sum(Decimal("1875.00"), Decimal("1925.00"))
    assert "1,875.00" in found.note() and "1,925.00" in found.note()


def test_a_misread_total_is_a_disagreement() -> None:
    assert mismatch(RECEIPT.replace("1,925.00", "1,325.00")) is not None


def test_devanagari_digits_and_labels() -> None:
    page = "चामल ५ केजी रु १,२५०\nदाल रु ४८०\nसाबुन रु ९५\nजम्मा रु १,८२५"
    assert mismatch(page) is None
    assert mismatch(page.replace("४८०", "४८९")) == Sum(Decimal(1834), Decimal(1825))


def test_romanised_nepali() -> None:
    page = "Chamal Rs 1250/-\nDal Rs 480/-\nJamma Rs 1730/-"
    assert mismatch(page) is None
    assert mismatch(page.replace("1730", "1780")) is not None


WITH_TAX = """Momo 2 x 180 360.00
Chowmein 220.00
Coke 80.00
Sub Total 660.00
Service charge 10% 66.00
VAT 13% 94.38
Grand Total 820.38"""


def test_a_subtotal_with_tax_added() -> None:
    assert mismatch(WITH_TAX) is None


def test_a_misread_tax_line_is_caught_against_the_total() -> None:
    assert mismatch(WITH_TAX.replace("94.38", "34.38")) == Sum(Decimal("760.38"), Decimal("820.38"))


def test_a_misread_item_is_caught_against_the_subtotal() -> None:
    assert mismatch(WITH_TAX.replace("220.00", "270.00")) == Sum(
        Decimal("710.00"), Decimal("660.00")
    )


def test_an_unnamed_line_after_the_subtotal_is_added_on() -> None:
    assert mismatch("Tea 40\nSamosa 60\nSubtotal 100\nPacking 20\nTotal 120") is None


def test_tax_without_a_subtotal_added_on_or_inside_the_prices() -> None:
    assert mismatch("Shirt 1,000\nBelt 500\nVAT 13% 195\nTotal 1,695") is None
    assert mismatch("Shirt 1,130\nBelt 565\nVAT 13% 195\nTotal 1,695") is None
    assert mismatch("Shirt 1,000\nBelt 500\nVAT 13% 195\nTotal 1,895") is not None


def test_a_discount_is_taken_off() -> None:
    assert mismatch("Shirt 1,000\nBelt 500\nDiscount 150\nTotal 1,350") is None
    page = "कमिज रु १,०००\nपेटी रु ५००\nछुट रु १५०\nजम्मा रु १,३५०"  # noqa: RUF001 (Devanagari digits)
    assert mismatch(page) is None


def test_a_total_rounded_to_the_rupee_is_not_a_misreading() -> None:
    assert mismatch("Petrol 3.2 l 569.60\nAir 20.00\nTotal 590") is None


def test_a_numbered_line_above_the_items_is_not_part_of_the_sum() -> None:
    assert mismatch("Table 12\nMomo 180\nTea 40\nTotal 220") is None


def test_a_count_of_items_is_not_money() -> None:
    assert mismatch("Momo 180\nTea 40\nTotal items 2\nTotal 220") is None


@pytest.mark.parametrize(
    "page",
    [
        # A utility bill: one amount, and lines that end in an id, a year and a date.
        "नेपाल विद्युत प्राधिकरण\nग्राहक नं ४५१-२०-९१३\nबिल महिना असोज २०८३\n"
        "तिर्नुपर्ने रकम रु २,३४०\nअन्तिम मिति २०८३-०७-२५",
        "Total Rs. 2,340",  # nothing above it
        "Rice 1,250\nTotal 1,250",  # one line proves nothing
        "Customer 451-20-913\nDue 2026/10/25\nTotal 500",  # ids and dates are not amounts
        "A note with no numbers at all.",
        "",
    ],
)
def test_a_page_with_nothing_to_check_says_nothing(page: str) -> None:
    assert mismatch(page) is None
