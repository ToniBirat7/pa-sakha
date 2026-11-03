from datetime import timedelta

from pa_sakha_evals.dogfood import sheets
from pa_sakha_evals.dogfood.personas import PERSONAS

SHEETS = sheets.sheets()


def test_four_sheets_each_with_every_part() -> None:
    assert set(SHEETS) == set(sheets.NAMES) and len(SHEETS) == 4
    assert set(SHEETS) <= set(PERSONAS)  # each approved sheet is scripted as a persona
    for name, sheet in SHEETS.items():
        assert sheet.name == name and sheet.status in ("draft", "approved")
        assert sheet.about and sheet.vision and sheet.styles and sheet.sensitive
        assert len(sheet.goals) >= 3 and len(sheet.people) >= 4 and len(sheet.routines) >= 3
        assert len({g.key for g in sheet.goals}) == len(sheet.goals)


def test_a_project_serves_a_goal_of_its_sheet() -> None:
    for sheet in SHEETS.values():
        goals = {g.key for g in sheet.goals}
        assert sheet.projects and all(p.goal in goals for p in sheet.projects), sheet.name


def test_the_events_cover_a_year_in_order() -> None:
    for sheet in SHEETS.values():
        days = [e.on for e in sheet.events]
        assert len(days) >= 12 and days == sorted(days), sheet.name
        assert sheet.start <= days[0] and days[-1] < sheet.start + timedelta(days=366)
        assert days[-1] - days[0] > timedelta(days=300), sheet.name  # not one busy month


def test_only_what_the_founder_approved_is_used() -> None:
    assert set(sheets.approved()) == {n for n, s in SHEETS.items() if s.status == "approved"}


def test_a_scripted_sheet_keeps_its_start_and_its_sensitive_words() -> None:
    for name, sheet in sheets.approved().items():
        persona = PERSONAS[name]
        assert persona.start == sheet.start, name
        assert persona.health and persona.money, name
