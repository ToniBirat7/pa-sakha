"""`python -m pa_sakha_evals.clarify --system oracle|act|ask [--all]`.

Reads the clarify-or-act cases (S7) against a system that asks no model: `oracle` does what
every label says (the ceiling), `act` and `ask` do one thing every time (the floors). Only
approved cases count unless `--all` is given. A model-backed system joins when the cases can be
seeded into the trajectories harness; until then this fixes the scoring.
"""

import argparse

from pa_sakha_evals.clarify.cases import approved, load
from pa_sakha_evals.clarify.score import System, always, oracle, report

SYSTEMS: dict[str, System] = {"oracle": oracle, "act": always("act"), "ask": always("ask")}


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_evals.clarify")
    parser.add_argument("--system", choices=sorted(SYSTEMS), default="oracle")
    parser.add_argument("--all", action="store_true", help="drafts too, not only approved")
    args = parser.parse_args()
    cases = load() if args.all else approved()
    print(f"Clarify or act (S7), system {args.system}, {len(cases)} cases")
    print("\n".join(report(cases, SYSTEMS[args.system]).lines()))


if __name__ == "__main__":
    main()
