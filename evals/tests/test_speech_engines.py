"""Each adapter against a mock transport: the request matches the vendor's documented shape,
and the response is parsed from the documented path."""

import base64
import json
from collections.abc import Callable
from urllib.parse import parse_qs

import httpx2
import pytest

from pa_sakha_evals.speech.engines import (
    AzureTts,
    DeepgramStt,
    ElevenLabsStt,
    ElevenLabsTts,
    EngineError,
    GeminiStt,
    GeminiTts,
    GroqWhisperStt,
    SarvamStt,
    pcm_to_wav,
)

Handler = Callable[[httpx2.Request], httpx2.Response]


def _client(handler: Handler, seen: list[httpx2.Request]) -> httpx2.AsyncClient:
    def record(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return handler(request)

    return httpx2.AsyncClient(transport=httpx2.MockTransport(record))


def _ok(body: object) -> Handler:
    return lambda request: httpx2.Response(200, json=body)


async def test_deepgram_opts_out_of_model_improvement_on_every_request() -> None:
    seen: list[httpx2.Request] = []
    body = {"results": {"channels": [{"alternatives": [{"transcript": "भोलि सात बजे"}]}]}}
    text = await DeepgramStt(_client(_ok(body), seen), "k").transcribe(b"RIFF", "audio/wav", "ne")
    assert text == "भोलि सात बजे"
    [request] = seen
    query = parse_qs(request.url.query.decode())
    assert query == {"model": ["nova-3"], "language": ["ne"], "mip_opt_out": ["true"]}
    assert request.headers["authorization"] == "Token k"
    assert request.headers["content-type"] == "audio/wav"
    assert request.content == b"RIFF"


async def test_groq_whisper_names_the_model_and_the_language() -> None:
    seen: list[httpx2.Request] = []
    engine = GroqWhisperStt(_client(_ok({"text": "भोलि"}), seen), "k", "whisper-large-v3-turbo")
    assert engine.name == "groq-whisper-turbo"
    assert await engine.transcribe(b"RIFF", "audio/wav", "ne") == "भोलि"
    [request] = seen
    assert request.url.path == "/openai/v1/audio/transcriptions"
    assert request.headers["authorization"] == "Bearer k"
    form = request.content.decode(errors="replace")
    assert "whisper-large-v3-turbo" in form and 'name="language"\r\n\r\nne' in form


async def test_elevenlabs_stt_uploads_multipart_with_the_scribe_model() -> None:
    seen: list[httpx2.Request] = []
    engine = ElevenLabsStt(_client(_ok({"text": "hello"}), seen), "k")
    assert await engine.transcribe(b"RIFF", "audio/wav", "ne") == "hello"
    [request] = seen
    assert request.url.path == "/v1/speech-to-text"
    assert request.headers["xi-api-key"] == "k"
    form = request.content.decode(errors="replace")
    assert 'name="model_id"' in form and "scribe_v2" in form and 'name="file"' in form


async def test_sarvam_uses_indian_language_codes_and_the_chosen_mode() -> None:
    seen: list[httpx2.Request] = []
    engine = SarvamStt(_client(_ok({"transcript": "आज gym"}), seen), "k", mode="codemix")
    assert engine.name == "sarvam-codemix"
    assert await engine.transcribe(b"RIFF", "audio/wav", "ne") == "आज gym"
    form = seen[0].content.decode(errors="replace")
    assert "ne-IN" in form and "codemix" in form and "saaras:v3" in form
    assert seen[0].headers["api-subscription-key"] == "k"


async def test_gemini_stt_sends_inline_audio_and_joins_text_parts() -> None:
    seen: list[httpx2.Request] = []
    body = {"candidates": [{"content": {"parts": [{"text": "भोलि "}, {"text": "meeting"}]}}]}
    engine = GeminiStt(_client(_ok(body), seen), "k")
    assert await engine.transcribe(b"RIFF", "audio/wav", "ne") == "भोलि meeting"
    [request] = seen
    assert request.url.path.endswith("/models/gemini-3.8-flash:generateContent")
    sent = json.loads(request.content)["contents"][0]["parts"][1]["inline_data"]
    assert sent == {"mime_type": "audio/wav", "data": base64.b64encode(b"RIFF").decode()}


async def test_errors_carry_the_status_only() -> None:
    seen: list[httpx2.Request] = []
    failing = _client(lambda r: httpx2.Response(400, json={"detail": "echo: private text"}), seen)
    with pytest.raises(EngineError, match="HTTP 400") as caught:
        await DeepgramStt(failing, "k").transcribe(b"x", "audio/wav", "ne")
    assert "private" not in str(caught.value)


@pytest.mark.parametrize("payload", [pcm_to_wav(b"\x00\x00" * 10, 24_000), b"\x00\x00" * 10])
async def test_gemini_tts_keeps_wav_and_wraps_bare_pcm(payload: bytes) -> None:
    seen: list[httpx2.Request] = []
    inline = {"inlineData": {"data": base64.b64encode(payload).decode()}}
    body = {"candidates": [{"content": {"parts": [inline]}}]}
    audio, ext = await GeminiTts(_client(_ok(body), seen), "k").synthesize("नमस्ते", "ne")
    assert ext == ".wav" and audio[:4] == b"RIFF"
    config = json.loads(seen[0].content)["generationConfig"]
    assert config["responseModalities"] == ["AUDIO"]
    assert config["speechConfig"] == {"voiceConfig": {"voice": "Kore"}}


async def test_azure_tts_escapes_text_into_ssml_with_the_nepali_voice() -> None:
    seen: list[httpx2.Request] = []
    client = _client(lambda r: httpx2.Response(200, content=b"RIFFaudio"), seen)
    audio, ext = await AzureTts(client, "k", "centralindia").synthesize("A & B <ok>", "ne")
    assert (audio, ext) == (b"RIFFaudio", ".wav")
    [request] = seen
    assert request.url.host == "centralindia.tts.speech.microsoft.com"
    ssml = request.content.decode()
    assert "ne-NP-HemkalaNeural" in ssml and "A &amp; B &lt;ok&gt;" in ssml
    assert request.headers["x-microsoft-outputformat"] == "riff-24khz-16bit-mono-pcm"


def test_azure_rejects_a_region_that_is_not_a_plain_name() -> None:
    with pytest.raises(ValueError, match="region"):
        AzureTts(httpx2.AsyncClient(), "k", "attacker.example/x")


async def test_elevenlabs_tts_posts_to_the_voice_with_v3() -> None:
    seen: list[httpx2.Request] = []
    client = _client(lambda r: httpx2.Response(200, content=b"ID3mp3"), seen)
    engine = ElevenLabsTts(client, "k", "voice123")
    assert await engine.synthesize("hi", "en") == (b"ID3mp3", ".mp3")
    [request] = seen
    assert request.url.path == "/v1/text-to-speech/voice123"
    assert json.loads(request.content) == {"text": "hi", "model_id": "eleven_v3"}
