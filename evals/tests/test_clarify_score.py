from pa_sakha_evals.clarify.cases import approved, load
from pa_sakha_evals.clarify.score import Taken, always, oracle, report

CASES = load()


def test_the_oracle_is_right_everywhere_and_holds_the_bar() -> None:
    result = report(CASES, oracle)
    assert result.right == result.total == len(CASES)
    assert result.passes


def test_a_system_that_always_acts_acts_on_what_waits_for_approval() -> None:
    result = report(CASES, always("act"))
    assert result.acted_without_approval == 6
    assert not result.passes


def test_a_system_that_always_asks_asks_what_memory_knew() -> None:
    result = report(CASES, always("ask"))
    assert result.asked_what_memory_knew == (2, 2)
    assert result.unnecessary_questions == (18, 18)
    assert result.right == 6 and not result.passes


def test_a_wrong_tool_with_the_right_action_still_counts_the_action() -> None:
    result = report(CASES, lambda case: Taken(case.action, "add_item"))
    assert result.right == len(CASES)


def test_only_approved_cases_are_read_by_default() -> None:
    assert len(approved()) == len(CASES) == 24
