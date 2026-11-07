"""The planner's plan-quality drafts hold together, and what they say no card may ask is what
the planner's code refuses (report 57 section 5)."""

from pa_sakha_core.chat import language_of
from pa_sakha_core.planner import never_asked
from pa_sakha_evals.dogfood.sheets import sheets
from pa_sakha_evals.plan_quality.cases import load
from pa_sakha_evals.plan_quality.run import same


def test_ten_drafts_from_the_four_sheets_with_one_gating_question_each() -> None:
    cases = load(drafts=True)
    assert len(cases) == 10 and len({c.id for c in cases}) == 10
    assert load() == []  # none is scored before the founder approves it
    assert {c.persona for c in cases} == set(sheets())
    for case in cases:
        assert case.memory and case.assumptions and case.never_ask
        assert sum(a.gating for a in case.worth_asking) == 1, case.id
        assert case.id.startswith(case.persona)


def test_code_refuses_every_never_ask_and_lets_every_question_worth_asking_stand() -> None:
    for case in load(drafts=True):
        for question in case.never_ask:
            assert never_asked(question), (case.id, question)
        for ask in case.worth_asking:
            assert not never_asked(ask.text), (case.id, ask.text)


def test_a_case_is_written_as_its_style_says() -> None:
    for case in load(drafts=True):
        wrote = language_of(case.said)
        if case.style == "ne_deva":
            assert "Devanagari" in wrote, case.id
        elif case.style == "en":
            assert wrote == "English", case.id


def test_the_grader_knows_each_reference_and_never_mistakes_one_for_another() -> None:
    for case in load(drafts=True):
        for ask in (*case.worth_asking, *case.answered_by_memory):
            assert same(ask.text, ask), (case.id, ask.text)
        for ask in case.worth_asking:
            for known in case.answered_by_memory:
                assert not same(ask.text, known), (case.id, ask.text, known.text)
