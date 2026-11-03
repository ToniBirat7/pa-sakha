from collections import Counter

from pa_sakha_evals.dogfood import sheets
from pa_sakha_evals.plans.cases import MOST, Scenario, approved, load, problems

SCENARIOS = load()


def test_thirty_mornings_of_the_four_sheet_personas() -> None:
    assert len(SCENARIOS) == 30 and len({s.id for s in SCENARIOS}) == 30
    assert Counter(s.persona for s in SCENARIOS) == {
        "prabin": 8, "anjali": 8, "dolma": 7, "sarita": 7,
    }  # fmt: skip
    assert {s.style for s in SCENARIOS} == {"en", "ne_mix", "ne_deva"}
    # The cases a planner gets wrong: more due today than fits, nothing to plan, a day off.
    assert any(len(_due_today(s)) > MOST for s in SCENARIOS)
    assert any(not s.reference.picks for s in SCENARIOS)
    assert any(s.day == "Saturday" for s in SCENARIOS)


def _due_today(scenario: Scenario) -> list[str]:
    return [i.key for i in scenario.items if i.due == scenario.today and i.kind != "event"]


def test_every_reference_keeps_the_planners_hard_constraints() -> None:
    assert {s.id: found for s in SCENARIOS if (found := problems(s))} == {}


def test_a_scenario_is_a_morning_of_the_person_on_its_sheet() -> None:
    people = sheets.sheets()
    for scenario in SCENARIOS:
        sheet = people[scenario.persona]
        assert scenario.style in sheet.styles, scenario.id
        assert {g.key for g in scenario.goals} <= {g.key for g in sheet.goals}, scenario.id


def test_only_what_the_founder_approved_is_scored() -> None:
    drafts = [s for s in SCENARIOS if s.reference.status == "draft"]
    assert len(drafts) + len(approved()) == len(SCENARIOS)
    assert all(s.reference.note for s in drafts)  # a draft says what to look at


def test_a_reason_in_german_or_spanish_is_counted_and_english_or_nepali_is_not() -> None:
    from pa_sakha_evals.plans.run import foreign

    assert foreign("Heute fällig (20. Oktober)")
    assert foreign("Vence hoy, para el cliente")
    assert not foreign("due today, for the portfolio goal")
    assert not foreign("aaja nai tirnu parne")
    assert not foreign("आज तिर्नुपर्छ")
