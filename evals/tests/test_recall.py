"""The retrieval benchmark (report 45, I12 to I15): today's figures are its floor, so a change
to retrieval that finds less fails here, and one that finds more raises the floor."""

from collections.abc import Iterator

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.memory import embed
from pa_sakha_core.settings import Settings
from pa_sakha_evals.recall import FACTS, QUESTIONS, by_category, evaluate

type Sessions = async_sessionmaker[AsyncSession]

# Measured 2026-11-04 on try/own-facts (the word fixes, I12, I15, the person's own facts first
# and everyday words for the same thing): every answer found; recall at eight and MRR by kind.
FLOOR = {
    "direct": (1.0, 1.0),
    "kin": (1.0, 0.93),
    "script": (1.0, 0.87),
    "follow_up": (1.0, 0.9),
    "switch": (1.0, 1.0),
    "paraphrase": (1.0, 0.9),
    "temporal": (1.0, 0.75),
    "sensitive": (1.0, 1.0),
    "meaning": (0.0, 0.0),  # m1 to m10, added 2026-11-04 for I14: every one missed
    "when": (0.0, 0.0),  # n1 to n10, added 2026-11-04 for M6: every one missed
}
# With the local embedding model filling what the words leave empty (ADR 0036), measured
# 2026-11-04 on try/vectors: nine of ten, all but "What does my kid enjoy doing?", which is in
# the first person and so looks only among the person's own facts; every other kind the same.
MODEL = embed.found(Settings(_env_file=None).embedding_dir or embed.DEFAULT_DIR)  # pyright: ignore[reportCallIssue]
WITH_MODEL = FLOOR | {"meaning": (0.9, 0.48)}


@pytest.fixture
def model() -> Iterator[embed.Embedder | None]:
    """The real model when its files are here, as the API would install it."""
    before = embed.use(MODEL)
    yield MODEL
    embed.use(before)


def test_every_question_names_facts_that_exist() -> None:
    keys = {f.key for f in FACTS}
    assert len(keys) == len(FACTS)
    assert len({q.id for q in QUESTIONS}) == len(QUESTIONS)
    for q in QUESTIONS:
        assert set(q.gold) | set(q.forbid) <= keys, q.id


async def test_retrieval_finds_at_least_what_it_found(
    sessions: Sessions, keyring: Keyring, model: embed.Embedder | None
) -> None:
    scored = await evaluate(sessions, keyring)
    measured = {c.name: (round(c.recall, 2), round(c.mrr, 2), c.leaks) for c in by_category(scored)}
    assert all(leaks == 0 for _, _, leaks in measured.values()), measured
    for name, (recall, mrr) in (FLOOR if model is None else WITH_MODEL).items():
        found, rank, _ = measured[name]
        assert found >= recall and rank >= mrr, (name, measured[name])


async def test_facts_about_other_people_take_no_answer_out(
    sessions: Sessions, keyring: Keyring
) -> None:
    """Around 20,000 facts about other people, as recent as the person's own, every answer found
    alone is still found and only ranks move; before her own facts came first for a question in
    the first person, the follow-up "Where does he work again?" lost its answer."""
    alone = {s.question.id: s.recall for s in await evaluate(sessions, keyring)}
    # Not the when group: a fact about someone else said the same day answers it as well.
    crowded = [
        s for s in await evaluate(sessions, keyring, noise=20_000) if s.question.category != "when"
    ]
    assert all(s.recall >= alone[s.question.id] and not s.leaked for s in crowded), [
        (s.question.id, s.found) for s in crowded if s.recall < alone[s.question.id] or s.leaked
    ]
