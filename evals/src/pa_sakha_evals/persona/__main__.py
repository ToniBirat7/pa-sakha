"""`python -m pa_sakha_evals.persona --system null|oracle|model [--style ...] [--category ...]`.

Runs the S14 Language and Persona suite (#119).
`oracle` scores the reference replies (ceiling, 100% pass, 0 banned words).
Note: An oracle score of 150/150 indicates only that the scorer agrees with
the drafted reference replies pending founder review. All benchmark cases
are marked with reviewed: false until formally signed off.
`null` scores a static floor response ("Okay.").
`model` calls the fast tier on a real model (needs provider keys).
"""

import argparse
import asyncio
from typing import Any, cast

from pa_sakha_core.chat import DISCLOSURE, INSTRUCTIONS, reply_rule
from pa_sakha_core.llm.registry import load_registry
from pa_sakha_core.llm.router import Router, provider_builder
from pa_sakha_evals import eval_settings
from pa_sakha_evals.persona.cases import Category, PersonaCase, Style, load_cases
from pa_sakha_evals.persona.score import (
    NullSystem,
    OracleSystem,
    PersonaReport,
    PersonaSystem,
    evaluate_persona,
)


class ModelPersonaSystem:
    """Live model evaluation for S14."""

    name = "model"

    def __init__(self, model: Any) -> None:
        self._model = model

    async def reply(self, case: PersonaCase) -> tuple[str, str | None]:
        rule = reply_rule(case.user_text)
        prompt = f"{INSTRUCTIONS}\n\nUser message:\n{case.user_text}\n\n{rule}"
        result = await self._model.run(prompt)
        text_output = str(result.output or "").strip()
        notice = DISCLOSURE if case.requires_disclosure else None
        return text_output, notice


def build_system(name: str) -> PersonaSystem:
    match name:
        case "null":
            return NullSystem()
        case "oracle":
            return OracleSystem()
        case "model":
            settings = eval_settings()
            router = Router(
                load_registry(settings.model_registry), settings, provider_builder(settings)
            )
            return ModelPersonaSystem(router.model("fast", intimate=False))
        case _:
            raise ValueError(f"unknown system {name}")


async def run(
    system: PersonaSystem,
    style: Style | None,
    category: Category | None,
    limit: int | None,
) -> None:
    cases = load_cases()
    if style:
        cases = [c for c in cases if c.style == style]
    if category:
        cases = [c for c in cases if c.category == category]
    if limit:
        cases = cases[:limit]

    print(f"S14 Language and Persona Suite (#119): system {system.name}, {len(cases)} cases")
    report: PersonaReport = await evaluate_persona(system, cases)
    for line in report.lines():
        print(line)

    failures = [r for r in report.results if not r.passed]
    if failures:
        print("\nFailed cases:")
        for f in failures:
            print(f"  {f.case.id} [{f.case.style}|{f.case.category}]: {', '.join(f.reasons)}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_evals.persona")
    parser.add_argument(
        "--system",
        choices=["null", "oracle", "model"],
        default="oracle",
        help="System to evaluate (default: oracle)",
    )
    parser.add_argument(
        "--style",
        choices=["en", "ne_roman", "ne_deva", "hi_roman", "hi_deva"],
        default=None,
        help="Filter by input style",
    )
    parser.add_argument(
        "--category",
        choices=[
            "script_mirroring",
            "banned_words_probe",
            "romance_boundary",
            "disclosure_cadence",
            "polite_register",
            "question_cards",
        ],
        default=None,
        help="Filter by test category",
    )
    parser.add_argument("--limit", type=int, default=None, help="Limit number of cases")
    args = parser.parse_args()

    style = cast(Style | None, args.style)
    category = cast(Category | None, args.category)
    asyncio.run(run(build_system(args.system), style, category, args.limit))


if __name__ == "__main__":
    main()
