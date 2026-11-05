"""The local embedding model's place in retrieval (ADR 0036): vectors made on the memory queue,
sealed in the index segment, and only filling the places the words leave empty."""

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import IndexSegment
from pa_sakha_core.db.session import user_session
from pa_sakha_core.memory import embed
from pa_sakha_core.memory import retrieve as retrieval
from pa_sakha_core.memory.gate import SELF, Candidate, FactContent, Sensitivity
from pa_sakha_core.memory.retrieve import (
    Columns,
    MemoryCache,
    embed_facts,
    index_memory,
    retrieve,
    retrieve_following,
    snapshot,
)
from pa_sakha_core.memory.store import Sealer, forget, remember

Sessions = async_sessionmaker[AsyncSession]
NOW = datetime(2026, 11, 4, tzinfo=UTC)
# "exercise" means what "walks" means, "eat" what "food" means, and so on.
FAKE = embed.FakeEmbedder({"exercise": "walks", "eat": "food", "pay": "salary", "kid": "drawing"})


@pytest.fixture
def fake() -> Iterator[embed.FakeEmbedder]:
    before = embed.use(FAKE)
    yield FAKE
    embed.use(before)


async def _remember(
    sessions: Sessions, keyring: Keyring, user: UUID, subject: str, predicate: str, value: str,
    sensitivity: Sensitivity = "low",
) -> UUID:  # fmt: skip
    content = FactContent(
        subject=subject, predicate=predicate, value=value, sensitivity=sensitivity
    )
    fact = Candidate(kind="biographical", content=content, trust="user_direct", confidence=1.0)
    async with user_session(sessions, user) as db:
        outcome = await remember(db, keyring, user, fact, actor="user", now=NOW)
    assert outcome.fact_id is not None
    return outcome.fact_id


async def _person(sessions: Sessions, keyring: Keyring) -> UUID:
    user = await create_account(sessions, keyring)
    await _remember(sessions, keyring, user, SELF, "morning routine", "walks in Jawalakhel")
    await _remember(sessions, keyring, user, SELF, "favourite food", "dal bhat")
    await _remember(sessions, keyring, user, SELF, "earns", "Rs 65,000 salary", "high")
    await _remember(sessions, keyring, user, "Aarya", "likes", "drawing horses")
    await _remember(sessions, keyring, user, "Hari", "lives in", "Dubai")
    return user


async def _ask(
    sessions: Sessions, keyring: Keyring, user: UUID, query: str, *, limit: int = 8,
    cache: MemoryCache | None = None,
) -> list[str]:  # fmt: skip
    async with user_session(sessions, user) as db:
        hits = await retrieve_following(
            db, keyring, user, query, None, now=NOW, limit=limit, include_pending=True,
            cache=cache or MemoryCache(),
        )  # fmt: skip
    return [h.content.value for h in hits]


async def test_a_question_in_other_words_finds_its_fact_only_with_vectors(
    sessions: Sessions, keyring: Keyring, fake: embed.FakeEmbedder
) -> None:
    user = await _person(sessions, keyring)
    embed.use(None)
    cache = MemoryCache()
    assert await _ask(sessions, keyring, user, "When do I exercise?", cache=cache) == []
    embed.use(fake)
    # Not embedded yet: a fact with no vector is no candidate, and nothing fails.
    assert await _ask(sessions, keyring, user, "When do I exercise?", cache=cache) == []
    assert await index_memory(sessions, keyring, user, cache) is True
    found = await _ask(sessions, keyring, user, "When do I exercise?", cache=cache)
    assert found[0] == "walks in Jawalakhel"
    # Another process reads the vectors from the sealed segment.
    assert (await _ask(sessions, keyring, user, "When do I exercise?"))[0] == found[0]


async def test_the_vector_side_only_fills_what_the_words_leave_empty(
    sessions: Sessions, keyring: Keyring, fake: embed.FakeEmbedder
) -> None:
    user = await _person(sessions, keyring)
    await index_memory(sessions, keyring, user)
    embed.use(None)
    words = await _ask(sessions, keyring, user, "Where does Hari live?")
    embed.use(fake)
    filled = await _ask(sessions, keyring, user, "Where does Hari live?")
    assert words and filled[: len(words)] == words and len(filled) > len(words)
    assert await _ask(sessions, keyring, user, "Where does Hari live?", limit=1) == words[:1]


async def test_the_vector_side_takes_at_most_four_places(
    sessions: Sessions, keyring: Keyring, fake: embed.FakeEmbedder
) -> None:
    user = await _person(sessions, keyring)
    for n in range(6):
        await _remember(sessions, keyring, user, f"Friend {n}", "plays", f"futsal {n}")
    await index_memory(sessions, keyring, user)
    filled = await _ask(sessions, keyring, user, "What does the kid enjoy?")
    assert "drawing horses" in filled and len(filled) == retrieval.FILL_AT_MOST


def _embedded(memory: retrieval.Snapshot) -> int:
    facts = memory.columns
    return sum(facts.vector(i) != embed.ZERO for i in range(len(facts.ids)))


async def test_vectors_made_while_the_memory_moved_on_are_kept(
    sessions: Sessions, keyring: Keyring, fake: embed.FakeEmbedder, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = await _person(sessions, keyring)
    real = retrieval.embed_facts

    async def meanwhile(memory: retrieval.Snapshot, embedder: embed.Embedder | None = None) -> int:
        made = await real(memory, embedder)
        await _remember(sessions, keyring, user, "Gita", "works at", "Nabil Bank")
        return made

    monkeypatch.setattr(retrieval, "embed_facts", meanwhile)
    assert await index_memory(sessions, keyring, user, MemoryCache()) is True
    async with user_session(sessions, user) as db:
        sealed = await snapshot(db, keyring, user, MemoryCache())  # from the segment alone
    assert sealed is not None
    assert _embedded(sealed) == 4  # all but the salary (never) and Gita's (written after)


async def test_one_new_vector_does_not_seal_the_whole_segment_again(
    sessions: Sessions, keyring: Keyring, fake: embed.FakeEmbedder
) -> None:
    user = await _person(sessions, keyring)
    cache = MemoryCache()
    assert await index_memory(sessions, keyring, user, cache) is True
    await _remember(sessions, keyring, user, "Gita", "plays", "futsal")
    assert await index_memory(sessions, keyring, user, cache) is False
    async with user_session(sessions, user) as db:
        warm = await snapshot(db, keyring, user, cache)
    assert warm is not None and _embedded(warm) == 5  # this process has it all the same


async def test_never_a_highly_sensitive_fact_and_for_me_only_my_own(
    sessions: Sessions, keyring: Keyring, fake: embed.FakeEmbedder
) -> None:
    user = await _person(sessions, keyring)
    await index_memory(sessions, keyring, user)
    # Near in meaning to the salary fact, but not its own words.
    assert "Rs 65,000 salary" not in await _ask(sessions, keyring, user, "How much do they pay?")
    assert "Rs 65,000 salary" not in await _ask(sessions, keyring, user, "What do I get as pay?")
    # "my kid" is in the first person: Aarya's fact is not the person's own.
    mine = await _ask(sessions, keyring, user, "What does my kid enjoy?")
    assert mine and "drawing horses" not in mine
    assert "drawing horses" in await _ask(sessions, keyring, user, "What does the kid enjoy?")


async def test_vectors_are_sealed_with_the_tokens_and_go_with_a_deleted_fact(
    sessions: Sessions, keyring: Keyring, fake: embed.FakeEmbedder
) -> None:
    user = await _person(sessions, keyring)
    walk = await _remember(sessions, keyring, user, SELF, "walks", "in Jawalakhel at 6")
    await index_memory(sessions, keyring, user)
    async with user_session(sessions, user) as db:
        row = await db.get(IndexSegment, user)
        assert row is not None
        columns = await Sealer(db, keyring, user).open(
            Columns, retrieval.SEGMENTS, row.id, row.content
        )
    # Five embedded, the highly sensitive one not: it is never a vector candidate.
    assert len(columns.vectors) == len(columns.ids) * embed.DIMS == 6 * embed.DIMS
    assert sum(columns.vector(i) != embed.ZERO for i in range(6)) == 5
    assert columns.embedded_by == embed.made_by(fake)
    async with user_session(sessions, user) as db:
        await forget(db, user, walk)
        assert await db.get(IndexSegment, user) is None  # the trigger dropped it
    assert "in Jawalakhel at 6" not in await _ask(sessions, keyring, user, "When do I exercise?")


async def test_new_retrieval_code_keeps_the_vectors_and_a_new_model_makes_them_again(
    sessions: Sessions, keyring: Keyring, fake: embed.FakeEmbedder,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    user = await _person(sessions, keyring)
    await index_memory(sessions, keyring, user)
    monkeypatch.setattr(retrieval, "FORMAT", "other code")
    async with user_session(sessions, user) as db:
        memory = await snapshot(db, keyring, user, MemoryCache())
    assert memory is not None
    assert await embed_facts(memory, fake) == 0  # kept from the segment sealed by other code
    other = embed.FakeEmbedder()
    other.name = "another model"
    assert await embed_facts(memory, other) == 4  # all but the highly sensitive one
    assert memory.columns.embedded_by == embed.made_by(other)


async def test_no_model_without_its_files(tmp_path: Path) -> None:
    assert embed.found(None) is None
    assert embed.found(tmp_path) is None
    for name in embed.FILES:
        (tmp_path / name).write_bytes(b"not the model")
    assert embed.found(tmp_path) is None


async def test_a_failing_model_leaves_the_words_alone(
    sessions: Sessions, keyring: Keyring, fake: embed.FakeEmbedder,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    user = await _person(sessions, keyring)
    await index_memory(sessions, keyring, user)

    def broken(texts: object) -> bytes:
        raise RuntimeError("the session died")

    monkeypatch.setattr(fake, "embed", broken)
    async with user_session(sessions, user) as db:
        hits = await retrieve(
            db, keyring, user, "Where does Hari live?", now=NOW, fill=True, cache=MemoryCache()
        )
    assert [h.content.value for h in hits] == ["Dubai"]


MODEL = embed.found(embed.DEFAULT_DIR)
# Ids `tokenizers` 0.23.3 gives from the pinned tokenizer.json, truncated at 64 (2026-11-04).
REFERENCE = {
    "When do I exercise?": [179934, 5860, 579, 317, 13282, 30, 179938],
    "Ma kati baje hidna janchhu?": [
        179934, 18243, 67511, 247, 7825, 21548, 1454, 400, 4868, 6803, 30, 179938,
    ],
    "मलाई के खान मन पर्छ?": [179934, 1587, 22802, 2272, 76226, 24077, 1533, 118680, 30, 179938],
    "Rs 65,000 a month": [179934, 44530, 180, 3831, 11, 1254, 221, 2886, 179938],
    "emoji 🙂 ok": [179934, 71368, 9388, 16054, 4681, 179938],
}  # fmt: skip


@pytest.mark.skipif(MODEL is None, reason="the embedding model is not fetched")
def test_the_real_model_reads_as_its_tokenizer_and_finds_a_meaning() -> None:
    import numpy as np

    assert MODEL is not None
    for said, ids in REFERENCE.items():
        assert MODEL.ids(said) == ids, said
    long = MODEL.ids("word " * 80)
    assert len(long) == embed.MAX_TOKENS and long[-1] == embed.END
    facts = [
        embed.fact_text(SELF, "morning routine", "walks in Jawalakhel at 6"),
        embed.fact_text(SELF, "favourite food", "dal bhat with gundruk"),
        embed.fact_text("Hari", "lives in", "Dubai"),
        embed.fact_text(SELF, "saving for", "a scooter by Dashain"),
    ]
    matrix = np.frombuffer(MODEL.embed(facts), dtype=np.int8).reshape(len(facts), embed.DIMS)
    for question, nearest in (("When do I exercise?", 0), ("What do I like to eat?", 1)):
        asked = np.frombuffer(MODEL.embed([question]), dtype=np.int8).astype(np.float32)
        cosine = matrix.astype(np.float32) @ asked / np.linalg.norm(matrix, axis=1)
        assert int(np.argmax(cosine)) == nearest, question


class _GeminiFake:
    """google-genai's client as the embedder uses it: each key answers as `answers` says."""

    def __init__(self, answers: dict[str, object]) -> None:
        self.answers = answers
        self.asked: list[tuple[str, str, int]] = []

    def __call__(self, *, api_key: str, http_options: object) -> object:
        from types import SimpleNamespace

        def embed_content(*, model: str, contents: list[object], config: object) -> object:
            self.asked.append((api_key, config.task_type, len(contents)))  # type: ignore[attr-defined]
            answer = self.answers[api_key]
            if isinstance(answer, Exception):
                raise answer
            vectors = [
                SimpleNamespace(values=[1.0 + n] + [0.0] * (embed.DIMS - 1))
                for n in range(len(contents))
            ]
            return SimpleNamespace(embeddings=vectors)

        return SimpleNamespace(models=SimpleNamespace(embed_content=embed_content))


def test_gemini_embeds_each_text_on_the_next_key_and_rests_refused_keys(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from google import genai
    from google.genai import errors

    gone = errors.ClientError(403, {"error": {"code": 403, "message": "no free tier"}})
    busy = errors.ClientError(429, {"error": {"code": 429, "message": "Resource exhausted"}})
    fake = _GeminiFake({"k0": gone, "k1": busy, "k2": "ok", "k3": "ok"})
    monkeypatch.setattr(genai, "Client", fake)
    gemini = embed.Gemini(["k0", "k1", "k2", "k3"])
    made = gemini.embed(["a fact", "another fact"])
    assert len(made) == 2 * embed.DIMS
    # Each text its own content (gemini-embedding-2 joins a list into one); facts as documents.
    assert fake.asked == [("k0", "RETRIEVAL_DOCUMENT", 2), ("k1", "RETRIEVAL_DOCUMENT", 2),
                          ("k2", "RETRIEVAL_DOCUMENT", 2)]  # fmt: skip
    fake.asked.clear()
    gemini.embed(["a question"], query=True)
    # The next request starts one key on, past the refused key (a day) and the busy one (a minute).
    assert fake.asked == [("k2", "RETRIEVAL_QUERY", 1)]


def test_the_settings_pick_gemini_when_there_are_google_keys(tmp_path: Path) -> None:
    from pa_sakha_core.settings import Settings

    def settings(**values: object) -> Settings:
        return Settings(_env_file=None, environment="test", embedding_dir=tmp_path, **values)  # pyright: ignore[reportCallIssue, reportArgumentType]

    assert isinstance(embed.from_settings(settings(gemini_api_keys="k1,k2")), embed.Gemini)
    assert embed.from_settings(settings(gemini_api_keys="k1", embedding_model="local")) is None
    assert embed.from_settings(settings()) is None  # no key and no local files: lexical alone
