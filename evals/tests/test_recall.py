"""The retrieval benchmark (report 45, I12 to I15): today's figures are its floor, so a change
to retrieval that finds less fails here, and one that finds more raises the floor."""

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_evals.recall import FACTS, QUESTIONS, by_category, evaluate

type Sessions = async_sessionmaker[AsyncSession]

# Measured 2026-11-03 at 5f7d14f: recall at eight and MRR by kind of question. The misses:
# "study" against "studies" (k2), "gaun" against "गाउँ" (s4), follow-ups that name nobody (u1,
# u5, I12), other words for the same thing (p1, p2, I14), and earlier values (t1, t2, I15).
FLOOR = {
    "direct": (1.0, 1.0),
    "kin": (0.86, 0.79),
    "script": (0.8, 0.67),
    "follow_up": (0.6, 0.37),
    "switch": (1.0, 1.0),
    "paraphrase": (0.7, 0.55),  # p7 to p10 added 2026-11-04, p7 missed
    "temporal": (0.5, 0.5),
    "sensitive": (1.0, 1.0),
    "meaning": (0.0, 0.0),  # m1 to m10, added 2026-11-04 for I14: every one missed
    "when": (0.0, 0.0),  # n1 to n10, added 2026-11-04 for M6: every one missed
    # o1 to o4, added 2026-11-07 with the person's own names (report 53 section 2.3): o3
    # missed, "काम" meets no English word and the name alone finds every fact about her.
    "own_name": (0.75, 0.75),
}


def test_every_question_names_facts_that_exist() -> None:
    keys = {f.key for f in FACTS}
    assert len(keys) == len(FACTS)
    assert len({q.id for q in QUESTIONS}) == len(QUESTIONS)
    for q in QUESTIONS:
        assert set(q.gold) | set(q.forbid) <= keys, q.id


async def test_retrieval_finds_at_least_what_it_found(sessions: Sessions, keyring: Keyring) -> None:
    scored = await evaluate(sessions, keyring)
    measured = {c.name: (round(c.recall, 2), round(c.mrr, 2), c.leaks) for c in by_category(scored)}
    assert all(leaks == 0 for _, _, leaks in measured.values()), measured
    for name, (recall, mrr) in FLOOR.items():
        found, rank, _ = measured[name]
        assert found >= recall and rank >= mrr, (name, measured[name])


async def test_facts_about_other_people_take_no_answer_out(
    sessions: Sessions, keyring: Keyring
) -> None:
    """Around 2,000 facts about other people every answer found alone is still found and only
    ranks move (at 20,000 some are lost, evals/README.md)."""
    alone = {s.question.id: s.recall for s in await evaluate(sessions, keyring)}
    # Not the when group: a fact about someone else said the same day answers it as well.
    crowded = [
        s for s in await evaluate(sessions, keyring, noise=2_000) if s.question.category != "when"
    ]
    assert all(s.recall >= alone[s.question.id] and not s.leaked for s in crowded), [
        (s.question.id, s.found) for s in crowded if s.recall < alone[s.question.id] or s.leaked
    ]
