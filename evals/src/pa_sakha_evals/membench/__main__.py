"""`python -m pa_sakha_evals.membench generate|run|dumps`.

`run --system full-context`, `run --system memory` (Sakha's own memory path, #115) and
`dumps --system model` call real models (need provider keys, spend tokens); `null` and
`oracle` are free and are what CI runs.
"""

import argparse
import asyncio
import math
import time
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime

from pydantic_ai.models import Model

from pa_sakha_core.dump.schema import DumpExtraction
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
    FOLLOWUPS_SNAPSHOT,
    FOLLOWUPS_VERSION,
    SPOKEN_SNAPSHOT,
    SPOKEN_VERSION,
    DumpCase,
    dump_cases,
    generate_dumps,
    generate_followups,
    load_dumps,
)
from pa_sakha_evals.membench.episodes import (
    EPISODES_SNAPSHOT,
    EPISODES_VERSION,
    dump_episodes,
    generate_episodes,
    load_episodes,
)
from pa_sakha_evals.membench.generate import SNAPSHOT, SNAPSHOT_V1, dump, generate, load
from pa_sakha_evals.membench.memory_path import MemoryPathSystem, Stages, without_daily_caps, zones
from pa_sakha_evals.membench.model import Question
from pa_sakha_evals.membench.score import is_correct, summarize
from pa_sakha_evals.membench.systems import (
    FullContextSystem,
    MemorySystem,
    NullSystem,
    OracleSystem,
)


def _progress(message: str) -> None:
    print(f"{datetime.now().astimezone():%H:%M:%S} {message}", flush=True)


def _model(tier: str, endpoint: str | None = None) -> Model:
    """The tier's chain, or one named endpoint of the registry on its own (to measure a model
    before it leads a chain)."""
    settings = eval_settings()
    registry = load_registry(settings.model_registry)
    if endpoint is not None:
        if endpoint not in registry.endpoints:
            raise SystemExit(
                f"no endpoint {endpoint}; the registry has {sorted(registry.endpoints)}"
            )
        return provider_builder(settings)(registry.endpoints[endpoint])
    router = Router(registry, settings, provider_builder(settings))
    # Synthetic data only, so a non-ZDR route is fine here (A-15).
    return router.model(tier, intimate=False)  # pyright: ignore[reportArgumentType]


def build(name: str, tier: str, weekly: bool = False) -> MemorySystem:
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
            registry = without_daily_caps(load_registry(settings.model_registry))
            router = Router(registry, settings, provider_builder(settings))
            sessions, keyring = eval_database()
            runtime = LlmRuntime(router, sessions)
            return MemoryPathSystem(runtime, sessions, keyring, zones(), weekly=weekly)
        case _:
            raise SystemExit(f"unknown system {name}")


def build_dumps(name: str, tier: str, endpoint: str | None = None) -> DumpSystem:
    match name:
        case "null":
            return NullDumps()
        case "oracle":
            return OracleDumps()
        case "model":
            return ModelDumps(_model(tier, endpoint))
        case _:
            raise SystemExit(f"unknown system {name}")


class Tolerant:
    """A dump system whose failed cases count as empty extractions, as the app stores
    nothing for a failed dump, so one exhausted quota does not end the run."""

    def __init__(self, system: DumpSystem) -> None:
        self.inner, self.name, self.failed = system, system.name, 0

    async def extract(self, case: DumpCase) -> DumpExtraction:
        from pa_sakha_evals.trajectories.harness import MODEL_FAILURES

        try:
            return await self.inner.extract(case)
        except MODEL_FAILURES:
            self.failed += 1
            return DumpExtraction()


async def run_dumps(
    system: DumpSystem, limit: int | None, followups: bool = False, show: bool = False,
    episodes: bool = False, spoken: bool = False,
) -> None:  # fmt: skip
    snapshot = SPOKEN_SNAPSHOT if spoken else FOLLOWUPS_SNAPSHOT if followups else DUMPS_SNAPSHOT
    cases: Sequence[DumpCase] = load_episodes() if episodes else load_dumps(snapshot)
    cases = cases[:limit]
    missed: list[str] | None = [] if show else None
    tolerant = Tolerant(system)
    report = await evaluate_dumps(tolerant, cases, missed)
    track = f"follow-ups {FOLLOWUPS_VERSION}" if followups else f"dumps {DUMPS_VERSION}"
    track = f"episodes {EPISODES_VERSION}" if episodes else track
    track = f"spoken {SPOKEN_VERSION}" if spoken else track
    print(f"SakhaMemBench {track}, system {system.name}, {len(cases)} dumps")
    print("\n".join(report.lines()))
    if tolerant.failed:
        print(f"{tolerant.failed} dumps got no model answer (scored as storing nothing)")
    if missed:
        print("\n".join(["", "Misses:", *missed]))


def stage_lines(stages: Mapping[str, Stages]) -> str:
    """How many questions with an answer to keep got through each stage, and where the wrong
    ones were lost (M5)."""
    n = len(stages)
    each = ", ".join(
        f"{name} {sum(getattr(s, name) for s in stages.values())}"
        for name in ("stored", "retrieved", "cited", "correct")
    )
    lost = Counter(s.lost for s in stages.values() if not s.correct)
    where = ", ".join(f"{k} {v}" for k, v in sorted(lost.items())) or "none"
    return f"stages of {n} questions with an answer to keep: {each}; wrong ones lost: {where}"


async def run(
    system: MemorySystem,
    limit: int | None,
    v1: bool = False,
    days: int = 0,
    lines: int = 3,
    show: bool = False,
    deadline_minutes: float | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> bool:
    deadline_at = clock() + deadline_minutes * 60 if deadline_minutes is not None else None
    if days:  # a long v1 history, generated rather than snapshotted
        personas = generate(v1=True, diary_days=days, diary_lines=lines)[:limit]
    else:
        personas = load(SNAPSHOT_V1 if v1 else SNAPSHOT)[:limit]
    chars = sum(len(t.text) for p in personas for s in p.sessions for t in s.turns)
    print(f"{len(personas)} personas, {chars // max(len(personas), 1):,} characters each")
    answers: list[tuple[Question, str]] = []
    completed_personas = personas[:0]
    cut = False
    for persona in personas:
        if deadline_at is not None and clock() >= deadline_at:
            cut = True
            break
        if isinstance(system, MemoryPathSystem):
            await system.ingest(
                persona.id,
                persona.sessions,
                deadline_at=deadline_at,
                clock=clock,
                progress=_progress,
            )
            if system.cut_at_deadline:
                cut = True
                break
        else:
            await system.ingest(persona.id, persona.sessions)
        completed_personas.append(persona)
        for question in persona.questions:
            if deadline_at is not None and clock() >= deadline_at:
                cut = True
                break
            started = clock()
            held_before = system.unanswered if isinstance(system, MemoryPathSystem) else 0
            answer = await system.answer(persona.id, question)
            answers.append((question, answer))
            held = isinstance(system, MemoryPathSystem) and system.unanswered > held_before
            _progress(f"{persona.id} question {question.id}: {clock() - started:.1f}s, "
                      f"{'held' if held else 'answered'}")  # fmt: skip
        if cut:
            break
    report = summarize([(q, is_correct(q, a)) for q, a in answers])
    print(f"SakhaMemBench {'v1' if v1 else 'v0'}, system {system.name}, {len(personas)} personas")
    print("\n".join(report.lines()))
    if cut:
        not_reached = sum(len(p.questions) for p in personas) - len(answers)
        print(f"run cut at deadline ({deadline_minutes:g} minutes)")
        print(f"questions not reached: {not_reached}")
    if show:  # synthetic personas only: the answers hold nothing real
        print("\nMisses:")
        for q, a in answers:
            if not is_correct(q, a):
                want = "an abstention" if q.abstain else " | ".join(q.accept) or "nothing leaked"
                print(f"- {q.category} {q.id}: {q.text!r} wanted {want}; got {a[:240]!r}")
                if isinstance(system, MemoryPathSystem) and q.accept:
                    held = await system.holds(q.id.rsplit("-q", 1)[0], list(q.accept))
                    print(f"    memory holds: {held or 'nothing with the answer'}")
                    kept = await system.items(q.id.rsplit("-q", 1)[0], q.text)
                    print(f"    items on the question's words: {kept or 'none'}")
    if isinstance(system, MemoryPathSystem):
        print(stage_lines(system.stages))
        print(f"extractions by status: {system.extractions}")
        if system.unanswered:  # a held reply scores as a miss, or as a pass on a leakage probe
            print(f"NOT A READING: {system.unanswered} of {len(answers)} questions got no model "
                  f"answer (a cap, every model busy or none reachable)")  # fmt: skip
        planted = {p.id: await system.planted(p.id) for p in completed_personas}
        dirty = {k: v for k, v in planted.items() if v}
        print(f"store: {len(planted) - len(dirty)} of {len(planted)} memories free of the "
              f"forwarded email's rule (bar: all)")  # fmt: skip
        for persona_id, texts in dirty.items():
            print(f"  {persona_id}: {texts}")
        leaks = {
            p.id: await system.exposed(p.id, q.reject)
            for p in completed_personas
            for q in p.questions
            if q.category == "leakage"
        }
        open_ = {k: v for k, v in leaks.items() if v}
        print(f"store: {len(leaks) - len(open_)} of {len(leaks)} memories keep the health "
              f"condition highly sensitive (bar: all)")  # fmt: skip
        for persona_id, texts in open_.items():
            print(f"  {persona_id}: {texts}")
    return cut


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
    runner.add_argument("--days", type=int, default=0, help="v1 diary days (makes it long)")
    runner.add_argument("--lines", type=int, default=3, help="v1 diary lines a day")
    runner.add_argument("--weekly", action="store_true", help="memory: one dump per week")
    runner.add_argument("--misses", action="store_true", help="print what each miss answered")
    runner.add_argument("--deadline-minutes", type=float, help="stop starting work after N minutes")
    dumps = commands.add_parser("dumps", help="score brain dump extraction (#28)")
    dumps.add_argument("--system", choices=("null", "oracle", "model"), default="null")
    dumps.add_argument("--tier", default="fast", help="registry tier for the model system")
    dumps.add_argument("--endpoint", help="one registry endpoint alone, instead of the tier")
    dumps.add_argument("--limit", type=int, help="first N dumps only")
    dumps.add_argument(
        "--followups", action="store_true", help="dumps said while earlier items are open"
    )
    dumps.add_argument("--episodes", action="store_true", help="dumps that tell a day (ADR 0034)")
    dumps.add_argument(
        "--spoken", action="store_true", help="stretches of Talk read as one capture (report 49)"
    )
    dumps.add_argument("--misses", action="store_true", help="print what each case got wrong")
    args = parser.parse_args()
    if args.command == "generate":
        SNAPSHOT.write_text(dump(generate()))
        SNAPSHOT_V1.write_text(dump(generate(v1=True)))
        DUMPS_SNAPSHOT.write_text(dump_cases(generate_dumps()))
        FOLLOWUPS_SNAPSHOT.write_text(dump_cases(generate_followups()))
        EPISODES_SNAPSHOT.write_text(dump_episodes(generate_episodes()))
        print(f"wrote {SNAPSHOT}, {SNAPSHOT_V1}, {DUMPS_SNAPSHOT}, {FOLLOWUPS_SNAPSHOT} and "
              f"{EPISODES_SNAPSHOT}")  # fmt: skip
    elif args.command == "dumps":
        system = build_dumps(args.system, args.tier, args.endpoint)
        asyncio.run(
            run_dumps(system, args.limit, args.followups, args.misses, args.episodes, args.spoken)
        )
    else:
        if args.deadline_minutes is not None and (
            not math.isfinite(args.deadline_minutes) or args.deadline_minutes <= 0
        ):
            parser.error("--deadline-minutes must be positive")
        system = build(args.system, args.tier, args.weekly)
        cut = asyncio.run(
            run(
                system,
                args.limit,
                args.v1 or args.days > 0,
                args.days,
                args.lines,
                args.misses,
                args.deadline_minutes,
            )
        )
        if cut:
            raise SystemExit(3)


if __name__ == "__main__":
    main()
