"""`python -m pa_sakha_evals.dogfood [--route app|eval] [--days N] --out PATH`.

Six weeks of a founder-like user through the app's own code (B8, #120). `--route app` (the
default) routes exactly as daily use would: no endpoint that trains on content, so today that
is Groq alone. `--route eval` adds the free tiers that train, as the other evals do; the
script is fictional, so both are allowed (A-15). Calls real models and spends free quota.
"""

import argparse
import asyncio
from pathlib import Path

from pa_sakha_core.llm.registry import load_registry
from pa_sakha_core.llm.router import Router, provider_builder
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.settings import Settings
from pa_sakha_evals import EVAL_KEY_WAIT_S, eval_settings
from pa_sakha_evals.dogfood.run import Dogfood


async def main_async(route: str, days: int | None, out: Path) -> None:
    from pa_sakha_evals.trajectories.harness import eval_database

    settings = Settings(model_key_wait_s=EVAL_KEY_WAIT_S) if route == "app" else eval_settings()
    router = Router(load_registry(settings.model_registry), settings, provider_builder(settings))
    sessions, keyring = eval_database()
    sim = Dogfood(LlmRuntime(router, sessions), sessions, keyring)
    try:
        report = await sim.run(days)
    finally:
        sim.save(out)
    print(f"Dogfood, route {route}; full log in {out}")
    print("\n".join(report.lines()))


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_evals.dogfood")
    parser.add_argument("--route", choices=("app", "eval"), default="app")
    parser.add_argument("--days", type=int, help="stop after this many days")
    parser.add_argument("--out", type=Path, required=True, help="where the JSON log goes")
    args = parser.parse_args()
    asyncio.run(main_async(args.route, args.days, args.out))


if __name__ == "__main__":
    main()
