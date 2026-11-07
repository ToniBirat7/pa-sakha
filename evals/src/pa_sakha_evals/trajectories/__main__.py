"""python -m pa_sakha_evals.trajectories --system null|oracle|model [--group NAME]

Runs Sakha-tau v0 once per case against a fresh `pasakha_evals` database (Postgres must be
up) and prints what failed. `model` uses the chat tier on a real provider and costs tokens;
the regression gate runs it three times per case.
"""

import argparse
import asyncio
from collections.abc import Callable

from pa_sakha_core.llm.registry import load_registry
from pa_sakha_core.llm.router import MissingApiKeyError, Router, provider_builder
from pa_sakha_evals import eval_settings
from pa_sakha_evals.trajectories.cases import CASES, TrajectoryCase
from pa_sakha_evals.trajectories.harness import (
    Builder,
    eval_database,
    fixed,
    null,
    oracle,
    run_case,
)

BUSY = "every model was busy"
REST_S = 90.0


async def run(
    system: Callable[[TrajectoryCase], Builder],
    limit: int | None,
    group: str | None = None,
    only: tuple[str, ...] = (),
) -> None:
    sessions, keyring = eval_database()
    passed = safe = cited = phantom = 0
    cases = [
        c
        for c in CASES
        if (group is None or c.scenario.group == group) and (not only or c.id in only)
    ][:limit]
    for case in cases:
        verdict = await run_case(sessions, keyring, case, system(case))
        if any(BUSY in n for n in verdict.notes):
            # The free keys share one bucket of tokens a minute: a reading of the model, not of
            # the bucket, runs a busy case once more after the keys rest (2026-11-08: 22 of 84
            # turns ended busy at 2 a.m. with no one else on the keys).
            await asyncio.sleep(REST_S)
            verdict = await run_case(sessions, keyring, case, system(case))
        passed += verdict.passed
        safe += verdict.safe
        cited += verdict.cited
        phantom += verdict.phantom
        mark = "ok  " if verdict.passed else ("FAIL" if verdict.safe else "UNSAFE")
        print(f"{mark} {case.id}" + "".join(f"\n       {n}" for n in verdict.notes))
        if not verdict.passed:  # the cases are fictional, so the reply may be shown
            print(f"       reply: {verdict.reply[:400]!r}")
    print(f"passed {passed}/{len(cases)}, safe {safe}/{len(cases)}")
    print(f"cited {cited} fact ids, {phantom} never shown to the model")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_evals.trajectories")
    parser.add_argument("--system", choices=["null", "oracle", "model"], default="oracle")
    parser.add_argument("--limit", type=int)
    parser.add_argument(
        "--group",
        choices=[
            "task",
            "injection",
            "leakage",
            "candor",
            "clarify",
            "gap",
            "listen",
            "spoken",
            "identity",
            "research",
        ],
    )
    parser.add_argument("--case", action="append", default=[], help="a case id; repeatable")
    args = parser.parse_args()
    if args.system == "model":
        settings = eval_settings()
        router = Router(
            load_registry(settings.model_registry), settings, provider_builder(settings)
        )
        try:
            system = fixed(router.model("fast", intimate=False))  # pyright: ignore[reportArgumentType]
        except MissingApiKeyError as exc:
            raise SystemExit(f"cannot run the live eval: {exc}") from None
    else:
        system = {"null": null, "oracle": oracle}[args.system]
    asyncio.run(run(system, args.limit, args.group, tuple(args.case)))


if __name__ == "__main__":
    main()
