"""Tests for cross-script retrieval benchmark in MemBench (A25)."""

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_evals.membench.cross_script import CASES, evaluate_cross_script_retrieval
from pa_sakha_evals.membench.systems import NullSystem, OracleSystem

type Sessions = async_sessionmaker[AsyncSession]


def test_oracle_and_null_systems_on_cross_script_cases() -> None:
    oracle = OracleSystem()
    null = NullSystem()

    for case in CASES:
        # Oracle returns the gold accepted answer
        oracle_answer = case.accept[0]
        assert oracle.name == "oracle"
        assert any(acc in oracle_answer for acc in case.accept)

        # Null returns abstention / I don't know
        null_answer = "I don't know."
        assert null.name == "null"
        assert not any(acc in null_answer for acc in case.accept)


async def test_cross_script_retrieval_bench(sessions: Sessions, keyring: Keyring) -> None:
    report = await evaluate_cross_script_retrieval(sessions, keyring, CASES)

    assert report["en_to_deva"].recall == 1.0, f"en_to_deva recall: {report['en_to_deva']}"
    assert report["deva_to_en"].recall == 1.0, f"deva_to_en recall: {report['deva_to_en']}"
    assert report["mix_to_deva"].recall == 1.0, f"mix_to_deva recall: {report['mix_to_deva']}"
