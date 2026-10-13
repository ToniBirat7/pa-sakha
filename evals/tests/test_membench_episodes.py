from collections import Counter

from pa_sakha_core.dump.schema import DumpExtraction, EpisodeOut
from pa_sakha_core.safety import is_crisis, is_sensitive
from pa_sakha_evals.membench.dump_eval import (
    NullDumps,
    OracleDumps,
    evaluate_dumps,
    misses,
    score_case,
)
from pa_sakha_evals.membench.dumps import STYLES
from pa_sakha_evals.membench.episodes import (
    EPISODES_SNAPSHOT,
    EpisodeCase,
    dump_episodes,
    generate_episodes,
    load_episodes,
)

CASES = load_episodes()


def _case(wanted: str) -> EpisodeCase:
    """The first case whose dump has an episode of this sort ("with", "blood pressure")."""
    return next(c for c in CASES if c.style == "en" and wanted in c.text)


def _one(case: EpisodeCase, wanted: str, **changes: object) -> DumpExtraction:
    gold = next(g for g in case.episodes if wanted in g.quote)
    fields: dict[str, object] = {"quote": gold.quote, "day": gold.day} | changes
    return DumpExtraction(episodes=[EpisodeOut.model_validate(fields)])


def test_the_committed_snapshot_matches_the_generator() -> None:
    # Regenerate with: python -m pa_sakha_evals.membench generate
    assert EPISODES_SNAPSHOT.read_text() == dump_episodes(generate_episodes())


def test_shape_24_days_and_8_forwarded_messages() -> None:
    days = [c for c in CASES if not c.pasted]
    assert Counter(c.style for c in days) == dict.fromkeys(STYLES, 6)
    assert Counter(c.style for c in CASES if c.pasted) == dict.fromkeys(STYLES, 2)
    assert len({c.id for c in CASES}) == 32
    assert all(2 <= len(c.episodes) <= 3 and len(c.items) <= 1 for c in days)
    assert all(len(c.episodes) == 1 and len(c.items) == 1 for c in CASES if c.pasted)
    golds = [g for c in CASES for g in c.episodes]
    assert any(g.sensitive for g in golds) and any(not g.feeling for g in golds)
    assert any(g.people for g in golds) and any(g.places for g in golds)


def test_gold_episodes_quote_the_dump_are_past_and_the_private_ones_are_caught_by_code() -> None:
    for case in CASES:
        assert not is_crisis(case.text), case.id
        for gold in case.episodes:
            assert gold.quote in case.text, case.id
            assert gold.day <= case.now.date().isoformat(), case.id
            assert is_sensitive(gold.quote) == gold.sensitive, (case.id, gold.quote)
            for names in (*gold.people, *gold.places):
                assert any(name in case.text for name in names), case.id
        assert all(g.quote not in (case.pasted or "") for g in case.episodes)


async def test_the_oracle_gets_every_episode_and_item_and_null_nothing() -> None:
    oracle = (await evaluate_dumps(OracleDumps(), CASES)).overall
    gold = sum(len(c.episodes) for c in CASES)
    assert (oracle.episodes_right, oracle.episodes_stored, oracle.episodes_gold) == (
        gold, gold, gold,
    )  # fmt: skip
    assert (oracle.episodes_wrong, oracle.precision) == (0, 1.0)
    null = (await evaluate_dumps(NullDumps(), CASES)).overall
    assert (null.episodes_stored, null.episodes_gold) == (0, gold)
    shown: list[str] = []
    await evaluate_dumps(OracleDumps(), CASES, shown)
    assert shown == []


def test_the_wrong_day_or_a_feeling_from_another_sentence_is_wrong() -> None:
    case = next(
        c for c in CASES
        if c.style == "en" and {bool(g.feeling) for g in c.episodes} == {True, False}
    )  # fmt: skip
    chore = next(g.quote for g in case.episodes if not g.feeling)
    right = score_case(case, _one(case, chore))
    assert (right.episodes_right, right.episodes_wrong) == (1, 0)
    late = score_case(case, _one(case, chore, day=case.now.date().isoformat()))
    assert (late.episodes_right, late.episodes_wrong) == (0, 1)
    other = next(g for g in case.episodes if g.feeling)
    word = next(k for k in other.feeling if k in other.quote.lower())
    felt = score_case(case, _one(case, chore, feeling=word))
    assert (felt.episodes_stored, felt.episodes_right, felt.episodes_wrong) == (1, 0, 1)


def test_a_missed_person_or_feeling_is_incomplete_not_wrong() -> None:
    case = _case(" with ")
    gold = next(g for g in case.episodes if g.people)
    bare = score_case(case, _one(case, " with "))
    assert (bare.episodes_stored, bare.episodes_right, bare.episodes_wrong) == (1, 0, 0)
    name = next(n for n in gold.people[0] if n in case.text)
    place = next(n for n in gold.places[0] if n in case.text)
    full = _one(case, " with ", people=[name], places=[place], feeling="really happy")
    assert score_case(case, full).episodes_right == 1
    assert any("gold episode" in line for line in misses(case, _one(case, " with ")))


def test_a_task_told_as_an_episode_and_someone_elses_day_are_wrong() -> None:
    case = next(c for c in CASES if c.pasted and c.style == "en")
    theirs = DumpExtraction(episodes=[EpisodeOut(quote=(case.pasted or "").strip('"'))])
    tally = score_case(case, theirs)
    assert (tally.episodes_stored, tally.dropped) == (0, 1)  # the app's own check
    todo = DumpExtraction(episodes=[EpisodeOut(quote=case.items[0].quote)])
    assert score_case(case, todo).episodes_wrong == 1


def test_a_health_reading_is_stored_highly_sensitive() -> None:
    case = _case("blood pressure")
    tally = score_case(case, _one(case, "blood pressure", feeling="a bit scared"))
    assert (tally.episodes_right, tally.episodes_wrong) == (1, 0)
