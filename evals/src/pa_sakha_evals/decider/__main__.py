"""`python -m pa_sakha_evals.decider --system null|oracle|model [--trial]`.

`model` calls the decider tier for real (provider keys needed, synthetic turns only);
`--trial` puts the tier's trial endpoints (Jev) in front, as `PA_SAKHA_MODEL_TRIALS` does.
"""

import argparse
import asyncio

from pa_sakha_core.llm.registry import load_registry
from pa_sakha_core.llm.router import Router, provider_builder
from pa_sakha_core.settings import Settings
from pa_sakha_evals.decider.cases import CASES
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
            settings = Settings(allow_training_endpoints=True, model_trials=trial)  # synthetic
            router = Router(
                load_registry(settings.model_registry), settings, provider_builder(settings)
            )
            return ModelRoutes(router.model("decider", intimate=False))


async def run(system: RouteSystem) -> None:
    report = await evaluate_routes(system, CASES)
    print(f"Decider turn routing v0, system {system.name}, {len(CASES)} turns")
    for line in report.lines():
        print(line)


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_evals.decider")
    parser.add_argument("--system", choices=["null", "oracle", "model"], default="null")
    parser.add_argument("--trial", action="store_true", help="trial endpoints in front")
    args = parser.parse_args()
    asyncio.run(run(build(args.system, args.trial)))


if __name__ == "__main__":
    main()
