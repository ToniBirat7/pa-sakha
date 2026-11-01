from decimal import Decimal

import httpx2
import pytest

from pa_sakha_core.llm.registry import load_registry
from pa_sakha_core.settings import Settings
from pa_sakha_core.speaking import (
    NoSpeakerError,
    NotSaidError,
    create_speaker,
    script,
    speakers,
    ssml,
)

REGISTRY = load_registry()
AZURE = REGISTRY.speakers["azure"]


def settings(*keys: str) -> Settings:
    return Settings(_env_file=None, environment="test", azure_speech_api_keys=list(keys))  # pyright: ignore[reportCallIssue]


def client(answers: list[httpx2.Response], seen: list[httpx2.Request]) -> httpx2.AsyncClient:
    def handle(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return answers.pop(0)

    return httpx2.AsyncClient(transport=httpx2.MockTransport(handle))


def ok() -> httpx2.Response:
    return httpx2.Response(200, content=b"ID3 audio", headers={"content-type": "audio/mpeg"})


def test_a_sentence_is_said_in_the_voice_for_its_script() -> None:
    assert script("भोलि बिहान सीता दिदीलाई फोन गर्नु।") == "deva"
    assert script("Bholi bihana Sita didi lai phone garnu chha.") == "latn"
    # Mixed: any Devanagari takes the Nepali voice, which also reads Latin words.
    assert script("Call सीता at 9.") == "deva"
    said = ssml(AZURE, "Rent is <due> & paid.")
    assert "en-IN-NeerjaNeural" in said
    assert "Rent is &lt;due&gt; &amp; paid." in said
    assert "ne-NP-HemkalaNeural" in ssml(AZURE, "ठिक छ।")


async def test_a_busy_key_hands_the_sentence_to_the_next() -> None:
    seen: list[httpx2.Request] = []
    http = client([httpx2.Response(429), ok()], seen)
    said = await create_speaker(REGISTRY, settings("k1", "k2"), http)("Call Sita first.")
    assert said.audio == b"ID3 audio"
    assert [r.headers["ocp-apim-subscription-key"] for r in seen] == ["k1", "k2"]
    assert str(seen[0].url) == (
        "https://centralindia.tts.speech.microsoft.com/cognitiveservices/v1"
    )
    assert seen[1].headers["x-microsoft-outputformat"] == "audio-24khz-48kbitrate-mono-mp3"
    assert b"Call Sita first." in seen[1].content
    call = said.call
    assert (call.tier, call.endpoint, call.model, call.zdr) == (
        "tts",
        "azure",
        "en-IN-NeerjaNeural",
        True,
    )
    assert call.cost_usd == Decimal("0.000256")  # 16 characters at $16 a million


async def test_a_refused_text_is_not_tried_again() -> None:
    seen: list[httpx2.Request] = []
    http = client([httpx2.Response(400)], seen)
    with pytest.raises(ValueError):
        await create_speaker(REGISTRY, settings("k1", "k2"), http)("Hello.")
    assert len(seen) == 1


async def test_no_answer_anywhere_is_not_said() -> None:
    seen: list[httpx2.Request] = []
    http = client([httpx2.Response(503), httpx2.Response(200)], seen)
    with pytest.raises(NotSaidError):
        await create_speaker(REGISTRY, settings("k1", "k2"), http)("Hello.")
    assert len(seen) == 2  # an empty 200 is no answer either


async def test_only_a_speaker_that_keeps_nothing_says_a_reply() -> None:
    kept = REGISTRY.model_copy(
        update={"speakers": {"azure": AZURE.model_copy(update={"zdr": False})}}
    )
    assert speakers(kept, settings("k1")) == []
    assert speakers(REGISTRY, settings()) == []  # no key, the device speaks
    with pytest.raises(NoSpeakerError):
        await create_speaker(REGISTRY, settings(), httpx2.AsyncClient())("Hello.")
