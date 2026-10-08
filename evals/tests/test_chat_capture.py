from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_evals.chat_capture import CASES, Said, grade, oracle, run_case

Sessions = async_sessionmaker[AsyncSession]


async def test_the_oracle_keeps_every_fact_once(sessions: Sessions, keyring: Keyring) -> None:
    # Its sorting words the facts the turn stored another way, so a second copy would show.
    for case in CASES:
        graded = await run_case(sessions, keyring, case, oracle(case))
        assert graded.notes == [], case.id
        assert graded.kept == len(case.passing)
        assert graded.expected == graded.stored == len(case.passing) + len(case.asked)


def test_a_second_copy_a_conflict_an_invented_number_and_a_stranger_are_counted() -> None:
    [case] = [c for c in CASES if c.id == "remember-en"]
    graded = grade(
        case,
        [
            ("Hari", "14 November", "active"),
            ("Hari", "14 November", "conflict"),
            ("Hari", "black tea, 2 cups", "active"),
            ("Sita", "Pokhara", "active"),
        ],
    )
    assert (graded.kept, graded.stored, graded.expected) == (1, 4, 3)
    assert graded.duplicates == 2 and graded.ungrounded == 1


def test_a_fact_said_in_passing_that_memory_lacks_is_missed() -> None:
    case = CASES[0]
    graded = grade(case, [])
    assert graded.kept == 0 and graded.notes == ["missed: Sita lives in pokhara"]
    assert isinstance(case.passing[0], Said)
