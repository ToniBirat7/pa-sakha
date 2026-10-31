from decimal import Decimal

import httpx2
import pytest

from pa_sakha_core.llm.registry import load_registry
from pa_sakha_core.settings import Settings
from pa_sakha_core.speech import (
    PRIMER,
    NoListenerError,
    NotHeardError,
    create_transcriber,
    listeners,
)

REGISTRY = load_registry()


def settings(*keys: str) -> Settings:
    return Settings(_env_file=None, environment="test", groq_api_keys=list(keys))  # pyright: ignore[reportCallIssue]


def client(answers: list[httpx2.Response], seen: list[httpx2.Request]) -> httpx2.AsyncClient:
    def handle(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return answers.pop(0)

    return httpx2.AsyncClient(transport=httpx2.MockTransport(handle))


def ok(text: str = " Bholi Sita lai phone garnu chha ", seconds: float = 4.0) -> httpx2.Response:
    return httpx2.Response(200, json={"text": text, "language": "nepali", "duration": seconds})


async def test_a_busy_key_hands_the_clip_to_the_next() -> None:
    seen: list[httpx2.Request] = []
    http = client([httpx2.Response(429), ok()], seen)
    transcribe = create_transcriber(REGISTRY, settings("k1", "k2"), http)
    heard = await transcribe(b"clip", "audio/webm")
    assert heard.text == "Bholi Sita lai phone garnu chha"
    assert [r.headers["authorization"] for r in seen] == ["Bearer k1", "Bearer k2"]
    assert seen[0].url.path == "/openai/v1/audio/transcriptions"
    assert b'name="model"\r\n\r\nwhisper-large-v3\r\n' in seen[1].content
    # Primed with fixed words in each way of writing, never anything the person said.
    assert PRIMER.encode() in seen[1].content
    assert (heard.call.tier, heard.call.endpoint, heard.call.fallback) == ("stt", "whisper", False)


async def test_when_large_fails_turbo_hears_it() -> None:
    seen: list[httpx2.Request] = []
    http = client([httpx2.Response(503), ok()], seen)
    heard = await create_transcriber(REGISTRY, settings("k1"), http)(b"clip", "audio/mp4")
    assert b"whisper-large-v3-turbo" in seen[1].content
    assert (heard.call.endpoint, heard.call.fallback) == ("whisper_turbo", True)
    assert b'filename="said.m4a"' in seen[1].content


async def test_a_refused_clip_is_not_tried_again() -> None:
    seen: list[httpx2.Request] = []
    http = client([httpx2.Response(400)], seen)
    with pytest.raises(ValueError):
        await create_transcriber(REGISTRY, settings("k1", "k2"), http)(b"clip", "audio/webm")
    assert len(seen) == 1


async def test_no_answer_anywhere_is_not_heard() -> None:
    seen: list[httpx2.Request] = []
    http = client([httpx2.Response(500)] * 4, seen)
    with pytest.raises(NotHeardError):
        await create_transcriber(REGISTRY, settings("k1", "k2"), http)(b"clip", "audio/webm")
    assert len(seen) == 4


async def test_only_a_listener_that_keeps_nothing_hears_a_person() -> None:
    kept = REGISTRY.model_copy(
        update={
            "listeners": {
                name: listener.model_copy(update={"zdr": False})
                for name, listener in REGISTRY.listeners.items()
            }
        }
    )
    assert listeners(kept, settings("k1")) == []
    with pytest.raises(NoListenerError):
        await create_transcriber(kept, settings("k1"), client([], []))(b"clip", "audio/webm")
    assert listeners(REGISTRY, settings()) == []  # no key, no microphone


def test_a_short_clip_is_billed_as_ten_seconds() -> None:
    paid = load_registry().listeners["whisper"]
    assert paid.cost(3) == paid.cost(10) == Decimal("0.111") * 10 / 3600
    assert paid.cost(60) == Decimal("0.111") * 60 / 3600
