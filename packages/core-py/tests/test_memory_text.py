"""Tokens for matching memory: a Nepali word with a marker joined on is still the word."""

import pytest

from pa_sakha_core.memory.text import fold, tokens, unjoined, with_relations

WORDS = (
    "सीता",
    "राम",
    "घर",
    "आमा",
    "मामा",
    "बीमा",
    "जम्मा",
    "साथी",
    "पोखरा",
    "काले",
    "बा",
    "अफिस",
    "काका",
    "काकी",
)
MARKERS = ("को", "का", "की", "लाई", "ले", "मा", "बाट", "देखि", "सम्म", "सँग", "हरू", "हरूको", "हरूलाई")


@pytest.mark.parametrize("word", WORDS)
def test_a_word_and_the_word_with_a_marker_come_out_alike(word: str) -> None:
    for marker in MARKERS:
        assert unjoined(word + marker) == unjoined(word), word + marker


def test_what_is_left_is_a_word() -> None:
    assert unjoined("सीताको") == "सीता"
    assert unjoined("साथीहरूलाई") == "साथी"
    assert unjoined("घरमा") == "घर"
    assert unjoined("आमा") == "आमा"  # one character would be left
    assert unjoined("जम्मा") == "जम्मा"  # nothing ends in a halanta before a marker
    assert unjoined("मा") == "मा"


def test_words_that_end_in_a_marker_stay_apart() -> None:
    # Uncle, aunt, maternal uncle and a name are different people: none is left as a marker.
    stems = {unjoined(w) for w in ("काका", "काकी", "काले", "मामा", "कामा")}
    assert len(stems) == 5, stems
    assert unjoined("बाले") == "बा"  # father, with a marker taken off


def test_tokens_and_names_in_both_scripts() -> None:
    assert tokens("सीताको जन्मदिन कहिले हो?") == ["सीता", "जन्मदिन"]
    assert tokens("Sita lives in Pokhara") == ["sita", "liv", "pokhara"]  # Latin is as it was
    assert fold("Sita दिदीलाई") == "sita दिदी"
    assert fold("को हो सीताको") == "को हो सीता"  # a name is compared whole, nothing dropped


def test_a_plural_in_ings_meets_its_singular() -> None:
    for word in ("morning", "evening", "meeting", "building"):
        assert tokens(word + "s") == tokens(word), word
    assert tokens("things") == ["thing"]  # nothing is left of "ings" to take off


def test_a_relation_in_nepali_is_the_relation_in_english() -> None:
    assert "brother" in with_relations(set(tokens("Mero dai ko birthday")))
    assert "brother" in with_relations(set(tokens("मेरो दाइको जन्मदिन")))
    assert "दाइ" in with_relations({"brother"})
    assert with_relations({"pokhara"}) == {"pokhara"}  # a word that is no relation is as it was


@pytest.mark.parametrize(
    ("elder", "younger"),
    [
        ("dai", "bhai"),
        ("didi", "bahini"),
        ("दाइ", "भाइ"),
        ("दिदी", "बहिनी"),
        ("bhaiya", "chhota bhai"),
    ],
)
def test_elder_and_younger_terms_stay_apart(elder: str, younger: str) -> None:
    elder_words = with_relations(set(tokens(elder)))
    younger_words = with_relations(set(tokens(younger)))
    assert elder_words.isdisjoint(set(tokens(younger)))
    assert younger_words.isdisjoint(set(tokens(elder)))
    assert (elder_words & younger_words) in ({"brother"}, {"sister"})
    assert (elder_words | younger_words) - {"chhota"} <= with_relations(elder_words & younger_words)
