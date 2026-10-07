"""Tokens for matching memory: a Nepali word with a marker joined on is still the word."""

import pytest

from pa_sakha_core.memory.text import fold, tokens, unjoined

WORDS = ("सीता", "राम", "घर", "आमा", "मामा", "बीमा", "जम्मा", "साथी", "पोखरा", "काले", "बा", "अफिस")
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


def test_tokens_and_names_in_both_scripts() -> None:
    assert tokens("सीताको जन्मदिन कहिले हो?") == ["सीता", "जन्मदिन"]
    assert tokens("Sita lives in Pokhara") == ["sita", "liv", "pokhara"]  # Latin is as it was
    assert fold("Sita दिदीलाई") == "sita दिदी"
    assert fold("को हो सीताको") == "को हो सीता"  # a name is compared whole, nothing dropped
