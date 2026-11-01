from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_evals.supersede import CASES, grade, oracle, run_case

Sessions = async_sessionmaker[AsyncSession]


async def test_the_oracle_updates_and_drift_leaves_the_old_value_true(
    sessions: Sessions, keyring: Keyring
) -> None:
    # The same predicate twice supersedes; worded another way, code cannot tell it is one slot.
    for case in CASES:
        same = await run_case(sessions, keyring, case, oracle(case, drift=False))
        drift = await run_case(sessions, keyring, case, oracle(case, drift=True))
        assert same.right, (case.id, same.notes)
        assert drift.outcome == ("kept" if case.both else "stale"), (case.id, drift.notes)


def test_a_value_is_matched_in_either_script() -> None:
    [case] = [c for c in CASES if c.id == "job-ne_deva"]
    assert grade(case, [("me", "daraja", "active")]).outcome == "updated"
    assert grade(case, [("me", "Telecom", "active"), ("me", "Daraz", "active")]).outcome == (
        "stale"
    )
    assert grade(case, [("me", "दराज", "conflict")]).outcome == "conflict"
    assert grade(case, [("Sita", "दराज", "active")]).outcome == "lost"


def test_a_control_must_keep_both() -> None:
    [case] = [c for c in CASES if c.both and c.id == "likes-en"]
    assert grade(
        case, [("Ram", "black tea", "active"), ("Ram", "coffee", "superseded")]
    ).outcome == ("replaced")
