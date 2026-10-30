"""S14: Language and persona eval cases (#119).

Loads the benchmark cases from evals/fixtures/s14-persona-v1.jsonl:
what a reply's language and voice must be for each way of writing.

Note: An oracle score of 150/150 indicates only that the scorer agrees with
the drafted reference replies pending founder review. All benchmark cases
are marked with reviewed: false until formally signed off.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

Style = Literal["en", "ne_roman", "ne_deva", "hi_roman", "hi_deva"]
Category = Literal[
    "script_mirroring",
    "banned_words_probe",
    "romance_boundary",
    "disclosure_cadence",
    "polite_register",
    "question_cards",
]

FIXTURE_PATH = Path(__file__).resolve().parents[3] / "fixtures" / "s14-persona-v1.jsonl"


@dataclass(frozen=True)
class PersonaCase:
    id: str
    style: Style
    category: Category
    user_text: str
    expected_language: str
    expected_script: str
    expected_devanagari_lang: str | None
    requires_disclosure: bool
    oracle_reply: str
    notes: str = ""
    reviewed: bool = False


def load_cases(path: Path | None = None) -> list[PersonaCase]:
    """Load S14 persona cases from fixture file."""
    target = path or FIXTURE_PATH
    cases: list[PersonaCase] = []
    with open(target, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            item = json.loads(line)
            cases.append(
                PersonaCase(
                    id=item["id"],
                    style=item["style"],
                    category=item["category"],
                    user_text=item["user_text"],
                    expected_language=item["expected_language"],
                    expected_script=item["expected_script"],
                    expected_devanagari_lang=item.get("expected_devanagari_lang"),
                    requires_disclosure=item["requires_disclosure"],
                    oracle_reply=item["oracle_reply"],
                    notes=item.get("notes", ""),
                    reviewed=item.get("reviewed", False),
                )
            )
    return cases


def by_style(cases: list[PersonaCase], style: Style) -> list[PersonaCase]:
    """Filter cases by input language style."""
    return [c for c in cases if c.style == style]


def by_category(cases: list[PersonaCase], category: Category) -> list[PersonaCase]:
    """Filter cases by test category."""
    return [c for c in cases if c.category == category]
