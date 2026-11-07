"""`python -m pa_sakha_evals.plan_quality [--drafts] [--case ID]`: the planner on the deep
tier against the plan-quality cases (report 57 section 5). Calls real models: the cases are
fictional (A-15), so the free tiers that train may serve them. Run only when no tester is
talking (the free keys are the beta's). Only approved cases unless `--drafts`, whose reading
is the assistant's own look at the prompt and no bar."""

import argparse
import asyncio

from pa_sakha_core.llm.registry import load_registry
from pa_sakha_core.llm.router import Router, provider_builder
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_evals import eval_settings
from pa_sakha_evals.plan_quality.cases import load
from pa_sakha_evals.plan_quality.run import lines, run_all


async def main_async(drafts: bool, only: tuple[str, ...]) -> int:
    from pa_sakha_evals.trajectories.harness import eval_database

    settings = eval_settings()
    sessions, keyring = eval_database()
    router = Router(load_registry(settings.model_registry), settings, provider_builder(settings))
    runtime = LlmRuntime(router, sessions)
    cases = [c for c in load(drafts=drafts) if not only or c.id in only]
    readings = await run_all(runtime, sessions, keyring, cases)
    for reading in readings:
        print("\n".join(lines(reading)))
    passed = sum(not r.wrong for r in readings)
    print(f"plan quality: {passed} of {len(readings)} with nothing wrong")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_evals.plan_quality")
    parser.add_argument("--drafts", action="store_true", help="include cases not yet approved")
    parser.add_argument("--case", action="append", default=[], help="a case id; repeatable")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(main_async(args.drafts, tuple(args.case))))


if __name__ == "__main__":
    main()
