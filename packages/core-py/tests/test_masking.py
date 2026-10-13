from __future__ import annotations

import pytest

from pa_sakha_core.masking import ALL, HEALTH, IDENTIFIERS, MONEY, Kind, Vault

CASES: list[tuple[str, Kind, tuple[str, ...]]] = []
for value, kind, expected in [
    ("Phone +977 9812345678", "phone", ("+977 9812345678",)),
    ("फोन ९८१२३४५६७८", "phone", ("९८१२३४५६७८",)),
    ("mero phone 9812345678", "phone", ("9812345678",)),
    ("मेरा फोन 9812345678", "phone", ("9812345678",)),
    ("Call +91 9876543210", "phone", ("+91 9876543210",)),
    ("landline 01-4412345", "phone", ("01-4412345",)),
    ("BP 145/95 mmHg", "blood_pressure", ("145/95 mmHg",)),
    ("मेरा प्रेसर 145/95", "blood_pressure", ("145/95",)),
    ("mero pressure 145/95", "blood_pressure", ("145/95",)),
    ("presión 145/95", "blood_pressure", ("145/95",)),
    ("glucose 120 mg/dL", "glucose", ("120 mg/dL",)),
    ("सुगर 8 mmol/L", "glucose", ("8 mmol/L",)),
    ("sugar 120", "glucose", ("120",)),
    ("meri sugar 120", "glucose", ("120",)),
    ("weight 65 kg", "weight", ("65 kg",)),
    ("mero weight 65 kg", "weight", ("65 kg",)),
    ("वजन 65 kg", "weight", ("65 kg",)),
    ("वजन 65 kg", "weight", ("65 kg",)),
    ("heart rate 72 bpm", "heart_rate", ("72 bpm",)),
    ("pulse 72 bpm", "heart_rate", ("72 bpm",)),
    ("nadi 72 bpm", "heart_rate", ("72 bpm",)),
    ("नाड़ी 72 bpm", "heart_rate", ("72 bpm",)),
    ("temperature 37 °C", "temperature", ("37 °C",)),
    ("tapkram 37 °C", "temperature", ("37 °C",)),
    ("तापक्रम 37 °C", "temperature", ("37 °C",)),
    ("fever temperature 99 °F", "temperature", ("99 °F",)),
    ("NPR 12,500.50", "money", ("NPR 12,500.50",)),
    ("रु 2 लाख", "money", ("रु 2 लाख",)),
    ("Rs 2 lakh", "money", ("Rs 2 lakh",)),
    ("INR 2 crore", "money", ("INR 2 crore",)),
    ("USD 4.5k", "money", ("USD 4.5k",)),
    ("₹ 500", "money", ("₹ 500",)),
    ("500 रु", "money", ("500 रु",)),
    ("PAN ABCDE1234F", "tax_id", ("ABCDE1234F",)),
    ("VAT 123456789", "tax_id", ("123456789",)),
    ("Nepal VAT 123456789", "tax_id", ("123456789",)),
    ("मेरा PAN ABCDE1234F", "tax_id", ("ABCDE1234F",)),
    ("खाता 123456789012", "account", ("123456789012",)),
    ("bank account 123456789012", "account", ("123456789012",)),
    ("mero khata 123456789012", "account", ("123456789012",)),
    ("a/c 123456789012", "account", ("123456789012",)),
    ("citizenship number 1234567", "citizenship", ("1234567",)),
    ("nagarikta 1234567", "citizenship", ("1234567",)),
    ("नागरिकता नम्बर १२३४५६७", "citizenship", ("१२३४५६७",)),
    ("राहदानी P1234567", "passport", ("P1234567",)),
    ("passport number P1234567", "passport", ("P1234567",)),
    ("mero passport P1234567", "passport", ("P1234567",)),
    ("card 4111 1111 1111 1111", "card", ("4111 1111 1111 1111",)),
    ("card 4111-1111-1111-1111", "card", ("4111-1111-1111-1111",)),
    ("tarjeta 4111111111111111", "card", ("4111111111111111",)),
    ("मेरो कार्ड 4111 1111 1111 1111", "card", ("4111 1111 1111 1111",)),
]:
    CASES.extend((f"{value} entry {index}", kind, expected) for index in range(5))


@pytest.mark.parametrize(("text", "kind", "removed"), CASES)
def test_patterns_round_trip_and_remove_sensitive_substrings(
    text: str, kind: Kind, removed: tuple[str, ...]
) -> None:
    vault = Vault()
    masked = vault.mask(text)
    assert all(part not in masked for part in removed)
    assert vault.unmask(masked) == text
    assert {entry[1] for entry in vault.held()} == {kind}


@pytest.mark.parametrize(
    "text",
    [
        "2026-10-13 and 13/10",
        "12 October, Asoj 27",
        "At 10:30 and 7 pm",
        "Since 1998, for 3 times",
        "2 weeks and age 45 years",
        "r12 UUID 550e8400-e29b-41d4-a716-446655440000",
        "version 1.2.3 and 50%",
    ],
)
def test_never_masks_dates_counts_and_refs(text: str) -> None:
    assert Vault().mask(text) == text


def test_handles_are_stable_idempotent_and_support_copied_forms() -> None:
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


def test_kinds_sets_and_kind_limits() -> None:
    assert IDENTIFIERS | HEALTH | MONEY == ALL
    text = "BP 145/95 and NPR 20"
    vault = Vault(frozenset({"blood_pressure"}))
    result = vault.mask(text)
    assert "145/95" not in result
    assert "NPR 20" in result


def test_large_text_masks_without_error() -> None:
    text = ("BP 145/95. NPR 2,000. +977 9812345678. " * 500)[:20_000]
    vault = Vault()
    masked = vault.mask(text)
    assert vault.unmask(masked) == text
    assert len(vault.held()) == 3
