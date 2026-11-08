"""Sakha's reply aloud in a voice from the cloud (report 36, step 3): one sentence at a time to a
speaker in the registry (`may_say`: one that keeps nothing, or Gemini's free voice under A-92),
in the voice for the sentence's script. The text and the audio live in memory for the request
and are never stored or logged by us; a person with no speaker hears the device voice."""

import asyncio
import base64
import io
import json
import logging
import re
import struct
import time
import wave
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Literal
from uuid import UUID
from xml.sax.saxutils import escape, quoteattr

import httpx2
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core import voice_tries
from pa_sakha_core.db.session import user_session
from pa_sakha_core.llm.keys import ATTEMPTS, Attempt
from pa_sakha_core.llm.registry import Registry, Speaker
from pa_sakha_core.llm.router import api_keys
from pa_sakha_core.llm.runtime import (
    BudgetExceededError,
    MeteredCall,
    budget_state,
    record_attempts,
    record_calls,
    spent_today,
)
from pa_sakha_core.safety import visible
from pa_sakha_core.settings import Settings
from pa_sakha_core.speech import (
    GEMINI,
    GEMINI_TRIES,
    GeminiAnswer,
    Rests,
    asked,
    attempted,
    keep_attempts,
    note_slots,
    refused,
    rotated,
)

log = logging.getLogger(__name__)

# One sentence of a reply (the client sends them as `readAlong` finds them), with room for a
# long one; a whole reply is never sent at once.
MAX_CHARS = 600
KIND = "audio/mpeg"
FORMAT = "audio-24khz-48kbitrate-mono-mp3"
type Script = Literal["deva", "latn"]

LANGS: dict[Script, str] = {"deva": "ne-NP", "latn": "en-IN"}
DEVANAGARI = re.compile(r"[\u0900-\u097f]")


class NotSaidError(RuntimeError):
    """No speaker could be reached; the device voice says the sentence instead."""


class NoSpeakerError(NotSaidError):
    """No speaker a reply may go to has a key: replies are said by the device."""


@dataclass(frozen=True)
class Said:
    audio: bytes
    call: MeteredCall
    kind: str = KIND


type Speak = Callable[[str], Awaitable[Said]]
# One sentence as 24 kHz mono 16-bit PCM in pieces as the voice makes them (report 43 step 4);
# raises `NotSaidError` before its first piece when no voice starts, and sets `call` at the end.
type Stream = Callable[[str, list[MeteredCall]], AsyncIterator[bytes]]


def script(text: str) -> Script:
    """The voice a sentence is said in: Nepali for any Devanagari, else the Latin one."""
    return "deva" if DEVANAGARI.search(text) else "latn"


def ssml(speaker: Speaker, text: str) -> str:
    voice = speaker.voices[script(text)]
    lang = LANGS[script(text)]
    return (
        f"<speak version='1.0' xml:lang={quoteattr(lang)}>"
        f"<voice name={quoteattr(voice)}>{escape(text)}</voice></speak>"
    )


def may_say(speaker: Speaker) -> bool:
    """Only a speaker that keeps nothing and does not train, or one the founder allowed by a
    recorded decision, says a reply (as `speech.may_hear`)."""
    return (speaker.zdr and not speaker.trains) or speaker.allowed_by is not None


def _keys(speaker: Speaker, settings: Settings) -> list[str]:
    if speaker.provider == "google":
        return api_keys(settings, "google")
    return list(dict.fromkeys(k.get_secret_value() for k in settings.azure_speech_api_keys))


def speakers(registry: Registry, settings: Settings) -> list[tuple[str, Speaker, list[str]]]:
    """The speakers a reply may go to, in order, each with its keys (`may_say`)."""
    return [
        (name, speaker, keys)
        for name, speaker in registry.speakers.items()
        if may_say(speaker)
        if (keys := note_slots(_keys(speaker, settings)))
    ]


def create_speaker(registry: Registry, settings: Settings, http: httpx2.AsyncClient) -> Speak:
    """The app's voice: each speaker in order, each of its keys in turn, until one answers. A
    refusal of the text itself is not tried again. A voice that said nothing rests (`Rests`), so
    the next sentences do not wait out its budget again."""
    chain = speakers(registry, settings)
    rests = VOICE_RESTS

    async def speak(text: str) -> Said:
        if not chain:
            raise NoSpeakerError("no speaker has a key")
        for name, speaker, keys in rests.awake(chain):
            if speaker.provider == "google":
                said = await _gemini(http, name, speaker, rotated(name, keys), text)
                if said is not None:
                    rests.answered(name)
                    return replace(said, call=replace(said.call, fallback=name != chain[0][0]))
                rests.missed(name)
                continue
            body = ssml(speaker, text).encode()
            for key in keys:
                started = time.perf_counter()
                try:
                    response = await http.post(
                        f"https://{speaker.region}.tts.speech.microsoft.com/cognitiveservices/v1",
                        headers={
                            "ocp-apim-subscription-key": key,
                            "content-type": "application/ssml+xml",
                            "x-microsoft-outputformat": FORMAT,
                            "user-agent": "pa-sakha",
                        },
                        content=body,
                        timeout=speaker.timeout_s,
                    )
                except httpx2.HTTPError as exc:
                    attempted(f"azure:{name}", key, 0, started)
                    log.warning("speaker %s unreachable: %s", name, type(exc).__name__)
                    continue
                attempted(f"azure:{name}", key, response.status_code, started)
                if response.status_code in (400, 415):
                    raise ValueError("the text was refused")
                if response.status_code != 200 or not response.content:
                    log.warning("speaker %s answered %d", name, response.status_code)
                    continue
                voice = speaker.voices[script(text)]
                return Said(
                    audio=response.content,
                    call=MeteredCall(
                        tier="tts",
                        endpoint=name,
                        model=voice,
                        input_tokens=0,
                        cache_read_tokens=0,
                        cache_write_tokens=0,
                        output_tokens=0,
                        cost_usd=speaker.cost(len(text)).quantize(Decimal("0.00000001")),
                        fallback=name != chain[0][0],
                        zdr=speaker.zdr,
                    ),
                )
        raise NotSaidError("no speaker answered")

    return speak


async def say(
    sessions: async_sessionmaker[AsyncSession],
    registry: Registry,
    speak: Speak,
    user_id: UUID,
    text: str,
    *,
    plan: str = "free",
) -> Said:
    """One sentence said within the person's daily budget and metered like a model call."""
    text = visible(text)[0].strip()
    if not text:
        raise ValueError("nothing to say")
    async with user_session(sessions, user_id) as session:
        spent = await spent_today(session, user_id)
        within = await voice_tries.allow(session, user_id, "say")
    if budget_state(spent, registry.budgets[plan]) == "hard":
        raise BudgetExceededError("daily spend cap reached")
    if not within:  # the hour's sentences (`voice_tries`): the device says the rest
        raise BudgetExceededError("sentences said in the hour")
    attempts: list[Attempt] = []
    collecting = ATTEMPTS.set(attempts)
    try:
        said = await speak(text)
    except Exception:
        ATTEMPTS.reset(collecting)
        await keep_attempts(sessions, user_id, attempts)
        raise
    ATTEMPTS.reset(collecting)
    async with user_session(sessions, user_id) as session:
        await record_calls(session, user_id, [said.call], registry.version)
        record_attempts(session, attempts)
    return said


# The 3.8 voices answer a whole WAV; earlier ones answered bare 16-bit PCM at 24 kHz, mono, which a
# WAV header makes playable as is (report 42 section 2.2).
PCM_RATE = 24_000
# Each Gemini voice's share of one sentence (`speech.GEMINI_TRIES`): a sentence took 3 to 5 s on
# 2026-11-03, and past this the lighter voice, then the device, says it.
SAY_BUDGET_S = 8.0
# A stream's first sound, over every voice it tries: one starts in about 1.1 s (report 43 section
# 11), and past this the device asks for the sentence whole, so a voice that does not start is
# not waited on twice (V3, docs/plan/hardening-backlog.md).
STREAM_FIRST_S = 3.0
# The voices that said nothing lately, the same for a sentence said whole and one streamed: a
# voice rests after two misses in a row, for half a minute; a key over its limit rests on its
# own (`speech.refused`), so one slow start no longer cost two minutes of the lighter voice
# (report 48 D8).
VOICE_REST_S = 30.0
VOICE_RESTS = Rests(2, VOICE_REST_S)


def _wav(pcm: bytes) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(PCM_RATE)
        w.writeframes(pcm)
    return out.getvalue()


async def _gemini(
    http: httpx2.AsyncClient, name: str, speaker: Speaker, keys: list[str], text: str
) -> Said | None:
    """One sentence said by a Gemini voice (A-92), in the speaker's `style`; None when no key
    answered. The text is put in the part and the style beside it, never in the text, which a
    voice reads out (2026-11-03)."""
    voice = speaker.voices[script(text)]
    part: dict[str, object] = {"text": text}
    if speaker.style:
        part["speechMetadata"] = {"style": speaker.style}
    body = {
        "contents": [{"role": "user", "parts": [part]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            # 128 kbps MP3 is 2.4 times smaller than the WAV both voices answer by default, on
            # a phone's data; Ogg Opus is refused (both measured 2026-11-03, report 42).
            "responseFormat": {"audio": {"mimeType": "AUDIO_MP3"}},
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}},
        },
    }
    ends = time.monotonic() + SAY_BUDGET_S
    for key in keys[:GEMINI_TRIES]:
        left = ends - time.monotonic()
        if left <= 0:
            break
        started = time.perf_counter()
        asked(name, key)
        try:
            response = await http.post(
                f"{GEMINI}/models/{speaker.model}:generateContent",
                headers={"x-goog-api-key": key},
                json=body,
                timeout=min(speaker.timeout_s, left),
            )
        except httpx2.HTTPError as exc:
            attempted(f"google:{speaker.model}", key, 0, started)
            log.warning("speaker %s unreachable: %s", name, type(exc).__name__)
            continue
        attempted(f"google:{speaker.model}", key, response.status_code, started)
        if response.status_code == 400:
            # Google answers 400 for a bad or disabled key as well as for the text, so the
            # next speaker says it rather than nobody (report 42).
            log.warning("speaker %s answered 400", name)
            return None
        if response.status_code == 415:
            raise ValueError("the text was refused")
        if response.status_code != 200:
            log.warning("speaker %s answered %d", name, response.status_code)
            refused(key, response.status_code)
            continue
        answer = GeminiAnswer.model_validate(response.json())
        data = next((p.inline.data for p in answer.parts if p.inline and p.inline.data), None)
        if not data:
            log.warning("speaker %s answered with no audio", name)
            continue
        audio = base64.b64decode(data)
        # MP3 as asked; a whole WAV or, from the voices before 3.8, bare PCM (report 42).
        if audio[:3] == b"ID3" or audio[:2] in (b"\xff\xfb", b"\xff\xf3"):
            kind = KIND
        elif audio[:4] == b"RIFF":
            kind = "audio/wav"
        else:
            audio, kind = _wav(audio), "audio/wav"
        return Said(
            audio=audio,
            kind=kind,
            call=MeteredCall(
                tier="tts",
                endpoint=name,
                model=speaker.model,
                input_tokens=0,
                cache_read_tokens=0,
                cache_write_tokens=0,
                output_tokens=0,
                cost_usd=speaker.cost(len(text)).quantize(Decimal("0.00000001")),
                fallback=False,
                zdr=speaker.zdr,
            ),
        )
    return None


def create_streamer(registry: Registry, settings: Settings, http: httpx2.AsyncClient) -> Stream:
    """Sakha's voice as it is made: Gemini's speakers in order, each key in turn, until one
    starts (`streamGenerateContent`, PCM; measured 2026-11-04, report 43 section 11: the first
    40 ms piece after about 1.1 s, against 3.3 s for the whole sentence). Only Gemini streams;
    a sentence no Gemini voice starts is said the usual way (`create_speaker`)."""
    chain = [c for c in speakers(registry, settings) if c[1].provider == "google"]
    rests = VOICE_RESTS

    async def stream(text: str, calls: list[MeteredCall]) -> AsyncIterator[bytes]:
        if not chain:
            raise NoSpeakerError("no speaker streams")
        ends = time.monotonic() + STREAM_FIRST_S
        for name, speaker, keys in rests.awake(chain):
            if time.monotonic() >= ends:
                break  # the time ran out on the voices before it: this one was not asked
            started = False
            async for piece in _gemini_stream(http, name, speaker, rotated(name, keys), text, ends):
                if not started:
                    # Metered as it starts: a stream cut off later (talked over) was still spent.
                    started = True
                    rests.answered(name)
                    calls.append(_call(name, speaker, text, fallback=name != chain[0][0]))
                yield piece
            if started:
                return
            rests.missed(name)
        raise NotSaidError("no speaker answered")

    return stream


def _call(name: str, speaker: Speaker, text: str, *, fallback: bool) -> MeteredCall:
    return MeteredCall(
        tier="tts",
        endpoint=name,
        model=speaker.model,
        input_tokens=0,
        cache_read_tokens=0,
        cache_write_tokens=0,
        output_tokens=0,
        cost_usd=speaker.cost(len(text)).quantize(Decimal("0.00000001")),
        fallback=fallback,
        zdr=speaker.zdr,
    )


async def _gemini_stream(
    http: httpx2.AsyncClient,
    name: str,
    speaker: Speaker,
    keys: list[str],
    text: str,
    ends: float,
) -> AsyncIterator[bytes]:
    """One sentence's PCM from a Gemini voice as it comes; nothing when no key starts it before
    `ends` (a `time.monotonic()`). A stream cut off after it started ends there: what was said
    stays said."""
    part: dict[str, object] = {"text": text}
    if speaker.style:
        part["speechMetadata"] = {"style": speaker.style}
    voice = speaker.voices[script(text)]
    body = {
        "contents": [{"role": "user", "parts": [part]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            # Asked for MP3 a stream arrives slower than it is spoken: PCM it is (report 43).
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}},
        },
    }
    for key in keys[:GEMINI_TRIES]:
        left = ends - time.monotonic()
        if left <= 0:
            return
        started = False
        sent = time.perf_counter()
        answered = False
        asked(name, key)
        try:
            # Until the first sound, whatever comes before it (headers, empty events): from there
            # the stream runs as long as it keeps sending.
            async with asyncio.timeout(left) as first_sound:
                async with http.stream(
                    "POST",
                    f"{GEMINI}/models/{speaker.model}:streamGenerateContent?alt=sse",
                    headers={"x-goog-api-key": key},
                    json=body,
                    timeout=speaker.timeout_s,
                ) as response:
                    attempted(f"google:{speaker.model}", key, response.status_code, sent)
                    answered = True
                    if response.status_code != 200:
                        await response.aread()
                        log.warning("speaker %s answered %d", name, response.status_code)
                        refused(key, response.status_code)
                        if response.status_code == 400:
                            return  # a bad key or the text: the next speaker, as `_gemini`
                        continue
                    async for line in response.aiter_lines():
                        for piece in _pieces(line):
                            if not started:
                                started = True
                                first_sound.reschedule(None)
                            yield piece
        except TimeoutError:
            if not answered:
                attempted(f"google:{speaker.model}", key, 0, sent)
            log.warning("speaker %s did not start in time", name)
            return
        except httpx2.HTTPError as exc:
            if not answered:
                attempted(f"google:{speaker.model}", key, 0, sent)
            log.warning("speaker %s unreachable: %s", name, type(exc).__name__)
        if started:
            return


def _pieces(line: str) -> list[bytes]:
    """The PCM in one server-sent event of a streamed answer."""
    if not line.startswith("data: "):
        return []
    try:
        event = json.loads(line[6:])
        answer = GeminiAnswer.model_validate(event)
    except ValueError:
        return []
    return [base64.b64decode(p.inline.data) for p in answer.parts if p.inline and p.inline.data]


def streamed_wav_head() -> bytes:
    """A WAV header for PCM of a length not known yet: the sizes are the largest a WAV holds,
    which players read as "until the stream ends" (Media3's WAV reader, Chrome's)."""
    fmt = struct.pack("<HHIIHH", 1, 1, PCM_RATE, PCM_RATE * 2, 2, 16)
    return (
        struct.pack("<4sI4s4sI", b"RIFF", 0xFFFFFFFF, b"WAVE", b"fmt ", 16)
        + fmt
        + struct.pack("<4sI", b"data", 0xFFFFFFFF)
    )
