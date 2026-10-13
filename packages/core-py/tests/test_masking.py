from __future__ import annotations

import random

import pytest

from pa_sakha_core.masking import ALL, HEALTH, IDENTIFIERS, MONEY, Kind, Vault

CASES: list[tuple[str, Kind, tuple[str, ...]]] = [
    ("Phone +977 9812345678", "phone", ("+977 9812345678",)),
    ("फोन ९८१२३४५६७८", "phone", ("९८१२३४५६७८",)),
    ("Call +91 9876543210", "phone", ("+91 9876543210",)),
    ("Call 9812345678", "phone", ("9812345678",)),
    ("landline 01-4412345", "phone", ("01-4412345",)),
    ("BP 145/95 mmHg", "blood_pressure", ("145/95 mmHg",)),
    ("मेरा प्रेसर 145/95", "blood_pressure", ("145/95",)),
    ("BP 150 over 95", "blood_pressure", ("150 over 95",)),
    ("pressure 150 upon 95", "blood_pressure", ("150 upon 95",)),
    ("प्रेसर १५० बाई ९५", "blood_pressure", ("१५० बाई ९५",)),
    ("glucose 120 mg/dL", "glucose", ("120 mg/dL",)),
    ("सुगर 8 mmol/L", "glucose", ("8 mmol/L",)),
    ("sugar 110 mg/dL", "glucose", ("110 mg/dL",)),
    (
        "My sugar was high yesterday, I walked and then it was 110 mg/dL",
        "glucose",
        ("110 mg/dL",),
    ),
    ("sugar 120", "glucose", ("120",)),
    ("glucose 5 mmol/L", "glucose", ("5 mmol/L",)),
    ("glucose was 5 mmol/L", "glucose", ("5 mmol/L",)),
    ("5 mmol/L glucose", "glucose", ("5 mmol/L",)),
    ("glucose is 120", "glucose", ("120",)),
    ("weight 65kg", "weight", ("65kg",)),
    ("weight is 65 kg", "weight", ("65 kg",)),
    ("65 kg weight", "weight", ("65 kg",)),
    ("taul 65 kg", "weight", ("65 kg",)),
    ("तौल ६५ केजी", "weight", ("६५ केजी",)),
    ("wajan 65 kg", "weight", ("65 kg",)),
    ("weight was cha 65 kg", "weight", ("65 kg",)),
    ("heart rate 72 bpm", "heart_rate", ("72 bpm",)),
    ("72 bpm pulse", "heart_rate", ("72 bpm",)),
    ("heart rate is 72 bpm", "heart_rate", ("72 bpm",)),
    ("temperature 37 °C", "temperature", ("37 °C",)),
    ("37 °F temperature", "temperature", ("37 °F",)),
    ("temperature was 37°C", "temperature", ("37°C",)),
    ("NPR 12,500.50", "money", ("NPR 12,500.50",)),
    ("रु 2 लाख", "money", ("रु 2 लाख",)),
    ("Rs 2 lakh", "money", ("Rs 2 lakh",)),
    ("INR 2 crore", "money", ("INR 2 crore",)),
    ("USD 4.5k", "money", ("USD 4.5k",)),
    ("₹ 500", "money", ("₹ 500",)),
    ("500 रु", "money", ("500 रु",)),
    ("Paid 5000 rupees to Hari", "money", ("5000 rupees",)),
    ("2000 rupiya dina baki", "money", ("2000 rupiya",)),
    ("5000 रुपैयाँ तिरेँ", "money", ("5000 रुपैयाँ",)),
    ("1.5 lakh rupees", "money", ("1.5 lakh rupees",)),
    ("Paid 500 rupee", "money", ("500 rupee",)),
    ("500 rupaiya", "money", ("500 rupaiya",)),
    ("500 rupaye", "money", ("500 rupaye",)),
    ("500 rupay", "money", ("500 rupay",)),
    ("500 rupees", "money", ("500 rupees",)),
    ("500 रुपैया", "money", ("500 रुपैया",)),
    ("500 रुपये", "money", ("500 रुपये",)),
    ("500 रुपए", "money", ("500 रुपए",)),
    ("rs 500", "money", ("rs 500",)),
    ("500 dollars", "money", ("500 dollars",)),
    ("500$", "money", ("500$",)),
    ("Rs 500 kinnu parne", "money", ("Rs 500",)),
    ("NPR 20,000 plus", "money", ("NPR 20,000",)),
    ("Rs. 1,50,000 and", "money", ("Rs. 1,50,000",)),
    ("salary 85000 this month", "money", ("85000",)),
    ("talab 85,000 aayo", "money", ("85,000",)),
    ("account ma 15000 halne", "money", ("15000",)),
    ("PAN ABCDE1234F", "tax_id", ("ABCDE1234F",)),
    ("VAT 123456789", "tax_id", ("123456789",)),
    ("मेरा PAN ABCDE1234F", "tax_id", ("ABCDE1234F",)),
    ("खाता 123456789012", "account", ("123456789012",)),
    ("a/c 1234 5678 9012", "account", ("1234 5678 9012",)),
    ("bank account 123456789012", "account", ("123456789012",)),
    ("a/c 123456789012", "account", ("123456789012",)),
    ("citizenship number 1234567", "citizenship", ("1234567",)),
    ("नागरिकता नम्बर १२३४५६७", "citizenship", ("१२३४५६७",)),
    ("passport number P1234567", "passport", ("P1234567",)),
    ("राहदानी P1234567", "passport", ("P1234567",)),
    ("card 4111 1111 1111 1111", "card", ("4111 1111 1111 1111",)),
    ("card 4111-1111-1111-1111", "card", ("4111-1111-1111-1111",)),
    ("मेरो कार्ड 4111 1111 1111 1111", "card", ("4111 1111 1111 1111",)),
]

NEVER = [
    "2026-10-13 and 13/10",
    "12 October, Asoj 27",
    "At 10:30 and 7 pm",
    "Since 1998, for 3 times",
    "2 weeks and age 45 years",
    "r12 UUID 550e8400-e29b-41d4-a716-446655440000",
    "version 1.2.3 and 50%",
    "date 2026-10-13",
    "date 13/10",
    "date 12 October",
    "time 10:30",
    "year 1998",
    "3 times",
    "age 45 years",
    "Asoj 27",
    "2082-06-27 and 27/06",
    "10:30 baje and 7 pm",
    "year 2082",
    "3 choti and 2 hapta",
    "umar 45 barsa",
    "r12",
    "v2.14.3 and 45%",
    "UUID 550e8400-e29b-41d4-a716-446655440000",
    "version v2.14.3",
    "50% complete",
    "मिति २०८२-०६-२७",
    "समय १०:३०",
    "वर्ष २०८२",
    "३ पटक",
    "उमेर ४५ वर्ष",
    "r१२",
    "संस्करण v२.१४.३",
    "५० प्रतिशत",
    "तारीख 13/10",
    "समय 7 बजे",
    "साल 1998",
    "3 बार",
    "उम्र 45 साल",
    "12 अक्टूबर",
    "10:30 बजे",
    "साल 2082",
    "2 सप्ताह और 3 बार",
    "v2.14.3 और 45%",
    "45% पूरा",
    "OTP 482913",
    "pin 4821",
    "Asoj 27, 2082-06-27, 27/06/2082",
    "room 204",
    "bus 9812",
    "page 145/300",
    "3/4 cup",
    "24/7",
    "ward 12/3",
    "class 11/12",
    "550e8400-e29b-41d4-a716-446655440000",
    "45%",
    "7 pm",
    "Fiscal year 2082/083 tax",
    "Scored 85/100 in maths",
    "12/10",
    "27/06/2082",
    "3/4",
    "passport 2026-10-13 renew",
    "citizenship 2082 issued",
    "Buy sugar 2 kg and rice",
    "sugar 3 times a day",
    "Japan 123456789 trip",
    "ticket 12 rsvp",
]


@pytest.mark.parametrize(("text", "kind", "figures"), CASES)
def test_patterns_round_trip_and_remove_sensitive_substrings(
    text: str, kind: Kind, figures: tuple[str, ...]
) -> None:
    figure = figures[0]
    vault = Vault()
    masked = vault.mask(text)
    assert figure not in masked
    assert vault.unmask(masked) == text
    assert {entry[1] for entry in vault.held()} == {kind}


@pytest.mark.parametrize("text", NEVER)
def test_never_masks_dates_counts_refs_and_plain_values(text: str) -> None:
    assert Vault().mask(text) == text


def test_property_round_trip_and_idempotence_for_mixed_pieces() -> None:
    pieces = (
        [text for text, _, _ in CASES]
        + NEVER
        + [
            "my m1 mac cost Rs 500",
            "flat is 50 m2 and rent NPR 20,000 plus Rs 500",
            "glucose [m2 glucose] 5 mmol/L",
            "[m1 phone] (m2) m3",
            "मूल्य ५०० रुपैयाँ",
        ]
    )
    generator = random.Random(34003)
    vault = Vault()
    for _ in range(2_000):
        text = " ".join(generator.choices(pieces, k=generator.randint(1, 8)))
        masked = vault.mask(text)
        assert vault.unmask(masked) == text
        assert vault.mask(masked) == masked


def test_handle_numbers_skip_literals_in_each_input_and_leave_handle_like_text() -> None:
    vault = Vault()
    text = "my m1 mac cost Rs 500; flat 50 m2; [m3 money]; (m4)"
    masked = vault.mask(text)
    assert "my m1 mac" in masked
    assert "50 m2" in masked
    assert "[m3 money]" in masked
    assert "(m4)" in masked
    assert vault.unmask(masked) == text


def test_reported_literal_handle_inputs_round_trip_without_handle_collisions() -> None:
    vault = Vault()
    first = "my m1 mac cost Rs 500"
    first_masked = vault.mask(first)
    assert "my m1 mac" in first_masked
    assert vault.unmask(first_masked) == first

    second = "flat is 50 m2 and rent NPR 20,000 plus Rs 500"
    second_masked = vault.mask(second)
    assert "50 m2" in second_masked
    assert vault.unmask(second_masked) == second

    third = "glucose [m2 glucose] 5 mmol/L"
    third_vault = Vault()
    third_masked = third_vault.mask(third)
    assert "[m2 glucose]" in third_masked
    assert third_vault.unmask(third_masked) == third


def test_handles_are_stable_and_accept_copied_forms() -> None:
    vault = Vault()
    text = "Phone +977 9812345678 and +977 9812345678"
    masked = vault.mask(text)
    assert masked == vault.mask(text)
    assert vault.mask(masked) == masked
    handle, _, original = vault.held()[0]
    assert original == "+977 9812345678"
    for copied in (f"[{handle} phone]", f"[{handle}]", f"({handle})", handle):
        assert vault.unmask(copied) == original
    assert vault.unmask("[m999 unknown] m999") == "[m999 unknown] m999"


def test_repeated_phone_number_with_or_without_period_uses_one_handle() -> None:
    vault = Vault()
    text = "Call 9812345678. Then 9812345678 again"
    masked = vault.mask(text)
    assert masked == "Call [m1 phone]. Then [m1 phone] again"
    assert vault.held() == [("m1", "phone", "9812345678")]
    assert vault.unmask(masked) == text


@pytest.mark.parametrize(("text", "kind", "figures"), CASES)
def test_held_value_and_replacement_span_are_exact(
    text: str, kind: Kind, figures: tuple[str, ...]
) -> None:
    figure = figures[0]
    vault = Vault()
    masked = vault.mask(text)
    held = vault.held()
    assert len(held) == 1
    assert held[0][1:] == (kind, figure)
    assert figure == figure.strip(" \t.,;:!?-")
    start = text.index(figure)
    assert (
        masked
        == text[:start] + f"[{held[0][0]} {kind.replace('_', ' ')}]" + text[start + len(figure) :]
    )


def test_kinds_sets_and_kind_limits() -> None:
    assert IDENTIFIERS | HEALTH | MONEY == ALL
    text = "BP 145/95 and NPR 20"
    result = Vault(frozenset({"blood_pressure"})).mask(text)
    assert "145/95" not in result
    assert "NPR 20" in result


def test_large_text_masks_without_error() -> None:
    text = ("BP 145/95. NPR 2,000. +977 9812345678. " * 500)[:20_000]
    vault = Vault()
    masked = vault.mask(text)
    assert vault.unmask(masked) == text
    assert len(vault.held()) == 3
