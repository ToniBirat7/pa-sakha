"""`python -m pa_sakha_evals.decider --system null|oracle|model [--trial] [--set held-out]`.

`model` calls the decider tier for real (provider keys needed, synthetic turns only);
`--trial` puts the tier's trial endpoints (Jev) in front, as `PA_SAKHA_MODEL_TRIALS` does;
`--set held-out` scores the turns written after the wording was tuned on the main set.
"""

import argparse
import asyncio

from pa_sakha_core.llm.registry import load_registry
from pa_sakha_core.llm.router import Router, provider_builder
from pa_sakha_evals import eval_settings
from pa_sakha_evals.decider.cases import CASES, HELD_OUT, RouteCase
from pa_sakha_evals.decider.route_eval import (
    ModelRoutes,
    NullRoutes,
    OracleRoutes,
    RouteSystem,
    evaluate_routes,
)


def build(name: str, trial: bool) -> RouteSystem:
    match name:
        case "null":
            return NullRoutes()
        case "oracle":
            return OracleRoutes()
        case _:
            settings = eval_settings(model_trials=trial)
            router = Router(
                load_registry(settings.model_registry), settings, provider_builder(settings)
            )
            return ModelRoutes(router.model("decider", intimate=False))


async def run(system: RouteSystem, cases: list[RouteCase], name: str) -> None:
    report = await evaluate_routes(system, cases)
    print(f"Decider turn routing v0 ({name}), system {system.name}, {len(cases)} turns")
    for line in report.lines():
        print(line)
    for s in report.scored:
        if (s.probability >= 0.5) != s.case.needs_agent:
            print(f"  wrong ({'agent' if s.case.needs_agent else 'fast'}): {s.case.text}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_evals.decider")
    parser.add_argument("--system", choices=["null", "oracle", "model"], default="null")
    parser.add_argument("--trial", action="store_true", help="trial endpoints in front")
    parser.add_argument("--set", choices=["main", "held-out"], default="main", dest="cases")
    args = parser.parse_args()
    cases = HELD_OUT if args.cases == "held-out" else CASES
    asyncio.run(run(build(args.system, args.trial), cases, args.cases))


if __name__ == "__main__":
    main()
