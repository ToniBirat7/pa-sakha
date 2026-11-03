"""`python -m pa_sakha_evals.dogfood [--persona NAME] [--route app|eval] [--days N]
--out PATH`.

Six weeks of a simulated user through the app's own code (B8, #120): Aarav, a founder-like
student and engineer (the default), Sunita, a shop owner writing in Hindi and Nepali, Maya,
a freelance designer with clients abroad, or one of the four people of the approved sheets
(prabin, anjali, dolma, sarita).
`--route app` (the default) routes exactly as daily use would: no endpoint that trains on
content unless a founder decision names it (A-92: Gemini reads dumps), and Groq on the eval
keys when `.env` names some. `--route eval`
adds the free tiers that train, as the other evals do; the scripts are fictional, so both are
allowed (A-15). Calls real models and spends free quota.
"""

import argparse
import asyncio
from pathlib import Path

from pa_sakha_core.llm.registry import load_registry
from pa_sakha_core.llm.router import Router, provider_builder
from pa_sakha_evals import eval_settings
from pa_sakha_evals.dogfood.personas import PERSONAS
from pa_sakha_evals.dogfood.run import Dogfood, RecordingRuntime


async def main_async(persona: str, route: str, days: int | None, out: Path) -> None:
    from pa_sakha_evals.trajectories.harness import eval_database

    settings = eval_settings(training=route == "eval")
    router = Router(load_registry(settings.model_registry), settings, provider_builder(settings))
    sessions, keyring = eval_database()
    sim = Dogfood(RecordingRuntime(router, sessions), sessions, keyring, PERSONAS[persona])
    try:
        report = await sim.run(days)
    finally:
        sim.save(out)
    print(f"Dogfood, {persona}, route {route}; full log in {out}")
    print("\n".join(report.lines()))


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_evals.dogfood")
    parser.add_argument("--persona", choices=sorted(PERSONAS), default="aarav")
    parser.add_argument("--route", choices=("app", "eval"), default="app")
    parser.add_argument("--days", type=int, help="stop after this many days")
    parser.add_argument("--out", type=Path, required=True, help="where the JSON log goes")
    args = parser.parse_args()
    asyncio.run(main_async(args.persona, args.route, args.days, args.out))


if __name__ == "__main__":
    main()
