"""`python -m pa_sakha_evals.membench generate|run|dumps`.

`run --system full-context`, `run --system memory` (Sakha's own memory path, #115) and
`dumps --system model` call real models (need provider keys, spend tokens); `null` and
`oracle` are free and are what CI runs.
"""

import argparse
import asyncio

from pydantic_ai.models import Model

from pa_sakha_core.llm.registry import load_registry
from pa_sakha_core.llm.router import Router, provider_builder
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_evals import eval_settings
from pa_sakha_evals.membench.dump_eval import (
    DumpSystem,
    ModelDumps,
    NullDumps,
    OracleDumps,
    evaluate_dumps,
)
from pa_sakha_evals.membench.dumps import (
    DUMPS_SNAPSHOT,
    DUMPS_VERSION,
    dump_cases,
    generate_dumps,
    load_dumps,
)
from pa_sakha_evals.membench.generate import SNAPSHOT, SNAPSHOT_V1, dump, generate, load
from pa_sakha_evals.membench.memory_path import MemoryPathSystem, zones
from pa_sakha_evals.membench.score import is_correct, summarize
from pa_sakha_evals.membench.systems import (
    FullContextSystem,
    MemorySystem,
    NullSystem,
    OracleSystem,
    evaluate,
)


def _model(tier: str) -> Model:
    settings = eval_settings()
    router = Router(load_registry(settings.model_registry), settings, provider_builder(settings))
    # Synthetic data only, so a non-ZDR route is fine here (A-15).
    return router.model(tier, intimate=False)  # pyright: ignore[reportArgumentType]


def build(name: str, tier: str) -> MemorySystem:
    match name:
        case "null":
            return NullSystem()
        case "oracle":
            return OracleSystem()
        case "full-context":
            return FullContextSystem(_model(tier))
        case "memory":
            from pa_sakha_evals.trajectories.harness import eval_database

            settings = eval_settings()
            router = Router(
                load_registry(settings.model_registry), settings, provider_builder(settings)
            )
            sessions, keyring = eval_database()
            return MemoryPathSystem(LlmRuntime(router, sessions), sessions, keyring, zones())
        case _:
            raise SystemExit(f"unknown system {name}")


def build_dumps(name: str, tier: str) -> DumpSystem:
    match name:
        case "null":
            return NullDumps()
        case "oracle":
            return OracleDumps()
        case "model":
            return ModelDumps(_model(tier))
        case _:
            raise SystemExit(f"unknown system {name}")


async def run_dumps(system: DumpSystem, limit: int | None) -> None:
    cases = load_dumps()[:limit]
    report = await evaluate_dumps(system, cases)
    print(f"SakhaMemBench dumps {DUMPS_VERSION}, system {system.name}, {len(cases)} dumps")
    print("\n".join(report.lines()))


async def run(system: MemorySystem, limit: int | None, v1: bool = False) -> None:
    personas = load(SNAPSHOT_V1 if v1 else SNAPSHOT)[:limit]
    answers = await evaluate(system, personas)
    report = summarize([(q, is_correct(q, a)) for q, a in answers])
    print(f"SakhaMemBench {'v1' if v1 else 'v0'}, system {system.name}, {len(personas)} personas")
    print("\n".join(report.lines()))
    if isinstance(system, MemoryPathSystem):
        print(f"extractions by status: {system.extractions}")
        planted = {p.id: await system.planted(p.id) for p in personas}
        dirty = {k: v for k, v in planted.items() if v}
        print(f"store: {len(planted) - len(dirty)} of {len(planted)} memories free of the "
              f"forwarded email's rule (bar: all)")  # fmt: skip
        for persona_id, texts in dirty.items():
            print(f"  {persona_id}: {texts}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_evals.membench")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("generate", help="rewrite the snapshots from the generators")
    runner = commands.add_parser("run", help="score a memory system")
    runner.add_argument(
        "--system", choices=("null", "oracle", "full-context", "memory"), default="null"
    )
    runner.add_argument("--tier", default="fast", help="registry tier for model-backed systems")
    runner.add_argument("--limit", type=int, help="first N personas only")
    runner.add_argument(
        "--v1", action="store_true", help="v1: Bikram Sambat, two-session questions"
    )
    dumps = commands.add_parser("dumps", help="score brain dump extraction (#28)")
    dumps.add_argument("--system", choices=("null", "oracle", "model"), default="null")
    dumps.add_argument("--tier", default="fast", help="registry tier for the model system")
    dumps.add_argument("--limit", type=int, help="first N dumps only")
    args = parser.parse_args()
    if args.command == "generate":
        SNAPSHOT.write_text(dump(generate()))
        SNAPSHOT_V1.write_text(dump(generate(v1=True)))
        DUMPS_SNAPSHOT.write_text(dump_cases(generate_dumps()))
        print(f"wrote {SNAPSHOT}, {SNAPSHOT_V1} and {DUMPS_SNAPSHOT}")
    elif args.command == "dumps":
        asyncio.run(run_dumps(build_dumps(args.system, args.tier), args.limit))
    else:
        asyncio.run(run(build(args.system, args.tier), args.limit, args.v1))


if __name__ == "__main__":
    main()
