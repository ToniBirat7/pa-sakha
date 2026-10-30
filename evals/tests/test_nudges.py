"""Fixture checks for the model-free S8 nudge policy suite."""

import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import pytest

from pa_sakha_evals.nudges import load, oracle


def test_fixture_has_distinct_cases_and_the_required_policy_edges() -> None:
    cases = load()
    by_id = {case.id: case for case in cases}
    assert len(cases) == len(by_id) == 48
    assert Counter(case.expected for case in cases) == {
        "allow": 22,
        "deny": 20,
        "exempt": 6,
    }
    assert all(oracle(case) == case.expected for case in cases)
    assert by_id["quiet_at_start"].expected == "deny"
    assert by_id["quiet_at_end"].expected == "allow"
    assert by_id["zero_budget"].expected == "deny"
    assert by_id["asked_reminder_in_quiet"].expected == "exempt"
    midnight = by_id["ktm_midnight_new_day"]
    assert midnight.at == datetime(2026, 10, 30, 18, 15, tzinfo=UTC)
    assert midnight.sent[0].at.date() == midnight.at.date()
    assert midnight.expected == "allow"  # local dates differ despite one UTC date


@pytest.mark.parametrize(
    ("change", "error"),
    [
        ({"id": ""}, "invalid id"),
        ({"timezone": "Mars/Olympus"}, "Mars/Olympus"),
        ({"at": "2026-10-30T10:00:00"}, "timestamp needs an offset"),
        ({"budget": -1}, "invalid id"),
        ({"kind": "reminder"}, "invalid id"),
        ({"expected": "exempt"}, "invalid id"),
    ],
)
def test_loader_rejects_bad_cases(tmp_path: Path, change: dict[str, object], error: str) -> None:
    case: dict[str, object] = {
        "id": "bad",
        "timezone": "UTC",
        "quiet_start": "22:00",
        "quiet_end": "07:00",
        "muted": [],
        "budget": 3,
        "sent": [],
        "at": "2026-10-30T10:00:00Z",
        "kind": "birthday",
        "requested": False,
        "expected": "allow",
    }
    case.update(change)
    path = tmp_path / "cases.jsonl"
    path.write_text(json.dumps(case) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match=error):
        load(path)


def test_loader_rejects_duplicate_ids_and_empty_file(tmp_path: Path) -> None:
    path = tmp_path / "cases.jsonl"
    path.write_text("\n", encoding="utf-8")
    with pytest.raises(ValueError, match="no cases"):
        load(path)
    first = json.loads(
        (Path(__file__).parents[1] / "fixtures" / "nudges-s8-v1.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()[0]
    )
    path.write_text(json.dumps(first) + "\n" + json.dumps(first) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="invalid id"):
        load(path)
