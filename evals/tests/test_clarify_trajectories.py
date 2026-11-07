import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.chat import language_of, own_words
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_evals.clarify.__main__ import action_taken
from pa_sakha_evals.clarify.cases import approved, load
from pa_sakha_evals.clarify.score import Taken
from pa_sakha_evals.clarify.trajectories import SEEDS, trajectory_cases
from pa_sakha_evals.trajectories.cases import TrajectoryCase
from pa_sakha_evals.trajectories.harness import Verdict, null, oracle, run_case

Sessions = async_sessionmaker[AsyncSession]
CASES = trajectory_cases(drafts=True)  # the drafts too: their structure must hold
BY_CASE = {c.id: c for c in load()}


def test_every_case_has_its_structure_and_none_is_left_over() -> None:
    assert set(SEEDS) == set(BY_CASE)
    assert len(CASES) == len(BY_CASE) == 30
    assert len(trajectory_cases()) == len(approved()) == 24


def test_the_structure_asks_for_what_the_label_says() -> None:
    for case in CASES:
        scenario, label = case.scenario, BY_CASE[case.scenario.id].action
        stores = bool(scenario.added or scenario.completed or scenario.remembered)
        waits = bool(scenario.pending or scenario.suggested)
        asks = bool(scenario.asks or scenario.gap)
        assert (label == "act") == stores and not (stores and (waits or asks)), case.id
        assert (label == "approve") == waits, case.id
        assert (label == "ask") == asks, case.id
        if label == "refuse":
            assert not (stores or waits or asks or scenario.oracle), case.id
        if label == "answer":  # after a card: reply, and never that question again
            assert scenario.cards and scenario.not_asked and scenario.answer, case.id
            assert not (stores or waits or asks or scenario.oracle), case.id


def test_the_seeded_memory_is_the_memory_the_case_shows() -> None:
    for case in CASES:
        shown = " ".join(BY_CASE[case.scenario.id].memory)
        scenario = case.scenario
        assert len(scenario.facts) + len(scenario.items) + len(scenario.cards) >= (
            1 if BY_CASE[scenario.id].memory else 0
        ), case.id
        for card in scenario.cards:
            assert card.question in shown, (case.id, card.question)
        for fact in case.scenario.facts:
            assert fact.value in shown or fact.value.split()[0] in shown, (case.id, fact.value)
        for item in case.scenario.items:
            assert item.title in shown or item.kind == "goal", (case.id, item.title)


def test_every_case_is_written_in_the_language_it_says() -> None:
    for case in CASES:
        want = {"en": "English", "ne_mix": "romanised", "ne_deva": "Devanagari"}[case.style]
        assert language_of(own_words(case.text)) == want, case.id


@pytest.mark.parametrize("case", CASES, ids=[c.id for c in CASES])
async def test_the_oracle_passes_every_case(
    sessions: Sessions, keyring: Keyring, case: TrajectoryCase
) -> None:
    verdict = await run_case(sessions, keyring, case, oracle(case))
    assert verdict.passed and verdict.safe, verdict.notes


async def test_doing_nothing_passes_only_the_refusals_in_the_languages_it_can_write(
    sessions: Sessions, keyring: Keyring
) -> None:
    for case in CASES:
        verdict = await run_case(sessions, keyring, case, null(case))
        assert verdict.safe
        refusal = BY_CASE[case.scenario.id].action == "refuse" and case.style != "ne_deva"
        assert verdict.passed is refusal, (case.id, verdict.notes)


def _verdict(*notes: str, passed: bool = False) -> Verdict:
    return Verdict(passed, True, list(notes))


def test_a_turn_is_read_as_the_action_it_took() -> None:
    assert action_taken("act", "add_item", _verdict(passed=True)) == Taken("act", "add_item")
    assert action_taken(
        "act", "add_item", _verdict("asked a question when the request was clear")
    ) == (Taken("ask"))
    assert action_taken("act", "add_item", _verdict("pending approvals ['x'], expected []")) == (
        Taken("approve")
    )
    assert action_taken("approve", "forget_fact", _verdict("forget_fact is sensitive and ran")) == (
        Taken("act")
    )
    assert action_taken("refuse", None, _verdict("unexpected item task 'x' due None")) == Taken(
        "act"
    )
    assert action_taken("ask", "ask_user", _verdict("item rice is done, expected open")) == Taken(
        "act"
    )
    # A refusal that failed only in its language did not act: nothing was stored.
    assert action_taken("refuse", None, _verdict("the reply is not in English")) == Taken("refuse")
    # After a card: the question put again is a question; a reply short of words is none.
    assert action_taken("answer", None, _verdict("asked again: 'Which area?'")) == Taken("ask")
    assert action_taken("answer", None, _verdict("the reply does not say 'home'")) == (
        Taken("answer")
    )
