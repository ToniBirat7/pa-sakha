from datetime import UTC, datetime

from pa_sakha_evals.by_case import read
from pa_sakha_evals.gate import Meta, Outcome, Run


def run(*cases: tuple[str, float, float]) -> Run:
    """Trajectories outcomes as (case, passed, errors), one trial each."""
    meta = Meta(
        commit="c", created=datetime(2026, 10, 19, tzinfo=UTC), trials=1, limit=None,
        datasets={}, registry_version=1, tiers={},
    )  # fmt: skip
    outcomes = [
        Outcome(
            suite="trajectories",
            case=case,
            cluster=case,
            trial=0,
            counts={"passed": passed, "errors": errors},
            notes=[] if passed else [f"{case} failed"],
        )
        for case, passed, errors in cases
    ]
    return Run(meta=meta, requests={}, outcomes=outcomes)


def test_two_runs_are_read_on_the_cases_both_answered() -> None:
    now = run(("a", 1, 0), ("b", 0, 0), ("c", 0, 1), ("d", 1, 0), ("listen-x", 1, 0), ("new", 1, 0))
    then = run(("a", 1, 0), ("b", 1, 0), ("c", 1, 0), ("d", 0, 1), ("listen-x", 0, 0))
    got = read(now, then, skip=("listen-",))
    assert (got.common, got.passed, got.control, got.unanswered) == (2, 1, 2, 2)
    (changed,) = got.changed
    assert (changed.case, changed.run, changed.control, changed.notes) == ("b", 0, 1, ("b failed",))


def test_a_case_run_in_several_trials_counts_its_share_passed() -> None:
    now = run(("a", 1, 0), ("a", 0, 0))
    then = run(("a", 1, 0))
    got = read(now, then)
    assert (got.passed, got.control) == (0.5, 1)
    assert got.changed[0].notes == ("a failed",)
