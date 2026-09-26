"""`python -m pa_sakha_evals.membench generate|run`.

`run --system full-context` calls real models (needs provider keys, spends tokens); `null` and
`oracle` are free and are what CI runs.
"""

import argparse
import asyncio

from pa_sakha_core.llm.registry import load_registry
from pa_sakha_core.llm.router import Router, provider_builder
from pa_sakha_core.settings import Settings
from pa_sakha_evals.membench.generate import SNAPSHOT, dump, generate, load
from pa_sakha_evals.membench.score import is_correct, summarize
from pa_sakha_evals.membench.systems import (
    FullContextSystem,
    MemorySystem,
    NullSystem,
    OracleSystem,
    evaluate,
)


def build(name: str, tier: str) -> MemorySystem:
    match name:
        case "null":
            return NullSystem()
        case "oracle":
            return OracleSystem()
        case "full-context":
            settings = Settings()
            router = Router(
                load_registry(settings.model_registry), settings, provider_builder(settings)
            )
            # Synthetic personas only, so a non-ZDR route is fine here (A-15).
            return FullContextSystem(router.model(tier, intimate=False))  # pyright: ignore[reportArgumentType]
        case _:
            raise SystemExit(f"unknown system {name}")


async def run(system: MemorySystem, limit: int | None) -> None:
    personas = load()[:limit]
    answers = await evaluate(system, personas)
    report = summarize([(q, is_correct(q, a)) for q, a in answers])
    print(f"SakhaMemBench v0, system {system.name}, {len(personas)} personas")
    print("\n".join(report.lines()))


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_evals.membench")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("generate", help=f"rewrite {SNAPSHOT.name} from the generator")
    runner = commands.add_parser("run", help="score a memory system")
    runner.add_argument("--system", choices=("null", "oracle", "full-context"), default="null")
    runner.add_argument("--tier", default="fast", help="registry tier for model-backed systems")
    runner.add_argument("--limit", type=int, help="first N personas only")
    args = parser.parse_args()
    if args.command == "generate":
        SNAPSHOT.write_text(dump(generate()))
        print(f"wrote {SNAPSHOT}")
    else:
        asyncio.run(run(build(args.system, args.tier), args.limit))


if __name__ == "__main__":
    main()
