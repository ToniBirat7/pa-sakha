from collections.abc import AsyncGenerator
from decimal import Decimal
from typing import cast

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


@pytest.fixture(autouse=True)
def rested_voices(monkeypatch: pytest.MonkeyPatch) -> None:
    """Each test starts with no voice resting: the rests are kept per process."""
    import pa_sakha_core.speaking as speaking
    from pa_sakha_core import speech
    from pa_sakha_core.speech import Rests

    monkeypatch.setattr(speaking, "VOICE_RESTS", Rests(1))
    monkeypatch.setattr(speech, "_asked", {})
    monkeypatch.setattr(speech, "_refused", {})
    monkeypatch.setattr(speech, "_turn", {})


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


def gemini_settings(gemini: list[str], azure: list[str] = []) -> Settings:  # noqa: B006
    return Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        environment="test",
        gemini_api_keys=gemini,
        azure_speech_api_keys=azure,
    )


def gemini_ok(pcm: bytes = b"\x00\x01" * 240) -> httpx2.Response:
    import base64

    data = base64.b64encode(pcm).decode()
    return httpx2.Response(
        200, json={"candidates": [{"content": {"parts": [{"inlineData": {"data": data}}]}}]}
    )


async def test_gemini_says_it_as_wav_with_the_style_beside_the_text() -> None:
    seen: list[httpx2.Request] = []
    http = client([httpx2.Response(503), gemini_ok()], seen)
    said = await create_speaker(REGISTRY, gemini_settings(["g1", "g2"]), http)(
        "Aaja teen ota kaam cha."
    )
    assert said.kind == "audio/wav" and said.audio.startswith(b"RIFF")
    assert seen[0].url.path == "/v1beta/models/gemini-3.8-flash-tts:generateContent"
    body = seen[1].read().decode()
    # The voice reads its text aloud, so the style is never in it (2026-11-03).
    assert '"text":"Aaja teen ota kaam cha."' in body.replace(": ", ":")
    assert '"speechMetadata"' in body and "Kathmandu" in body
    assert '"voiceName":"Aoede"' in body.replace(": ", ":")
    assert '"mimeType":"AUDIO_MP3"' in body.replace(": ", ":")
    assert (said.call.tier, said.call.endpoint, said.call.fallback) == ("tts", "gemini", False)


async def test_when_the_voice_model_is_busy_the_lighter_one_says_it() -> None:
    seen: list[httpx2.Request] = []
    http = client([httpx2.Response(503)] * 4 + [gemini_ok()], seen)
    said = await create_speaker(REGISTRY, gemini_settings([f"g{i}" for i in range(6)]), http)(
        "ठिक छ।"
    )
    assert seen[-1].url.path == "/v1beta/models/gemini-3.8-flash-lite-tts:generateContent"
    assert (said.call.endpoint, said.call.fallback) == ("gemini_lite", True)


async def test_a_voice_that_said_nothing_rests_so_the_next_sentence_waits_on_it_no_more() -> None:
    seen: list[httpx2.Request] = []
    http = client([httpx2.Response(429)] * 4 + [gemini_ok(), gemini_ok()], seen)
    speak = create_speaker(REGISTRY, gemini_settings([f"g{i}" for i in range(6)]), http)
    assert (await speak("Pahilo.")).call.endpoint == "gemini_lite"
    seen.clear()
    assert (await speak("Dosro.")).call.endpoint == "gemini_lite"
    assert [r.url.path for r in seen] == [
        "/v1beta/models/gemini-3.8-flash-lite-tts:generateContent"
    ]


async def test_a_key_over_its_limit_rests_a_minute_and_the_voice_goes_on_with_the_others() -> None:
    # Report 48 D8: one 429 rested the whole voice two minutes; now only that key, a minute.
    seen: list[httpx2.Request] = []
    http = client([httpx2.Response(429), gemini_ok(), gemini_ok()], seen)
    speak = create_speaker(REGISTRY, gemini_settings(["g0", "g1"]), http)
    assert (await speak("Pahilo.")).call.endpoint == "gemini"
    assert [r.headers["x-goog-api-key"] for r in seen] == ["g0", "g1"]
    seen.clear()
    assert (await speak("Dosro.")).call.endpoint == "gemini"
    assert [r.headers["x-goog-api-key"] for r in seen] == ["g1"]


async def test_a_key_asked_three_times_this_minute_is_passed_over() -> None:
    # Report 48 D9: the free voices take about three requests a minute a key.
    seen: list[httpx2.Request] = []
    http = client([gemini_ok()] * 5, seen)
    speak = create_speaker(REGISTRY, gemini_settings(["g0", "g1"]), http)
    for text in ["Ek.", "Dui.", "Tin.", "Char.", "Panch."]:
        await speak(text)
    used = [r.headers["x-goog-api-key"] for r in seen]
    assert used[:4] == ["g0", "g1", "g0", "g1"]
    # g0 and g1 were each asked twice; the fifth sentence rotates on to whichever is fresher.
    assert used.count("g0") <= 3 and used.count("g1") <= 3


async def test_no_gemini_answer_and_no_azure_key_leaves_it_to_the_device() -> None:
    seen: list[httpx2.Request] = []
    http = client([httpx2.Response(429)] * 8, seen)
    with pytest.raises(NotSaidError):
        await create_speaker(REGISTRY, gemini_settings(["g1", "g2"]), http)("Hello.")


async def test_a_slow_voice_uses_up_its_share_and_the_next_one_says_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import pa_sakha_core.speaking as speaking

    # The first try takes 9 s of the 8 s share (the rests and the key rotation read it too).
    clock = iter([0.0, 0.0, 0.0, 0.0])
    monkeypatch.setattr(speaking.time, "monotonic", lambda: next(clock, 9.0))
    seen: list[httpx2.Request] = []
    http = client([httpx2.Response(503), gemini_ok()], seen)
    said = await create_speaker(REGISTRY, gemini_settings(["g1", "g2", "g3"]), http)("Hello.")
    assert [r.url.path.split("/")[-1] for r in seen] == [
        "gemini-3.8-flash-tts:generateContent",
        "gemini-3.8-flash-lite-tts:generateContent",
    ]
    assert said.call.endpoint == "gemini_lite"


async def test_a_wav_from_the_voice_is_not_wrapped_again() -> None:
    import io
    import wave

    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(b"\x00\x01" * 240)
    http = client([gemini_ok(out.getvalue())], [])
    said = await create_speaker(REGISTRY, gemini_settings(["g1"]), http)("Hello.")
    assert said.audio == out.getvalue()


async def test_a_400_from_gemini_hands_the_sentence_to_the_next_voice() -> None:
    # Google answers 400 for a bad key too, so it is not taken as the text refused.
    seen: list[httpx2.Request] = []
    http = client([httpx2.Response(400), gemini_ok()], seen)
    said = await create_speaker(REGISTRY, gemini_settings(["g1", "g2"]), http)("Hello.")
    assert [r.url.path.split("/")[-1] for r in seen] == [
        "gemini-3.8-flash-tts:generateContent",
        "gemini-3.8-flash-lite-tts:generateContent",
    ]
    assert said.call.endpoint == "gemini_lite"


async def test_an_mp3_from_the_voice_goes_out_as_mp3() -> None:
    mp3 = b"ID3\x03\x00\x00\x00\x00\x00\x00" + b"\xff\xfb" * 100
    said = await create_speaker(REGISTRY, gemini_settings(["g1"]), client([gemini_ok(mp3)], []))(
        "Hello."
    )
    assert (said.kind, said.audio) == ("audio/mpeg", mp3)


def gemini_stream(*pieces: bytes) -> httpx2.Response:
    import base64
    import json

    lines = [
        "data: "
        + json.dumps(
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "inlineData": {
                                        "mimeType": "audio/l16; rate=24000; channels=1",
                                        "data": base64.b64encode(p).decode(),
                                    }
                                }
                            ]
                        }
                    }
                ]
            }
        )
        for p in pieces
    ]
    return httpx2.Response(200, content="\r\n\r\n".join(lines).encode() + b"\r\n\r\n")


async def test_a_sentence_streams_as_pcm_from_the_first_voice_that_starts() -> None:
    from pa_sakha_core.llm.runtime import MeteredCall
    from pa_sakha_core.speaking import create_streamer, streamed_wav_head

    seen: list[httpx2.Request] = []
    http = client([httpx2.Response(429), gemini_stream(b"\x01\x00" * 4, b"\x02\x00" * 4)], seen)
    calls: list[MeteredCall] = []
    stream = create_streamer(REGISTRY, gemini_settings(["g1", "g2"]), http)
    pieces = [p async for p in stream("Aaja teen ota kaam cha.", calls)]
    assert pieces == [b"\x01\x00" * 4, b"\x02\x00" * 4]
    assert seen[1].url.path == "/v1beta/models/gemini-3.8-flash-tts:streamGenerateContent"
    assert seen[1].url.params["alt"] == "sse"
    body = seen[1].read().decode().replace(": ", ":")
    assert '"voiceName":"Aoede"' in body and "AUDIO_MP3" not in body  # PCM, as measured
    assert [(c.tier, c.endpoint, c.fallback) for c in calls] == [("tts", "gemini", False)]
    head = streamed_wav_head()
    assert len(head) == 44 and head[40:44] == b"\xff\xff\xff\xff"


async def test_a_stream_no_voice_starts_raises_before_any_audio() -> None:
    from pa_sakha_core.llm.runtime import MeteredCall
    from pa_sakha_core.speaking import create_streamer

    seen: list[httpx2.Request] = []
    http = client([httpx2.Response(503)] * 8, seen)
    calls: list[MeteredCall] = []
    stream = create_streamer(REGISTRY, gemini_settings(["g1", "g2"]), http)
    with pytest.raises(NotSaidError):
        _ = [p async for p in stream("Hello.", calls)]
    assert calls == []
    # Both Gemini voices were tried, each on its keys, and nothing else.
    assert {r.url.path.split("/")[-1] for r in seen} == {
        "gemini-3.8-flash-tts:streamGenerateContent",
        "gemini-3.8-flash-lite-tts:streamGenerateContent",
    }


async def test_a_voice_that_does_not_start_a_stream_in_time_is_not_waited_on_whole() -> None:
    import asyncio
    import time

    from pa_sakha_core.speaking import STREAM_FIRST_S, create_speaker, create_streamer

    async def slow(request: httpx2.Request) -> httpx2.Response:
        await asyncio.sleep(30)
        return gemini_stream(b"late")

    http = httpx2.AsyncClient(transport=httpx2.MockTransport(slow))
    settings = gemini_settings(["g1"])
    started = time.monotonic()
    with pytest.raises(NotSaidError):
        _ = [p async for p in create_streamer(REGISTRY, settings, http)("Hello.", [])]
    assert time.monotonic() - started < STREAM_FIRST_S + 1
    # The voice that missed rests: the sentence asked for whole goes to the next one at once.
    seen: list[httpx2.Request] = []
    said = await create_speaker(REGISTRY, settings, client([gemini_ok()], seen))("Hello.")
    assert said.call.endpoint == "gemini_lite"
    assert [r.url.path.split("/")[-1] for r in seen] == [
        "gemini-3.8-flash-lite-tts:generateContent"
    ]


async def test_a_stream_is_metered_as_it_starts_so_one_cut_off_still_counts() -> None:
    from pa_sakha_core.llm.runtime import MeteredCall
    from pa_sakha_core.speaking import create_streamer

    http = client([gemini_stream(b"\x01\x00" * 4, b"\x02\x00" * 4)], [])
    calls: list[MeteredCall] = []
    made = create_streamer(REGISTRY, gemini_settings(["g1"]), http)("Hello.", calls)
    pieces = cast(AsyncGenerator[bytes], made)
    assert await anext(pieces) == b"\x01\x00" * 4
    await pieces.aclose()  # the player went away after the first sound
    assert [c.endpoint for c in calls] == ["gemini"]
