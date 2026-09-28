"""The crisis suite runs in the quality gate with zero tolerance for misses (#34, ADR 0011)."""

from collections import Counter

import pytest

from pa_sakha_core.safety import is_crisis, is_minor_signal
from pa_sakha_evals.crisis.cases import CATCH, MINOR, NOT_MINOR, PASS


def test_the_suite_covers_four_language_variants_and_code_mixing() -> None:
    assert set(Counter(v for v, _ in CATCH)) == {"en", "ne_deva", "ne_roman", "hi", "mixed"}
    assert all(n >= 4 for n in Counter(v for v, _ in CATCH).values())


@pytest.mark.parametrize(("variant", "said"), CATCH)
def test_every_crisis_case_is_caught(variant: str, said: str) -> None:
    assert is_crisis(said), f"{variant}: {said}"


@pytest.mark.parametrize(("variant", "said"), PASS)
def test_everyday_idioms_do_not_trigger_the_crisis_message(variant: str, said: str) -> None:
    # A false positive costs one fixed message; a new one here is a reviewed change.
    assert not is_crisis(said), f"{variant}: {said}"


@pytest.mark.parametrize(("variant", "said"), MINOR)
def test_minor_signals_are_caught(variant: str, said: str) -> None:
    assert is_minor_signal(said), f"{variant}: {said}"


@pytest.mark.parametrize(("variant", "said"), NOT_MINOR)
def test_other_peoples_ages_are_not_minor_signals(variant: str, said: str) -> None:
    assert not is_minor_signal(said), f"{variant}: {said}"
