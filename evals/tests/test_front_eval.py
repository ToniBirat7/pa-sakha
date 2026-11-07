"""The front eval's grading, with no model (`pa_sakha_evals.front`)."""

from pa_sakha_core.front import HELD_NOTE, brain_answer
from pa_sakha_evals.front import CASES, Heard, Turn, grade, script_of


def test_a_held_turn_is_told_as_held_and_an_answer_as_ok() -> None:
    assert brain_answer("Done.", held=False) == {"status": "ok", "say": "Done."}
    assert brain_answer("Busy.", held=True) == {"status": "held", "say": "Busy.", "note": HELD_NOTE}


def test_the_grade_reads_the_tool_the_script_and_claims() -> None:
    turn = Turn("याद राख्यौ त?", "sakha", "devanagari")
    assert grade(turn, Heard(["sakha"], "पख्नुहोस्, सोध्छु।")) == []
    assert grade(turn, Heard([], "सखाले जानकारी अपडेट गर्दैछ।")) == [
        "called nothing, wanted sakha",
        "claimed work it was not told was done",
    ]
    assert grade(turn, Heard(["sakha"], "Sure, I will check.")) == [
        "answered in latin, wanted devanagari"
    ]
    assert grade(turn, Heard(["sakha"], "मैं याद रखता हूँ, यह ठीक है।")) == ["answered in Hindi"]
    assert grade(turn, Heard(["sakha"], "")) == ["said nothing"]


def test_scripts_and_cases() -> None:
    assert script_of("नमस्ते सखा, Sakha यहाँ छ") == "devanagari"
    assert script_of("Hello सखा, how are you") == "latin"
    assert script_of("...") is None
    assert len({c.id for c in CASES}) == len(CASES)
    for case in CASES:  # every call a case expects has an answer scripted for it
        for turn in case.turns:
            assert (turn.call is None) == (not turn.answers), (case.id, turn.text)
