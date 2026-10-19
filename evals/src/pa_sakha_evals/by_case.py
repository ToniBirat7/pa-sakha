"""Two runs read case by case: `python -m pa_sakha_evals.by_case RUN CONTROL [--suite S]
[--skip PREFIX ...]`.

The gate compares a run with its baseline on the cases whose text is unchanged, so a change
to a helper every case shares leaves it nothing to compare. This reads two runs on the case
ids both answered instead: a case that got no model answer in either is left out, and so is
a case the control does not have (a new suite), or one given with `--skip`. It is a reading
for the writer to weigh, not a bar: a changed case is not the same measurement.
"""

import argparse
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from pa_sakha_evals.gate import Run, read_run


@dataclass(frozen=True)
class Changed:
    case: str
    run: float  # share of its trials passed
    control: float
    notes: tuple[str, ...]  # why it failed, from whichever run failed it


@dataclass(frozen=True)
class Reading:
    common: int
    passed: float  # in the run, on the common cases
    control: float
    unanswered: int  # cases left out because either run got no model answer
    changed: tuple[Changed, ...]


def _passes(run: Run, suite: str) -> dict[str, tuple[float, bool, tuple[str, ...]]]:
    """Each case's share of trials passed, whether any trial went unanswered, and its notes."""
    trials: dict[str, list[float]] = defaultdict(list)
    unanswered: set[str] = set()
    notes: dict[str, list[str]] = defaultdict(list)
    for o in run.outcomes:
        if o.suite != suite:
            continue
        trials[o.case].append(o.counts.get("passed", 0.0))
        notes[o.case].extend(o.notes)
        if o.counts.get("errors", 0.0) > 0:
            unanswered.add(o.case)
    return {
        case: (sum(got) / len(got), case in unanswered, tuple(notes[case]))
        for case, got in trials.items()
    }


def read(
    run: Run, control: Run, suite: str = "trajectories", skip: tuple[str, ...] = ()
) -> Reading:
    now, then = _passes(run, suite), _passes(control, suite)
    shared = [c for c in now if c in then and not c.startswith(skip)]
    answered = [c for c in shared if not now[c][1] and not then[c][1]]
    changed = tuple(
        Changed(c, now[c][0], then[c][0], now[c][2] if now[c][0] < then[c][0] else then[c][2])
        for c in answered
        if now[c][0] != then[c][0]
    )
    return Reading(
        common=len(answered),
        passed=sum(now[c][0] for c in answered),
        control=sum(then[c][0] for c in answered),
        unanswered=len(shared) - len(answered),
        changed=changed,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Two runs read on the cases both answered")
    parser.add_argument("run", type=Path)
    parser.add_argument("control", type=Path)
    parser.add_argument("--suite", default="trajectories")
    parser.add_argument("--skip", nargs="*", default=[], help="case id prefixes to leave out")
    args = parser.parse_args()
    got = read(read_run(args.run), read_run(args.control), args.suite, tuple(args.skip))
    print(
        f"{args.suite}: {got.common} cases answered in both ({got.unanswered} left out "
        f"unanswered): {got.passed:g} passed against {got.control:g}"
    )
    for c in sorted(got.changed, key=lambda c: c.case):
        print(f"  {c.case}: {c.run:g} against {c.control:g}  {'; '.join(c.notes)[:200]}")


if __name__ == "__main__":
    main()
