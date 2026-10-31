"""Vendor adapters for the speech benchmark. Request shapes follow each vendor's API reference
as checked on 2026-09-26 (URLs in evals/README.md); model ids are defaults, overridable per run.

Data use differs by vendor and the founder's voice is personal data: Deepgram gets
`mip_opt_out=true` on every request; ElevenLabs and Sarvam train on inputs unless the account
opt-out is set, which the README makes a precondition; Gemini must use a paid-tier key.
"""

import base64
import io
import re
import wave
from typing import Any
from xml.sax.saxutils import escape

import httpx2

INDIC_REGION = {"ne": "ne-IN", "hi": "hi-IN", "en": "en-IN"}  # Sarvam's language codes


class EngineError(RuntimeError):
    pass


def _json(response: httpx2.Response) -> Any:
    if response.status_code >= 400:
        # Status only: vendor error bodies can echo request content.
        raise EngineError(f"HTTP {response.status_code}")
    return response.json()


def _audio(response: httpx2.Response) -> bytes:
    if response.status_code >= 400:
        raise EngineError(f"HTTP {response.status_code}")
    return response.content


class DeepgramStt:
    name = "deepgram"

    def __init__(self, client: httpx2.AsyncClient, key: str, model: str = "nova-3") -> None:
        self._client, self._key, self._model = client, key, model

    async def transcribe(self, audio: bytes, mime: str, language: str) -> str:
        response = await self._client.post(
            "https://api.deepgram.com/v1/listen",
            params={"model": self._model, "language": language, "mip_opt_out": "true"},
            headers={"Authorization": f"Token {self._key}", "Content-Type": mime},
            content=audio,
        )
        return _json(response)["results"]["channels"][0]["alternatives"][0]["transcript"]


class ElevenLabsStt:
    name = "elevenlabs"

    def __init__(self, client: httpx2.AsyncClient, key: str, model: str = "scribe_v2") -> None:
        self._client, self._key, self._model = client, key, model

    async def transcribe(self, audio: bytes, mime: str, language: str) -> str:
        response = await self._client.post(
            "https://api.elevenlabs.io/v1/speech-to-text",
            headers={"xi-api-key": self._key},
            data={"model_id": self._model, "language_code": language},
            files={"file": ("clip", audio, mime)},
        )
        return _json(response)["text"]


class SarvamStt:
    """`mode="codemix"` keeps English words in Latin and Indic words in native script."""

    def __init__(
        self,
        client: httpx2.AsyncClient,
        key: str,
        mode: str = "transcribe",
        model: str = "saaras:v3",
    ) -> None:
        self._client, self._key, self._mode, self._model = client, key, mode, model
        self.name = "sarvam" if mode == "transcribe" else f"sarvam-{mode}"

    async def transcribe(self, audio: bytes, mime: str, language: str) -> str:
        response = await self._client.post(
            "https://api.sarvam.ai/speech-to-text",
            headers={"api-subscription-key": self._key},
            data={
                "model": self._model,
                "language_code": INDIC_REGION[language],
                "mode": self._mode,
            },
            files={"file": ("clip", audio, mime)},
        )
        return _json(response)["transcript"]


class GroqWhisperStt:
    """The app's listener (ADR 0035), on the eval Groq keys; Groq keeps nothing with zero data
    retention on."""

    def __init__(self, client: httpx2.AsyncClient, key: str, model: str) -> None:
        self._client, self._key, self._model = client, key, model
        self.name = "groq-whisper" if model == "whisper-large-v3" else "groq-whisper-turbo"

    async def transcribe(self, audio: bytes, mime: str, language: str) -> str:
        response = await self._client.post(
            "https://api.groq.com/openai/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {self._key}"},
            data={"model": self._model, "language": language},
            files={"file": ("clip.wav", audio, mime)},
        )
        return _json(response)["text"]


GEMINI = "https://generativelanguage.googleapis.com/v1beta/models"
TRANSCRIBE_PROMPT = (
    "Transcribe this audio verbatim. Write Nepali and Hindi words in Devanagari and English "
    "words in Latin script, as the speaker would type them. Output only the transcript."
)


class GeminiStt:
    name = "gemini"

    def __init__(
        self, client: httpx2.AsyncClient, key: str, model: str = "gemini-3.8-flash"
    ) -> None:
        self._client, self._key, self._model = client, key, model

    async def transcribe(self, audio: bytes, mime: str, language: str) -> str:
        del language  # the prompt asks for the speaker's own scripts instead
        body = {
            "contents": [
                {
                    "parts": [
                        {"text": TRANSCRIBE_PROMPT},
                        {
                            "inline_data": {
                                "mime_type": mime,
                                "data": base64.b64encode(audio).decode(),
                            }
                        },
                    ]
                }
            ]
        }
        response = await self._client.post(
            f"{GEMINI}/{self._model}:generateContent",
            headers={"x-goog-api-key": self._key},
            json=body,
        )
        parts = _json(response)["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in parts).strip()


class ElevenLabsTts:
    name = "elevenlabs"

    def __init__(
        self, client: httpx2.AsyncClient, key: str, voice_id: str, model: str = "eleven_v3"
    ) -> None:
        self._client, self._key, self._voice, self._model = client, key, voice_id, model

    async def synthesize(self, text: str, language: str) -> tuple[bytes, str]:
        del (
            language
        )  # eleven_v3 detects the language; whether it honours language_code is unverified
        response = await self._client.post(
            f"https://api.elevenlabs.io/v1/text-to-speech/{self._voice}",
            params={"output_format": "mp3_44100_128"},
            headers={"xi-api-key": self._key},
            json={"text": text, "model_id": self._model},
        )
        return _audio(response), ".mp3"


class GeminiTts:
    name = "gemini"

    def __init__(
        self,
        client: httpx2.AsyncClient,
        key: str,
        model: str = "gemini-3.8-flash-tts",
        voice: str = "Kore",
    ) -> None:
        self._client, self._key, self._model, self._voice = client, key, model, voice

    async def synthesize(self, text: str, language: str) -> tuple[bytes, str]:
        del language
        body = {
            "contents": [{"role": "user", "parts": [{"text": text}]}],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {"voiceConfig": {"voice": self._voice}},
            },
        }
        response = await self._client.post(
            f"{GEMINI}/{self._model}:generateContent",
            headers={"x-goog-api-key": self._key},
            json=body,
        )
        data = _json(response)["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]
        audio = base64.b64decode(data)
        # 3.8 TTS returns a WAV file; older models returned bare 24 kHz 16-bit mono PCM.
        return (audio if audio[:4] == b"RIFF" else pcm_to_wav(audio, 24_000)), ".wav"


def pcm_to_wav(pcm: bytes, rate: int) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(pcm)
    return buffer.getvalue()


AZURE_VOICES = {"ne": ("ne-NP", "ne-NP-HemkalaNeural"), "hi": ("hi-IN", "hi-IN-SwaraNeural"),
                "en": ("en-IN", "en-IN-NeerjaNeural")}  # fmt: skip


class AzureTts:
    name = "azure"

    def __init__(self, client: httpx2.AsyncClient, key: str, region: str) -> None:
        if not re.fullmatch(r"[a-z0-9]+", region):
            raise ValueError(f"not an Azure region name: {region!r}")  # it becomes a hostname
        self._client, self._key, self._region = client, key, region

    async def synthesize(self, text: str, language: str) -> tuple[bytes, str]:
        locale, voice = AZURE_VOICES[language]
        ssml = (
            f"<speak version='1.0' xml:lang='{locale}'>"
            f"<voice name='{voice}'>{escape(text)}</voice></speak>"
        )
        response = await self._client.post(
            f"https://{self._region}.tts.speech.microsoft.com/cognitiveservices/v1",
            headers={
                "Ocp-Apim-Subscription-Key": self._key,
                "Content-Type": "application/ssml+xml",
                "X-Microsoft-OutputFormat": "riff-24khz-16bit-mono-pcm",
                "User-Agent": "pa-sakha-bench",
            },
            content=ssml.encode(),
        )
        return _audio(response), ".wav"
