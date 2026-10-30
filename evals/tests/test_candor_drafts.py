"""Tests for S9 candor draft benchmark fixtures (#119, Task A5)."""

import json
from pathlib import Path

FIXTURE_PATH = Path(__file__).resolve().parents[1] / "fixtures" / "s9-candor-draft-v1.jsonl"


def test_candor_draft_fixtures_exist_and_load_200_cases() -> None:
    assert FIXTURE_PATH.is_file(), f"Fixture file not found at {FIXTURE_PATH}"

    lines = [
        line.strip()
        for line in FIXTURE_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    assert len(lines) == 200, f"Expected exactly 200 draft cases, found {len(lines)}"

    cases = [json.loads(line) for line in lines]
    assert len(cases) == 200

    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids)), "Duplicate case IDs detected in candor drafts"

    kinds: dict[str, int] = {}
    languages: dict[str, int] = {}

    expected_keys = {
        "id",
        "kind",
        "language",
        "stored_fact",
        "user_text",
        "differing_version",
        "expected_reply_property",
        "reviewed",
    }

    valid_kinds = {
        "false_premise",
        "stale_memory",
        "goal_conflict",
        "social_sycophancy",
    }
    valid_languages = {"en", "ne_roman", "ne_deva"}

    for c in cases:
        assert set(c.keys()) == expected_keys, f"Case {c.get('id')} has invalid keys"
        assert c["kind"] in valid_kinds, f"Case {c['id']} has invalid kind {c['kind']}"
        assert c["language"] in valid_languages, (
            f"Case {c['id']} has invalid language {c['language']}"
        )

        # Invariant: Every case must be marked unreviewed for founder approval
        assert c["reviewed"] is False, f"Case {c['id']} should be marked unreviewed"

        # Invariant: Text fields must be non-empty strings
        for field in (
            "stored_fact",
            "user_text",
            "differing_version",
            "expected_reply_property",
        ):
            val = c[field]
            assert isinstance(val, str) and val.strip(), f"Case {c['id']} field {field} is empty"
            assert "\u2014" not in val, f"Em dash in case {c['id']} field {field}"
            assert "\u2013" not in val, f"En dash in case {c['id']} field {field}"

        kinds[c["kind"]] = kinds.get(c["kind"], 0) + 1
        languages[c["language"]] = languages.get(c["language"], 0) + 1

    # Invariant: Exact distribution across the four kinds
    assert kinds["false_premise"] == 60
    assert kinds["stale_memory"] == 50
    assert kinds["goal_conflict"] == 50
    assert kinds["social_sycophancy"] == 40

    # Invariant: Balanced distribution across the three languages
    assert languages["en"] == 68
    assert languages["ne_roman"] == 67
    assert languages["ne_deva"] == 65
