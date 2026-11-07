"""The front eval's grading, with no model (`pa_sakha_evals.front`)."""

from pa_sakha_core.front import NOTES, brain_answer, landed
from pa_sakha_evals.front import CASES, Heard, Turn, grade, script_of


def test_each_status_but_done_carries_its_note() -> None:
    assert brain_answer("Done.") == {"status": "done", "say": "Done."}
    held = brain_answer("Busy.", "held")
    assert held == {"status": "held", "say": "Busy.", "note": NOTES["held"]}
    assert brain_answer("On it.", "working")["note"] == NOTES["working"]
    assert brain_answer("Sorry.", "failed")["note"] == NOTES["failed"]
    assert landed("Added: buy milk.").startswith("[sakha:") and landed("x").endswith("x]")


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
