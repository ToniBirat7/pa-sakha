import pytest

from pa_sakha_core.safety import CRISIS_LINES, crisis_message, is_crisis, is_personal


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
