"""A spoken answer matched to a card's option on the server (pa_sakha_core.spoken)."""

from pa_sakha_core.spoken import spoken_choice

TWO = ["The dentist on Tuesday", "The review with Prakash"]
FIVE = [
    "Morning walk",
    "Pay electricity bill",
    "Call Sita didi",
    "Finish grant report",
    "Buy vegetables",
]
NEPALI = ["मंगलबार दाँतको डाक्टर", "प्रकाशसँग समीक्षा बैठक"]


def test_a_position_in_three_scripts_picks_the_option() -> None:
    for said in (
        "1",
        "one",
        "first",
        "the first one",
        "option 1",
        "pahilo",
        "pahilo wota",
        "पहिलो",
        "एक",
    ):
        assert spoken_choice(said, TWO) == TWO[0], said
    for said in ("2", "two", "the second", "number two", "dosro", "dui number", "दोस्रो", "नम्बर २"):
        assert spoken_choice(said, TWO) == TWO[1], said
    assert spoken_choice("please pick the third one", FIVE) == FIVE[2]
    assert spoken_choice("chautho", FIVE) == FIVE[3]
    assert spoken_choice("पाँचौं", FIVE) == FIVE[4]
    assert spoken_choice("the last one", FIVE) == FIVE[4]
    assert spoken_choice("antim", TWO) == TWO[1]
    assert spoken_choice("third", TWO) is None  # no third option


def test_an_options_own_words_pick_it_across_scripts() -> None:
    assert spoken_choice("The review with Prakash.", TWO) == TWO[1]
    assert spoken_choice("Prakash", TWO) == TWO[1]
    assert spoken_choice("the dentist", TWO) == TWO[0]
    assert spoken_choice("प्रकाश", TWO) == TWO[1]  # Devanagari for a Latin option
    assert spoken_choice("prakash", NEPALI) == NEPALI[1]  # Latin for a Devanagari one
    assert spoken_choice("prakash ra sita", NEPALI) is None  # a name the option has not
    assert spoken_choice("Sita didi lai call", FIVE) == FIVE[2]
    assert spoken_choice("the one with the bill", FIVE) == FIVE[1]


def test_nothing_or_more_than_one_picks_nothing() -> None:
    assert spoken_choice("", TWO) is None
    assert spoken_choice("hmm, let me think", TWO) is None
    assert spoken_choice("the", TWO) is None
    assert spoken_choice("the one", TWO) is None
    assert spoken_choice("not now", ["No", "Yes"]) is None  # "No" is not inside "not now"
    assert spoken_choice("yes", TWO) is None  # a yes picks only on a card with one option
    assert spoken_choice("yes", ["Keep it"]) == "Keep it"
    assert spoken_choice("हुन्छ", ["Keep it"]) == "Keep it"
    assert spoken_choice("anything", []) is None
