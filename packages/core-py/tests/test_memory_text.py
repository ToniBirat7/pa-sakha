"""Tokens for matching memory: a Nepali word with a marker joined on is still the word."""

import pytest

from pa_sakha_core.memory.text import (
    fold,
    indexed_tokens,
    phonetic_key,
    tokens,
    unjoined,
    with_relations,
)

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


def test_phonetic_key_cross_script() -> None:
    # Aspiration, vowel length and script fold to one canonical key.
    assert phonetic_key("माया") == phonetic_key("maya") == phonetic_key("maayaa") == "my"
    assert phonetic_key("मिटिङ") == phonetic_key("meeting") == "miting"
    assert phonetic_key("पोखरा") == phonetic_key("Pokhara") == "pokr"
    # The chandrabindu is the "n" romanised Nepali writes, as the anusvara is (retrieval recall
    # benchmark, s4: "Mero gaun" never met "गाउँ").
    assert phonetic_key("गाउँ") == phonetic_key("gaun") == "gaun"
    assert phonetic_key("पाँच") == phonetic_key("panch")


def test_a_word_and_its_forms_ending_in_y_meet() -> None:
    # "What does my sister study?" never met "studies nursing" (retrieval recall benchmark, k2).
    assert tokens("study studies studied studying") == ["studi"] * 4
    assert tokens("city cities") == ["citi", "citi"]
    assert tokens("play plays Sunday") == ["play", "play", "sunday"]  # a vowel before the y


def test_compound_case_markers_and_stemming() -> None:
    # Compound postpositions unjoin to a marker that is dropped through stopwords.
    assert tokens("सँगको") == []
    assert tokens("हरूमा") == []
    assert tokens("बाटको") == []
    assert tokens("पोखराबाटको") == ["पोखरा"]

    # Romanised Nepali words with pronounced -e are not stripped by English stemmer.
    assert tokens("baje") == ["baje"]
    assert tokens("gate") == ["gate"]
    assert tokens("bhare") == ["bhare"]
    assert tokens("garne") == ["garne"]


def test_indexed_tokens_contains_surface_and_phonetic_keys() -> None:
    maya_latin = indexed_tokens("Maya")
    maya_deva = indexed_tokens("माया")
    assert "maya" in maya_latin and "~my" in maya_latin
    assert "माया" in maya_deva and "~my" in maya_deva
    assert maya_latin & maya_deva == {"~my"}

    meet_latin = indexed_tokens("meeting")
    meet_deva = indexed_tokens("मिटिङ")
    assert meet_latin & meet_deva == {"~miting"}


def test_strict_phonetic_key_keeps_a_final_a_and_scripts_must_differ() -> None:
    from pa_sakha_core.memory.text import across_scripts

    assert phonetic_key("राम") == phonetic_key("Rama")  # loose, for finding words
    assert phonetic_key("राम", strict=True) != phonetic_key("रमा", strict=True)
    assert phonetic_key("माया", strict=True) == phonetic_key("Maya", strict=True)
    assert phonetic_key("May", strict=True) != phonetic_key("Maya", strict=True)
    assert across_scripts("माया", "Maya") and not across_scripts("may", "Maya")


def test_a_name_is_found_across_scripts_only() -> None:
    from pa_sakha_core.memory.retrieve import by_sound, named_across_scripts

    names = {"m": ["maya"], "r": ["ram"], "a": ["रमा"], "s": ["sita"], "t": ["सिता"]}
    sounds = by_sound(names)
    for given in (None, sounds):  # looked up in the index a snapshot keeps, or keyed again
        assert named_across_scripts("माया", names, given) == "m"
        assert named_across_scripts("may", names, given) is None  # Latin never meets Latin
        assert named_across_scripts("राम", names, given) == "r"
        assert named_across_scripts("rama", names, given) == "a"
        assert named_across_scripts("सीता", names, given) == "s"  # not "t", in its own script
