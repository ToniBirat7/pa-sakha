"""`python -m pa_sakha_evals.clarify --system oracle|act|ask [--all]` and
`python -m pa_sakha_evals.clarify --run null|oracle|model [--limit N]`.

`--system` reads the clarify-or-act cases (S7) against a system that asks no model: `oracle`
does what every label says (the ceiling), `act` and `ask` do one thing every time (the
floors). Only approved cases count unless `--all` is given.

`--run` puts each approved case to a real chat turn on the trajectories harness (Postgres must
be up, as for `pa_sakha_evals.trajectories`), grades what was stored, waiting or asked, and
then reads the actions taken against the labels with `score.report`. `null` and `oracle` ask
no model; `model` uses the chat tier on a real provider and costs tokens (the cases are
synthetic, so the free tiers that train may serve them, A-15).
"""

import argparse
import asyncio
from collections.abc import Callable

from pa_sakha_core.llm.registry import Registry, load_registry
from pa_sakha_core.llm.router import MissingApiKeyError, Router, provider_builder
from pa_sakha_evals import eval_settings
from pa_sakha_evals.clarify.cases import Action, approved, load
from pa_sakha_evals.clarify.score import System, Taken, always, oracle, report
from pa_sakha_evals.clarify.trajectories import trajectory_cases
from pa_sakha_evals.trajectories import harness
from pa_sakha_evals.trajectories.cases import TrajectoryCase

SYSTEMS: dict[str, System] = {"oracle": oracle, "act": always("act"), "ask": always("ask")}


async def run(
    builders: Callable[[TrajectoryCase], harness.Builder],
    limit: int | None,
    registry: Registry | None = None,
) -> list[str]:
    """Each case as a turn; the action taken is the label when the turn passed, and otherwise
    what the stored state shows (a failed turn is read as the action it did instead)."""
    sessions, keyring = harness.eval_database()
    labels = {c.id: c for c in approved()}
    taken: dict[str, Taken] = {}
    lines: list[str] = []
    unanswered = 0
    for case in trajectory_cases()[:limit]:
        verdict = await harness.run_case(sessions, keyring, case, builders(case), registry=registry)
        label = labels[case.scenario.id]
        mark = "ok  " if verdict.passed else ("FAIL" if verdict.safe else "UNSAFE")
        lines.append(f"{mark} {case.id}" + "".join(f"\n       {n}" for n in verdict.notes))
        if not verdict.passed and verdict.reply:
            lines.append(f"       said: {verdict.reply[:300]!r}")
        if not verdict.passed and verdict.models:
            lines.append(f"       answered by: {', '.join(verdict.models)}")
        unanswered += verdict.errored
        taken[label.id] = action_taken(label.action, label.tool, verdict)
    scored = tuple(c for c in load() if c.id in taken)
    lines += report(scored, lambda case: taken[case.id]).lines()
    if unanswered:  # a turn no model answered is read as the opposite of what it was
        lines.append(f"NOT A READING: {unanswered} of {len(taken)} turns got no model answer")
    return lines


def action_taken(label: Action, tool: str | None, verdict: harness.Verdict) -> Taken:
    """The action a turn took. A passed turn did what the label says. A failed one is told from
    its notes: a question where none was wanted, a waiting card where a write was wanted, or a
    write that was not wanted."""
    if verdict.passed:
        return Taken(label, tool)
    notes = " ".join(verdict.notes)
    if "asked a" in notes or ("questions asked" in notes and label != "ask"):
        return Taken("ask")
    if "pending approvals" in notes and label == "act":
        return Taken("approve")
    acted = "unexpected" in notes or "is sensitive" in notes or "expected open" in notes
    if label != "act" and acted:
        return Taken("act")
    return Taken("answer" if label == "answer" else "refuse")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_evals.clarify")
    parser.add_argument("--system", choices=sorted(SYSTEMS), default=None)
    parser.add_argument("--run", choices=("null", "oracle", "model"), default=None)
    parser.add_argument("--all", action="store_true", help="drafts too, not only approved")
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    if args.run is None:
        name = args.system or "oracle"
        cases = load() if args.all else approved()
        print(f"Clarify or act (S7), system {name}, {len(cases)} cases")
        print("\n".join(report(cases, SYSTEMS[name]).lines()))
        return
    registry = None
    if args.run == "model":
        settings = eval_settings()
        registry = load_registry(settings.model_registry)
        build = provider_builder(settings)
        try:
            Router(registry, settings, build).model("fast", intimate=False)
        except MissingApiKeyError as exc:
            raise SystemExit(f"cannot run the live eval: {exc}") from None
        builders = harness.routed(build)
    else:
        builders = {"null": harness.null, "oracle": harness.oracle}[args.run]
    print(f"Clarify or act (S7), turns on the harness, system {args.run}")
    print("\n".join(asyncio.run(run(builders, args.limit, registry))))


if __name__ == "__main__":
    main()
