import pytest

from pa_sakha_pilot.safety import CRISIS_LINES, crisis_message, is_crisis, is_personal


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
