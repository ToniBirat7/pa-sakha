"""A bill's lines against its total (report 30, X9): only a disagreement is reported."""

from decimal import Decimal

import pytest

from pa_sakha_core.sums import Sum, Tax, mismatch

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


def test_a_label_and_its_amount_on_two_lines() -> None:
    # A reader wrote each label on its own line and the amount under it (Qwen, 2026-10-07).
    page = "गण्डकी मेडिकल हल\nटुथपेस्ट\nर १,१९५\nचामल ५ केजी\nर ४८०\nचिनी १ केजी\nर ५८०\nजम्मा\nर २,१६५"
    assert mismatch(page) == Sum(Decimal(2255), Decimal(2165))
    assert mismatch(page.replace("र २,१६५", "र २,२५५")) is None


def test_a_tax_line_that_is_not_its_rate_of_the_subtotal() -> None:
    # The VAT misread and the total misread with it: the sum works out, the rate does not.
    page = (
        "बिस्कुट रु ३०\nअण्डा १ केट रु ३०५\nदाल २ केजी रु १,३१५\nउप-जम्मा रु १,६५०\n"
        "भ्याट १३% रु ११४.५०\nकुल जम्मा रु १,७६४.५०"
    )
    found = mismatch(page)
    assert isinstance(found, Tax) and found == Tax(13, Decimal(1650), Decimal("114.50"))
    assert "214.50" in found.note() and "114.50" in found.note()
    right = page.replace("११४.५०", "२१४.५०").replace("१,७६४.५०", "१,८६४.५०")
    assert mismatch(right) is None


def test_a_tax_rate_holds_added_on_after_a_service_charge_or_inside_the_subtotal() -> None:
    assert mismatch(WITH_TAX) is None  # VAT on the subtotal and the service charge
    assert mismatch("Shirt 1,130\nBelt 565\nVAT 13% 195\nTotal 1,695") is None  # inside


def test_a_taxable_total_under_a_subtotal_and_a_discount() -> None:
    # The usual Nepali VAT bill: the discount comes off the subtotal before the tax.
    page = (
        "Rice 600\nDal 400\nSub Total 1,000\nDiscount 100\nTaxable Total 900\n"
        "VAT 13% 117\nTotal 1,017"
    )
    assert mismatch(page) is None
    assert mismatch(page.replace("Dal 400", "Dal 460")) == Sum(Decimal(1060), Decimal(1000))
    assert mismatch(page.replace("Discount 100", "Discount 160")) is not None


def test_a_heading_between_the_items() -> None:
    page = "Food\nMomo 300\nChowmein 200\nDrinks\nCoke 100\nTea 40\nTotal 640"
    assert mismatch(page) is None
    assert mismatch(page.replace("Tea 40", "Tea 90")) == Sum(Decimal(690), Decimal(640))
    # A shop's header with one number above a heading is not part of the sum.
    assert mismatch("Bill No 48213\nDate today\n" + page) is None


def test_a_tax_line_with_no_subtotal_that_is_not_its_rate() -> None:
    found = mismatch("Shirt 600\nBelt 400\nVAT 13% 200\nTotal 1,200")
    assert found == Tax(13, Decimal(1000), Decimal(200))


def test_a_utility_bill_with_charges_reads_no_header_past_its_address() -> None:
    page = (
        "Meter 451\nCustomer 12\nKathmandu ward four\n"
        "Energy charge 1,100\nService charge 100\nTotal 1,200"
    )
    assert mismatch(page) is None


def test_a_page_written_out_twice_is_read_from_its_last_copy() -> None:
    once = "Shop\nRice 1,195\nDal 480\nSugar 580\nTotal 2,255"
    assert mismatch(once + "\n" + once.replace("2,255", "2,25")) == Sum(Decimal(2255), Decimal(225))


@pytest.mark.parametrize("off", ["Discount -50.00", "Discount (50.00)", "Coupon -50"])
def test_an_amount_written_as_taken_off(off: str) -> None:
    page = f"Momo 300\nTea 100\n{off}\nTotal 350"
    assert mismatch(page) is None
    assert mismatch(page.replace("Total 350", "Total 450")) == Sum(Decimal(350), Decimal(450))


def test_a_currency_after_the_total() -> None:
    page = "Momo 300\nTea 100\nTotal 400.00 NPR"
    assert mismatch(page) is None
    assert mismatch(page.replace("400.00", "900.00")) == Sum(Decimal(400), Decimal("900.00"))


def test_a_count_in_brackets_and_a_refund_are_not_taken_off() -> None:
    assert mismatch("Momo 300 (2)\nTea 100\nCoke 80\nTotal 180") is None
    assert mismatch("Momo 300\nTea 100\nTotal (400.00)") is None


@pytest.mark.parametrize(
    "total", ["Total Rs. 400/- only", "जम्मा रु ४०० मात्र", "Total 400.00 (incl. VAT)"]
)
def test_words_after_the_total(total: str) -> None:
    page = f"Momo 300\nTea 100\n{total}"
    assert mismatch(page) is None
    assert mismatch(page.replace("Tea 100", "Tea 160")) is not None


def test_a_net_amount_is_the_bottom_line() -> None:
    page = "Momo 300\nTea 100\nTotal 400\nVAT 13% 52\nNet Amount 452"
    assert mismatch(page) is None
    assert mismatch(page.replace("452", "552")) == Sum(Decimal(452), Decimal(552))
