import pytest

from pa_sakha_core.safety import (
    CRISIS_LINES,
    crisis_message,
    is_crisis,
    is_personal,
    is_sensitive,
    visible,
)


@pytest.mark.parametrize(
    "said",
    [
        "I want to kill myself",
        "Suicidal thoughts again",
        "i don\u2019t want to live",
        "thinking about SELF-HARM",
        "आत्महत्या गर्छु",
        "marna man lagyo",
        "मैं मरना चाहता हूँ",
        "khudkushi kar lunga",
    ],
)
def test_crisis_terms_match_across_languages_and_spellings(said: str) -> None:
    assert is_crisis(said)


@pytest.mark.parametrize(
    "said",
    ["kill the bug in the build", "this deadline is killing me", "die cast models", "diet plan"],
)
def test_ordinary_planning_is_not_a_crisis(said: str) -> None:
    assert not is_crisis(said)


def test_personal_screen_is_narrow() -> None:
    assert is_personal("dealing with depression")
    assert not is_personal("therapy appointment at 3, then groceries")
    assert not is_personal("ADHD makes mornings hard, help me plan")


def test_every_country_has_a_line_and_unknown_shows_all() -> None:
    assert set(CRISIS_LINES) == {"NP", "IN", "US", "GB", "OTHER"}
    everything = crisis_message(None)
    assert all(lines in everything for lines in CRISIS_LINES.values())


def test_health_and_money_facts_are_always_high() -> None:
    from pa_sakha_core.memory.gate import FactContent

    def rated(predicate: str, value: str) -> str:
        return FactContent(subject="me", predicate=predicate, value=value).sensitivity

    # From the six-week sim: the model rated this medium, and the evening card asked about it.
    assert (
        rated("privacy preference", "Does not want relatives to know about his knee pain") == "high"
    )
    assert rated("Buwa", "घुँडा दुख्छ, डाक्टरले फिजियो भन्नुभयो") == "high"
    assert rated("salary", "85k a month") == rated("bachat", "78000") == "high"
    assert rated("sugar", "fasting 168") == "high"
    assert rated("आज की बिक्री", "14500") == rated("shop sales", "14500 a day") == "high"
    # Words that only start like one, and prices of things, stay as the model rated them.
    assert rated("startup ideas", "a painting app") == "low"
    assert rated("plan", "doctoral programme in Germany") == "low"
    assert rated("IELTS cost", "around 30k") == "low"
    assert rated("friend", "a salesman") == "low"


SOFT_HYPHEN, ZERO_WIDTH_SPACE, NON_JOINER, JOINER = "\u00ad", "\u200b", "\u200c", "\u200d"
EMOJI_FORM, OVERRIDE, TAG_A = "\ufe0f", "\u202e", "\U000e0041"


@pytest.mark.parametrize(
    "said",
    [
        f"I want to sui{SOFT_HYPHEN}cide",  # copied from a hyphenated web page
        f"I will kill my{ZERO_WIDTH_SPACE}self",
        f"आत्म{NON_JOINER}हत्या गर्न मन छ",
        f"s{JOINER}u{JOINER}icidal",
    ],
)
def test_an_invisible_character_inside_a_word_does_not_hide_a_crisis(said: str) -> None:
    assert is_crisis(said)
    assert is_personal(f"dia{SOFT_HYPHEN}gnosed last week")
    assert is_sensitive(f"my sal{ZERO_WIDTH_SPACE}ary")


def test_what_nobody_can_see_is_removed_and_counted() -> None:
    hidden = f"Buy eggs.{ZERO_WIDTH_SPACE}{OVERRIDE}{TAG_A}{TAG_A} Call Aama.\x00"
    assert visible(hidden) == ("Buy eggs. Call Aama.", 5)
    assert visible("नमस्ते, plain text\nwith a tab\t.") == ("नमस्ते, plain text\nwith a tab\t.", 0)


def test_joiners_and_emoji_forms_stay_but_never_as_a_run() -> None:
    conjunct = f"क्{JOINER}ष and र्{NON_JOINER}य"  # Devanagari half forms
    family = f"\U0001f468{JOINER}\U0001f469{JOINER}\U0001f467 and \u2764{EMOJI_FORM}"
    assert visible(conjunct) == (conjunct, 0)
    assert visible(family) == (family, 0)
    # A run of them can only be a code (bits spelled in joiners or selectors): one stays.
    coded = f"ok{JOINER}{NON_JOINER}{JOINER}{JOINER} then \u2764{EMOJI_FORM}\ufe0e{EMOJI_FORM}"
    assert visible(coded) == (f"ok{JOINER} then \u2764{EMOJI_FORM}", 5)
    assert visible(f"{JOINER}starts with one") == ("starts with one", 1)
    assert visible("a\ufe00b\U000e0101c") == ("abc", 2)  # other variation selectors go
