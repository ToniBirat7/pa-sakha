"""`python -m pa_sakha_evals.plans --system fallback|model [--out PATH]`.

Puts the 30 morning scenarios to the app's morning plan (S6). `fallback` asks no model: it is
the plan the app makes when no model answers, so it costs nothing and is the floor a model
has to beat. `model` calls the fast tier for real (provider keys needed; the scenarios are
synthetic, so the free tiers that train may serve them, A-15).
"""

import argparse
import asyncio
import json
from pathlib import Path

from pydantic_ai.models import Model

from pa_sakha_core.llm.registry import Endpoint, load_registry
from pa_sakha_core.llm.router import MissingApiKeyError, Router, provider_builder
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_evals import eval_settings
from pa_sakha_evals.plans.cases import load
from pa_sakha_evals.plans.run import Planned, lines, plan


def no_model(endpoint: Endpoint) -> Model:
    raise MissingApiKeyError(endpoint.provider)


async def planned(system: str) -> list[Planned]:
    from pa_sakha_evals.trajectories.harness import eval_database

    settings = eval_settings()
    build = no_model if system == "fallback" else provider_builder(settings)
    sessions, keyring = eval_database()
    runtime = LlmRuntime(Router(load_registry(settings.model_registry), settings, build), sessions)
    return [await plan(runtime, sessions, keyring, scenario) for scenario in load()]


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_evals.plans")
    parser.add_argument("--system", choices=("fallback", "model"), default="fallback")
    parser.add_argument("--out", type=Path, help="where the plans go, as JSON")
    args = parser.parse_args()
    plans = asyncio.run(planned(args.system))
    print(f"Morning plans (S6), system {args.system}, {len(plans)} scenarios")
    print("\n".join(lines(plans)))
    if args.out is not None:
        rows = [
            {
                "id": p.scenario.id, "picks": p.picks, "why": p.why, "reference": p.wanted,
                "status": p.scenario.reference.status, "broken": p.broken,
                "model": p.model,
            }
            for p in plans
        ]  # fmt: skip
        args.out.write_text(json.dumps(rows, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
