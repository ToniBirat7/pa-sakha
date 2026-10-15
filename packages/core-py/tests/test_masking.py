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
    ("sugar fasting 180", "glucose", ("180",)),
    ("fasting sugar was 180", "glucose", ("180",)),
    ("सुगर khali pet 140", "glucose", ("140",)),
    ("loan 5 lakh", "money", ("5 lakh",)),
    ("salary this month 85k", "money", ("85k",)),
    ("ऋण २ करोड", "money", ("२ करोड",)),
    ("I paid 500", "money", ("500",)),
    ("account ma 2000 cha", "money", ("2000",)),
    ("paid Hari 1500 yesterday", "money", ("1500",)),
    ("spent 1200 on groceries", "money", ("1200",)),
    ("I owe Sita 2500", "money", ("2500",)),
    ("borrowed 10000 from dai", "money", ("10000",)),
    ("the phone cost 45,000", "money", ("45,000",)),
    ("kharcha 2000 bhayo", "money", ("2000",)),
    ("Hari lai 5000 tireko chu", "money", ("5000",)),
    ("आज ३००० खर्च भयो", "money", ("३०००",)),
    ("दाइलाई 5000 तिरेँ", "money", ("5000",)),
    ("salary 50 thousand", "money", ("50 thousand",)),
    ("loan 50 hajar", "money", ("50 hajar",)),
    ("salary is fifty thousand", "money", ("fifty thousand",)),
    ("five thousand rupees for the fee", "money", ("five thousand rupees",)),
    ("pachas hajar rupiya", "money", ("pachas hajar rupiya",)),
    ("दश हजार रुपैयाँ", "money", ("दश हजार रुपैयाँ",)),
    ("loan dui lakh", "money", ("dui lakh",)),
    ("paid two hundred and fifty", "money", ("two hundred and fifty",)),
    ("तलब पचास हजार", "money", ("पचास हजार",)),
    ("mero talab pachhattar hajar cha", "money", ("pachhattar hajar",)),
    ("bought a phone for 45000", "money", ("45000",)),
    ("bought 2 kg rice for 340", "money", ("340",)),
    ("sold 120 copies for 300", "money", ("300",)),
    ("kharcha 1500 ra 2 din", "money", ("1500",)),
    ("खर्च १५०० र २ दिन", "money", ("१५००",)),
    ("tin hajar paanch saya tirnu cha", "money", ("tin hajar paanch saya",)),
    ("kharcha das hajar ko", "money", ("das hajar",)),
    ("तलब तीन हजार पाँच सय", "money", ("तीन हजार पाँच सय",)),
    ("खर्च दस हजार को", "money", ("दस हजार",)),
    ("1 lakh 20 hajar", "money", ("1 lakh 20 hajar",)),
    ("१ लाख २० हजार", "money", ("१ लाख २० हजार",)),
    ("Rs 1 lakh 20 hajar", "money", ("Rs 1 lakh 20 hajar",)),
    ("Rs 5,00,000", "money", ("Rs 5,00,000",)),
    ("price 45 rupees", "money", ("45 rupees",)),
    ("paid 9812345678 for it", "phone", ("9812345678",)),
    ("ऋण ९८१२३४५६७८ बाट", "phone", ("९८१२३४५६७८",)),
    ("tin jana le saat sau tire", "money", ("saat sau",)),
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
    ("3 months 45000 due", "money", ("45000",)),
    ("rent for march and april 24000 baki", "money", ("24000",)),
    ("EMI 2 mahina 12500", "money", ("12500",)),
    ("paid 50 for tea", "money", ("50",)),
    ("owe Hari 80", "money", ("80",)),
    ("chiya ko 60 tire", "money", ("60",)),
    ("५० रुपैयाँ", "money", ("५० रुपैयाँ",)),
    ("school fees for both kids 18000 due", "money", ("18000",)),
    ("groceries for this week 3200 due", "money", ("3200",)),
    ("2 installments 14500 due Friday", "money", ("14500",)),
    ("electricity for this month 2300 due", "money", ("2300",)),
    ("water and internet bill 4200 due", "money", ("4200",)),
    ("3 months hostel fee 36000 pending", "money", ("36000",)),
    ("March ko rent 22000 tirna baki", "money", ("22000",)),
    ("school ko fee 8500 baki", "money", ("8500",)),
    ("bijuli ko bill 950 tirna cha", "money", ("950",)),
    ("pasal ko udharo 700 baki", "money", ("700",)),
    ("ghar bhada 2 mahina 32000 baki", "money", ("32000",)),
    ("sathi bata loan 75 liye", "money", ("75",)),
    ("साथीलाई ८० तिर्नु छ", "money", ("८०",)),
    ("चिया को ६० तिरेँ", "money", ("६०",)),
    ("बिजुलीको बिल ७५० बाँकी छ", "money", ("७५०",)),
    ("३ महिना १८००० भाडा बाँकी", "money", ("१८०००",)),
    ("स्कुलको शुल्क ५०० तिर्नु छ", "money", ("५००",)),
    ("किराना खर्च ८०० भयो", "money", ("८००",)),
    ("Sent 350 to Arun on eSewa for momo.", "money", ("350",)),
    ("Khalti transfer 1299 to Nisha for internet.", "money", ("1299",)),
    ("Received 7600 from Doha this morning.", "money", ("7600",)),
    ("Remittance came today, 45000 to my account.", "money", ("45000",)),
    ("Our gas cylinder cost 1950.", "money", ("1950",)),
    ("The groceries came to 2140 at Bhatbhateni.", "money", ("2140",)),
    ("I still need to return 900 to Mira.", "money", ("900",)),
    ("eSewa ma 750 pathaye Arun lai.", "money", ("750",)),
    ("Khalti ma 1250 haleko chu.", "money", ("1250",)),
    ("Qatar bata remittance 52000 aayo.", "money", ("52000",)),
    ("Nisha lai 350 dine chu.", "money", ("350",)),
    ("maile 2700 ko kirana kine.", "money", ("2700",)),
    ("Gharbeti lai 21000 deko.", "money", ("21000",)),
    ("aaja 380 ko tarkari kine.", "money", ("380",)),
    ("Dai le 500 pathayo.", "money", ("500",)),
    ("ईसेवाबाट १२०० पठाएँ।", "money", ("१२००",)),
    ("खल्तीमा ८५० हालेँ।", "money", ("८५०",)),
    ("कतारबाट रेमिट्यान्स ४८००० आयो।", "money", ("४८०००",)),
    ("रमेशलाई ३०० दिनु छ।", "money", ("३००",)),
    ("आज तरकारी २७५ मा किनेँ।", "money", ("२७५",)),
    # The writer's probes of the same rules with other verbs (2026-10-15).
    ("Bhai lai 1500 pathaye", "money", ("1500",)),
    ("Khalti bata 800 pathaye", "money", ("800",)),
    ("Hari lai 2000 diye", "money", ("2000",)),
    ("eSewa ma 500 hale", "money", ("500",)),
    ("मैले आमालाई ३००० दिएँ", "money", ("३०००",)),
    ("आमालाई ५००० पठाएँ।", "money", ("५०००",)),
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
    "Sent 2 photos to Arun on WhatsApp",
    "Received 3 calls from Doha",
    "Sita lai 2 ota kitab dine",
    "Gharbeti lai 5 baje bhetne",
    "Ram lai 2 photo pathaye",
    "Ram le 5 baje pathaye",
    "return 3 books to the library",
    "came to 4 people at dinner",
    "Remittance office at 10 baje",
    "maile 3 ota kitab kine",
    "tin hajar paanch saya",
    "das hajar ko",
    "I walked 10 thousand steps",
    "two hundred and fifty students joined",
    "about three hundred metres",
    "five thousand strong",
    "One hundred thanks",
    "paid 3 of them",
    "spent 2026 in Pokhara",
    "owe you one",
    "cost me 3 hours",
    "sold 120 copies",
    "sold 120 items",
    "sold 120 tickets",
    "cost 120 pages",
    "earned 500 points",
    "paid OTP 482913",
    "paid 482913 OTP",
    "paid PIN 4821",
    "salary OTP 482913",
    "paid 2000-10-13",
    "price 2000-10-13",
    "Rs 2000-10-13",
    "paid 2 people",
    "salary 2026 ko",
    "paid in 2025",
    "rent since 2082",
    "spent 120 minutes there",
    "spent 3 hours on it",
    "cost me 100 days",
    "fifty thousand people came",
    "two hundred times",
    "ek din",
    "paid 500 times over",
    "borrowed 3 books",
    "rent 120 din baki",
    "खर्च 100 दिन",
    "five friends and two dogs",
    "I sat ten minutes",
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
    "sugar fasting 2 days",
    "loan 5 years left",
    "rent 2 rooms",
    "Japan 123456789 trip",
    "ticket 12 rsvp",
    "meet me at 5",
    "5 baje ghar aau",
    "2 kids at home",
    "3 tickets for the bus",
    "50 pushups this morning",
    "12 rotis made today",
    "my daughter is 8 years old",
    "मेरो उमेर २८ वर्ष हो",
    "year 2082 was busy",
    "march 24 is the appointment",
    "we walked 5 km",
    "the rice bag weighs 25 kg",
    "phone-like count 98 people joined",
    "room 50 is on the second floor",
    "read page 80 tonight",
    "class 10 starts tomorrow",
    "scored 45/50 on the test",
    "45 percent of the class came",
    "paid 50 pushups as a challenge",
    "owe Hari 80 pushups",
    "3 months 45000 steps walked",
    "EMI 2 mahina 12 classes attended",
    "bill has 80 pages",
    "school fees for 3 kids",
    "2 tickets are due tomorrow",
    "the bill is due in 3 days",
    "score 80 percent on the exam",
    "march 24 due for review",
    "page 50 due for reading",
    "room 80 due for cleaning",
    "class 10 due to start",
    "score 45/50 due to practice",
    "Paid bus 27 ko ticket already.",
    "Bill says bus number 208 arrived.",
    "Rent bike 26 is still at home.",
    "Bill shows meter 478921 on the wall.",
    "Bill version 2.3 opens in Chrome.",
    "Owe 45 runs to reach the target.",
    "Paid 75 overs as a practice drill.",
    "Paid 12 cups of tea for the meeting.",
    "Bill due 12 October; mark the calendar.",
    "Paid code 607214 type gare.",
    "Bill reference 482913 is printed at top.",
    "Paid 2100 AD on the history quiz.",
    "Paid 1800 AD on the history quiz.",
    "Paid exam 78 marks on the board.",
    "Bill has 12 digits in the ID.",
    "Owe 250 runs in cricket.",
    "Loan 300 wickets is a strange record.",
    "Paid 35 goals in a FIFA challenge.",
    "Chapter 12 baki cha, aru sabai sakiyo.",
    "Bus 27 due at 5 baje.",
    "Route 32 due tomorrow in the schedule.",
    "Release 2.3 bill due for review.",
    "पृष्ठ ५० बाँकी छ पढ्न।",
    "बस नम्बर २७ बाँकी छ आउन।",
    "खर्च ७८ अंक ल्याएँ परीक्षामा।",
    "उधारो ४५ रन बाँकी छन्।",
    "rent ko room 204 safa garna parcha.",
    "paid code 482913 type gare.",
    "owe 45 runs remaining.",
    "paid 12 cups chai for everyone.",
    "baki bus 27 due cha.",
    "Rent ledger lists room 104 and room 105.",
    "Received 12 books from Doha.",
    "Sent 12 books to Arun.",
    "Our gas cylinder cost 1950 AD.",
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


LOOKALIKES = [
    "my m1 mac cost Rs 500",
    "flat is 50 m2 and rent NPR 20,000 plus Rs 500",
    "glucose [m2 glucose] 5 mmol/L",
    "[m1 phone] (m2) m3",
    "मूल्य ५०० रुपैयाँ",
]


def test_property_round_trip_and_idempotence_for_mixed_pieces() -> None:
    pieces = [text for text, _, _ in CASES] + NEVER + LOOKALIKES
    generator = random.Random(34003)
    shared = Vault()  # one vault for a whole turn, as the runtime will hold it
    for _ in range(2_000):
        chosen = generator.choices(pieces, k=generator.randint(1, 8))
        text = generator.choice((" ", "\n", ". ", ", ")).join(chosen)
        for vault in (Vault(), shared):
            if vault is shared and "[m" in text:
                continue  # after a handle is given out, the same text is taken for it
            masked = vault.mask(text)
            assert vault.unmask(masked) == text
            assert vault.mask(masked) == masked


def test_text_that_looks_like_a_handle_is_held_and_a_bare_m1_is_left_alone() -> None:
    vault = Vault(frozenset({"money"}))
    text = "my m1 mac cost Rs 500; flat 50 m2; [m1 money]; (m4); [m7]"
    masked = vault.mask(text)
    assert masked == "my m1 mac cost [m1 money]; flat 50 m2; [m2 text]; (m4); [m3 text]"
    assert vault.unmask(masked) == text
    # A later message of the same turn: the laptop is still a laptop, in the text and in a reply.
    later = vault.mask("BP 150/95 on my m1 mac, rent Rs 900")
    assert later == "BP 150/95 on my m1 mac, rent [m4 money]"
    assert vault.unmask("Your m1 mac (m1) and [m4 money], [m1], [m9 money]") == (
        "Your m1 mac (m1) and Rs 900, Rs 500, [m9 money]"
    )


def test_a_handle_given_out_is_restored_after_a_lookalike_arrives() -> None:
    vault = Vault()
    first = vault.mask("BP 150/95")
    typed = vault.mask("I typed [m1 money] and [m7 x] myself")
    assert typed == "I typed [m2 text] and [m3 text] myself"
    assert vault.unmask(typed) == "I typed [m1 money] and [m7 x] myself"
    assert vault.unmask(first) == "BP 150/95"


def test_handles_are_stable_and_read_back_only_in_brackets() -> None:
    vault = Vault()
    text = "Phone +977 9812345678 and +977 9812345678"
    masked = vault.mask(text)
    assert masked == vault.mask(text)
    assert vault.mask(masked) == masked
    handle, _, original = vault.held()[0]
    assert original == "+977 9812345678"
    for copied in (f"[{handle} phone]", f"[{handle}]"):
        assert vault.unmask(copied) == original
    assert (
        vault.unmask(f"({handle}) {handle} [m999 unknown]") == f"({handle}) {handle} [m999 unknown]"
    )


@pytest.mark.parametrize(
    ("text", "masked"),
    [
        ("चिनी २ किलो wajan 65 kg", "चिनी २ किलो wajan [m1 weight]"),
        ("rice 2 kg\nweight 65kg", "rice 2 kg\nweight [m1 weight]"),
        ("65 kg weight", "[m1 weight] weight"),
        ("72 bpm pulse, pulse was 80 bpm", "[m1 heart rate] pulse, pulse was [m2 heart rate]"),
    ],
)
def test_a_label_after_a_figure_is_not_taken_from_the_figure_it_introduces(
    text: str, masked: str
) -> None:
    vault = Vault()
    assert vault.mask(text) == masked
    assert vault.mask(masked) == masked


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
