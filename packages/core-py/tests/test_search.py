"""Which keys a search asks (report 49 section 5.2): most free keys may not use the searcher's
model, and a key Google refused is not asked again by the next search."""

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest
from google import genai
from google.genai import errors

from pa_sakha_core import search
from pa_sakha_core.llm.registry import load_registry
from pa_sakha_core.search import SearchError

NOW = datetime(2026, 11, 5, 3, 0, tzinfo=UTC)
GONE = {"error": {"code": 404, "message": "no longer available to new users"}}
BUSY = {"error": {"code": 503, "message": "overloaded"}}
INVALID = {
    "error": {
        "code": 400, "message": "API key not valid.", "status": "INVALID_ARGUMENT",
        "details": [{"reason": "API_KEY_INVALID"}],
    }
}  # fmt: skip


class Google:
    """A stand-in for google-genai's client: each key answers as `answers` says."""

    def __init__(self, answers: dict[str, Any]) -> None:
        self.answers = answers
        self.asked: list[str] = []
        self.configs: list[Any] = []

    def __call__(self, *, api_key: str, http_options: Any) -> Any:
        async def generate_content(*, config: Any, **_: Any) -> Any:
            self.asked.append(api_key)
            self.configs.append(config)
            answer = self.answers[api_key]
            if isinstance(answer, Exception):
                raise answer
            return SimpleNamespace(text=answer, candidates=[], usage_metadata=None)

        async def aclose() -> None:
            return None

        models = SimpleNamespace(generate_content=generate_content)
        return SimpleNamespace(aio=SimpleNamespace(models=models, aclose=aclose))


def in_order(keys: range, k: int) -> list[int]:
    return list(keys)[:k]


@pytest.fixture
def chain(monkeypatch: pytest.MonkeyPatch) -> search.Chain:
    monkeypatch.setattr(search, "_pools", {})  # each test's own process, as it were
    monkeypatch.setattr(search.random, "sample", in_order)
    searcher = next(iter(load_registry().searchers.values()))
    return [("grounded", searcher, ["k0", "k1", "k2", "k3", "k4", "k5"])]


async def test_a_refused_key_does_not_count_and_is_not_asked_again(
    monkeypatch: pytest.MonkeyPatch, chain: search.Chain
) -> None:
    gone = errors.ClientError(404, GONE)
    invalid = errors.ClientError(400, INVALID)  # a deleted or expired key
    answers = {"k0": invalid, "k1": gone, "k2": gone, "k3": "Found it.", "k4": "x", "k5": "y"}
    google = Google(answers)
    monkeypatch.setattr(genai, "Client", google)
    found = await search.search(chain, "Nepal news today", "English", NOW)
    assert found.text == "Found it." and google.asked == ["k0", "k1", "k2", "k3"]
    # 2.5 Flash is asked not to think first (the registry's thinking_budget).
    assert {c.thinking_config.thinking_budget for c in google.configs} == {0}
    google.asked.clear()
    # The next search starts one key on (k1) and skips the keys that rest for the day.
    await search.search(chain, "Nepal news today", "English", NOW)
    assert google.asked == ["k3"]


async def test_three_failures_that_are_not_the_keys_fault_end_the_search(
    monkeypatch: pytest.MonkeyPatch, chain: search.Chain
) -> None:
    busy = errors.ServerError(503, BUSY)
    google = Google({f"k{i}": busy for i in range(6)})
    monkeypatch.setattr(genai, "Client", google)
    with pytest.raises(SearchError):
        await search.search(chain, "Nepal news today", "English", NOW)
    assert google.asked == ["k0", "k1", "k2"]
    # A busy key is not rested: the next search may ask it again.
    google.asked.clear()
    with pytest.raises(SearchError):
        await search.search(chain, "Nepal news today", "English", NOW)
    assert google.asked == ["k1", "k2", "k3"]


async def test_refusals_are_capped(monkeypatch: pytest.MonkeyPatch, chain: search.Chain) -> None:
    name, searcher, _ = chain[0]
    keys = [f"k{i}" for i in range(15)]
    google = Google(dict.fromkeys(keys, errors.ClientError(404, GONE)))
    monkeypatch.setattr(genai, "Client", google)
    with pytest.raises(SearchError):
        await search.search([(name, searcher, keys)], "Nepal news today", "English", NOW)
    assert len(google.asked) == search.REFUSED_TRIES


async def test_cite_markers_written_into_the_answer_are_not_read_aloud(
    monkeypatch: pytest.MonkeyPatch, chain: search.Chain
) -> None:
    answer = "आईजीपी नियुक्त गरेको छ [cite: २, ४]. सुनका सिक्का बिक्री हुने [cite: 3]."
    google = Google(dict.fromkeys([f"k{i}" for i in range(6)], answer))
    monkeypatch.setattr(genai, "Client", google)
    found = await search.search(chain, "Nepal news today", "Nepali, in Devanagari", NOW)
    assert found.text == "आईजीपी नियुक्त गरेको छ. सुनका सिक्का बिक्री हुने."


async def test_gemma_searches_when_no_key_opens_2_5_flash(monkeypatch: pytest.MonkeyPatch) -> None:
    """2.5 Flash answers on 12 of the 42 free keys and ends on 2026-12-01; Gemma 4 26B, next in
    the registry, grounds on 36 of them, and only with thinking MINIMAL (report 50 section 4)."""
    monkeypatch.setattr(search, "_pools", {})
    monkeypatch.setattr(search.random, "sample", in_order)
    keys = ["k0", "k1", "k2"]
    chain = [(name, s, keys) for name, s in load_registry().searchers.items()]
    assert [s.model for _, s, _ in chain] == ["gemini-2.5-flash", "gemma-4-26b-a4b-it"]
    asked: list[tuple[str, Any]] = []

    def client(*, api_key: str, http_options: Any) -> Any:
        async def generate_content(*, model: str, config: Any, **_: Any) -> Any:
            asked.append((model, config.thinking_config))
            if model == "gemini-2.5-flash":
                raise errors.ClientError(404, GONE)
            return SimpleNamespace(text="Found it.", candidates=[], usage_metadata=None)

        async def aclose() -> None:
            return None

        models = SimpleNamespace(generate_content=generate_content)
        return SimpleNamespace(aio=SimpleNamespace(models=models, aclose=aclose))

    monkeypatch.setattr(genai, "Client", client)
    found = await search.search(chain, "Nepal news today", "English", NOW)
    assert found.text == "Found it." and found.call.model == "gemma-4-26b-a4b-it"
    assert [m for m, _ in asked] == ["gemini-2.5-flash"] * 3 + ["gemma-4-26b-a4b-it"]
    gemma = asked[-1][1]
    assert gemma.thinking_level == "MINIMAL" and gemma.thinking_budget is None
